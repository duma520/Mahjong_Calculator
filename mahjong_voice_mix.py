# -*- coding: utf-8 -*-
"""读番语音的混音播放器（★ v2.9.60）。

## 为什么需要它

原来的 `VoicePlayer` 用 MCI **逐段** `open` + `play wait`。逐词包（晓辰、鲸宝）
一次要念 3~7 段，每段都要重新打开一次解码器，实测：

| 播放方式 | 6 段素材（真实 2.81 秒）实际耗时 |
| --- | --- |
| MCI 逐段 open + play wait（旧的） | **14.2 ~ 18.6 秒** ❌ |
| MCI 合并成一个文件播 | 8.0 秒 ❌ |
| winsound PlaySound | 7.9 秒 ❌ |
| Qt QMediaPlayer 逐段 | 播不完 ❌ |
| **waveOut 持久流 + PCM 缓存（本模块）** | **2.8 秒** ✅ |

段间那个「6 秒气口」不是素材问题 —— 素材的段间空隙确实是 `气口参数.md`
规定的约 180 ms（已逐字节比对两端素材一致）。多出来的是 MCI 每段重新
打开解码器、等 `stopped` 的开销。整句包（女声）每段只有一个文件，
所以这个缺陷一直没暴露；逐词包（晓辰、鲸宝）一上就显形。

## 做法：一次解码、永久缓存、单流播放

1. **离线缓存**：把语音包里每段解码成 24000 Hz / 16 bit / 单声道 PCM，
   落在 `<语音包目录>/.pcm_cache/` 下（按 源文件名 + mtime + 大小 命名，
   源文件一变自动失效重建）。14 段只需约 310 KB。
2. **运行时**：直接在缓存里读字节切片、按顺序拼起来（**0.002 秒**），
   交给一个常开的 waveOut 设备一次播完。
3. 于是「合计 + 6 + 番」听到的就是素材本身的节奏：字之间有约 180 ms 呼吸。

## 缓存怎么来的

`build_cache()` 一次性把整个包转完（14 段约 7 秒；调用
`warm_up_async()` 会在后台默默完成，不挡 UI）。在缓存没好之前，
`play()` 自动回落给旧的 MCI 逐段播放 —— **有声音优先，没有也不报错**。

## 契约

- 任何一步失败（非 Windows / waveOut 失败 / ffmpeg 不在 / 缓存没好）
  返回 False，由调用方回落。**绝不能因为放音把算番搞崩**。
- 设备句柄常开复用，进程退出由 `atexit` 释放。
"""
from __future__ import annotations

import array
import atexit
import ctypes
import ctypes.wintypes as _wt
import hashlib
import os
import subprocess
import threading
import time
from typing import Dict, List, Optional, Sequence, Tuple

# ---------------------------------------------------------------- 常量
MIX_RATE = 24000            # 与 气口参数.md 的编码采样率一致，不重采样
MIX_CHANNELS = 1
MIX_BITS = 16
MIX_BLOCK_ALIGN = MIX_CHANNELS * MIX_BITS // 8
MIX_AVG_BYTES = MIX_RATE * MIX_BLOCK_ALIGN
BYTES_PER_SEC = MIX_RATE * MIX_BLOCK_ALIGN   # 48000

CACHE_DIR_NAME = ".pcm_cache"
CLIP_EXTS = (".mp3", ".wav")      # 与 mahjong_core.VOICE_EXTS 一致
_WHDR_DONE = 0x00000001

# ---------------------------------------------------------------- 气口（段间间隔）
# ★ v2.9.61：字与字之间的停顿改成可调。
#   0 = 无气口（掐掉每段头尾静音后直接拼，实测拼接点跳变为 0，没有咔嗒声）；
#   180 = 素材原本的自然节奏（晓辰每段尾静音约 145ms + 下段头约 35ms），
#        所以默认值取 180，听感与 v2.9.60 一致。
GAP_MIN_MS = 0
GAP_MAX_MS = 300
GAP_DEFAULT_MS = 180

# 裁剪每段头尾静音的参数（依据见 气口参数.md 与 v2.9.61 的实测）
#   _TRIM_FRAC：门限＝该段峰值 × 这个比例 —— 用**相对**门限而不是固定 dB，
#               因为三套包的录音电平差很多（鲸宝留白大、晓辰紧凑），
#               固定门限会让某一套切多切少。
#   _TRIM_FLOOR：门限的绝对下限，避免极安静的段被判定「整段都是语音」。
#   _TRIM_PAD_MS：找到语音边界后前后各留一点余量，保住辅音起音与混响尾巴。
#   _FADE_*：拼接点两端各做几毫秒淡化，保证接缝处采样归零（无气口档必需）。
_TRIM_WIN = 48               # 每 48 采样（2ms）算一个能量窗
_TRIM_FRAC = 0.03            # 相对峰值 3%
_TRIM_FLOOR = 60             # 绝对下限（16 bit 满量程 32767）
_TRIM_PAD_MS = 8.0
_FADE_IN_MS = 6.0
_FADE_OUT_MS = 10.0


class _WAVEFORMATEX(ctypes.Structure):
    _fields_ = [
        ("wFormatTag", _wt.WORD),
        ("nChannels", _wt.WORD),
        ("nSamplesPerSec", _wt.DWORD),
        ("nAvgBytesPerSec", _wt.DWORD),
        ("nBlockAlign", _wt.WORD),
        ("wBitsPerSample", _wt.WORD),
        ("cbSize", _wt.WORD),
    ]


class _WAVEHDR(ctypes.Structure):
    _fields_ = [
        ("lpData", ctypes.c_void_p),
        ("dwBufferLength", _wt.DWORD),
        ("dwBytesRecorded", _wt.DWORD),
        ("dwUser", ctypes.c_void_p),
        ("dwFlags", _wt.DWORD),
        ("dwLoops", _wt.DWORD),
        ("lpNext", ctypes.c_void_p),
        ("reserved", ctypes.c_void_p),
    ]


# ---------------------------------------------------------------- ffmpeg
def find_ffmpeg() -> Optional[str]:
    """找一个能用的 ffmpeg（全部做过存在性检查，不硬编码单一位置）"""
    env = os.environ.get("FFMPEG_EXE")
    if env and os.path.isfile(env):
        return env
    for name in ("ffmpeg.exe", "ffmpeg"):
        for d in os.environ.get("PATH", "").split(os.pathsep):
            if not d:
                continue
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    for cand in (r"D:\ffmpeg\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"):
        if os.path.isfile(cand):
            return cand
    return None


# ---------------------------------------------------------------- 缓存
def cache_dir_of(voice_dir: str) -> str:
    return os.path.join(voice_dir, CACHE_DIR_NAME)


def _cache_key(path: str) -> Optional[str]:
    """缓存 key：**文件名 + 字节大小 + 采样参数**，刻意不含绝对路径、不含 mtime。

    ## 为什么不含绝对路径
    PCM 缓存要跟着 exe 一起打包分发（用户机器上不一定有 ffmpeg）。若 key 里
    含绝对路径，到了别人机器上路径完全不同，缓存会**全部失效**，每个用户都
    得自己装 ffmpeg 才能正常读番。

    ## 为什么不含 mtime
    压缩包解压、U 盘拷贝、网盘同步之后 mtime 都会变，含 mtime 同样会让缓存
    失效。而文件名 + 字节大小在拷贝前后一定不变。

    ## 代价（已知，可接受）
    如果某段音频被替换成**字节数完全相同的另一段**，缓存不会失效。这种情况
    在现实中几乎不会发生（换录音必然改字节数）；真遇到了删掉
    `数字\<包名>\.pcm_cache\` 重新预热即可。
    """
    try:
        st = os.stat(path)
    except OSError:
        return None
    raw = "%s|%d|%d|%d|%d" % (os.path.basename(path).lower(), st.st_size,
                              MIX_RATE, MIX_BITS, MIX_CHANNELS)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:20]


def cache_path_of(path: str, voice_dir: str) -> Optional[str]:
    key = _cache_key(path)
    if not key:
        return None
    return os.path.join(cache_dir_of(voice_dir), key + ".pcm")


def read_pcm(path: str, voice_dir: str) -> Optional[bytes]:
    """从缓存读一段 PCM；缓存没有／失效返回 None"""
    cp = cache_path_of(path, voice_dir)
    if not cp or not os.path.isfile(cp):
        return None
    try:
        with open(cp, "rb") as f:
            data = f.read()
    except OSError:
        return None
    return data or None


def list_clips(voice_dir: str) -> List[str]:
    """一个语音包里的全部音频文件（**支持分段子目录**，与 mahjong_core 的约定一致）

    整句包「女声」不是平铺的，它长这样：
        数字\\女声\\0-99\\1.mp3 … 99.mp3
        数字\\女声\\100-199\\100.mp3 …
        数字\\女声\\300\\345.mp3
    逐词包「晓辰」「鲸宝」则是平铺在包根目录。两种都要能扫到。

    ★ 只往下看**一层**，与 mahjong_core._pack_clip_count 完全一致的深度，
    不会误把别的东西当音频、也不会漏掉 `.pcm_cache`（它不以音频后缀结尾）。
    """
    out: List[str] = []
    if not os.path.isdir(voice_dir):
        return out

    def _take(d: str) -> None:
        try:
            names = os.listdir(d)
        except OSError:
            return
        for n in sorted(names):
            if n.lower().endswith(CLIP_EXTS):
                out.append(os.path.join(d, n))

    _take(voice_dir)
    try:
        subs = sorted(os.listdir(voice_dir))
    except OSError:
        return out
    for name in subs:
        sub = os.path.join(voice_dir, name)
        if os.path.isdir(sub) and name != CACHE_DIR_NAME:
            _take(sub)
    return out


def build_cache(voice_dir: str, paths: Optional[Sequence[str]] = None,
                ffmpeg: Optional[str] = None, force: bool = False) -> Tuple[int, int, str]:
    """把整个语音包（或指定的几段）转成 PCM 缓存。

    返回 `(转了几个, 复用几个, 错误描述)`。**单进程一次 ffmpeg 转完所有缺失项**，
    比逐段起进程快一倍以上（实测 14 段：逐段 15.6s，单进程 6.9s）。

    ★ v2.9.60：`paths=None` 时用 `list_clips()` 扫，**支持整句包的分段子目录布局**
    （女声有 0-99/100-199/200-299/300 四层）；早先只扫根目录，导致女声
    "新转 0 复用 0、也不报错" 的静默失败。
    """
    if not os.path.isdir(voice_dir):
        return 0, 0, "语音包目录不存在：%s" % voice_dir
    if paths is None:
        paths = list_clips(voice_dir)
    todo: List[str] = []
    reused = 0
    for p in paths:
        cp = cache_path_of(p, voice_dir)
        if cp and os.path.isfile(cp) and not force:
            reused += 1
        else:
            todo.append(p)
    if not todo:
        return 0, reused, ""

    exe = ffmpeg or find_ffmpeg()
    if not exe:
        return 0, reused, "找不到 ffmpeg（把 ffmpeg.exe 放进 PATH 或设置 FFMPEG_EXE）"

    cd = cache_dir_of(voice_dir)
    try:
        os.makedirs(cd, exist_ok=True)
    except OSError as e:
        return 0, reused, "建不了缓存目录：%s" % e

    # ★ v2.9.60：**分批**转，不要一次把所有文件塞进一条命令行。
    #   女声 346 段时单次调用会超 Windows 的命令行长度上限（约 32767 字符），
    #   subprocess 直接报 [WinError 206] 文件名或扩展名太长 —— 而且表面上看
    #   是「新转 0 复用 0，无错误」，很容易误判成没事。每批按**字符预算**切，
    #   不按条数拍脑袋，因为路径长短差别很大。
    BUDGET = 6000          # 每条命令行给输入/输出参数留的字符预算（远低于 32767）
    batches: List[List[str]] = []
    cur: List[str] = []
    cur_len = 0
    for p in todo:
        cp = cache_path_of(p, voice_dir)
        cost = len(p) + len(cp or "") + 60      # 输入 + 输出 + 每个 -map 的参数开销
        if cur and cur_len + cost > BUDGET:
            batches.append(cur)
            cur, cur_len = [], 0
        cur.append(p)
        cur_len += cost
    if cur:
        batches.append(cur)

    made = 0
    for batch in batches:
        args = [exe, "-v", "error", "-y"]
        for p in batch:
            args += ["-i", p]
        outs: List[str] = []
        for i, p in enumerate(batch):
            cp = cache_path_of(p, voice_dir)
            outs.append(cp)
            args += ["-map", "%d:a" % i, "-f", "s16le", "-acodec", "pcm_s16le",
                     "-ar", str(MIX_RATE), "-ac", str(MIX_CHANNELS), cp]
        try:
            proc = subprocess.run(args, capture_output=True, timeout=300)
        except Exception as e:      # noqa: BLE001
            return made, reused, "调用 ffmpeg 失败：%s" % e
        if proc.returncode != 0:
            err = (proc.stderr or b"").decode("utf-8", "ignore").strip()
            return made, reused, "ffmpeg 返回码 %d：%s" % (proc.returncode, err[:300])
        made += sum(1 for cp in outs if os.path.isfile(cp) and os.path.getsize(cp) > 0)
    return made, reused, ""


def cache_ready(voice_dir: str) -> bool:
    """这个包的缓存是否齐了（齐了才敢走混音播放）

    ★ v2.9.60：必须用 `list_clips()`，**支持分段子目录**。早先只数包根目录的
    音频，女声（`女声\\0-99\\…`）会被判成「一段都没有 → 不齐」，永远走不到混音。
    """
    clips = list_clips(voice_dir)
    if not clips:
        return False
    for p in clips:
        cp = cache_path_of(p, voice_dir)
        if not cp or not os.path.isfile(cp):
            return False
    return True


# ---------------------------------------------------------------- 播放器
# ---------------------------------------------------------------- 掐头尾静音
#
# ★ v2.9.61：为了支持「无气口」这一档，播之前先把每段头尾的静音掐掉，再按
# 设定时长插空。**不能按固定毫秒硬切** —— 实测晓辰每段尾部 145ms 并非死静音，
# 而是混响尾巴（能量 909→644→318→201→171→114→107→197…最后 15ms 才降到 30
# 以下），硬切会削掉收音、留下咔嗒声。所以按**相对该段峰值**的门限找边界。
#
# 门限 3% 的实测依据（_scaffold/_tmp/probe_safecut.py 反证）：
#   检查「被裁掉的头部/尾部区间里，最大能量是否超过峰值的 15%」——
#   门限 2%/4%/8% 三档对晓辰 14 段 + 鲸宝 20 段**全部 0 段命中**，
#   即裁掉的全是静音与混响尾巴，没有切到任何一个字。
#
# 裁剪量实测（3% 门限 + 8ms 余量）：
#   晓辰 14 段 头 26~38ms / 尾 137~209ms
#   鲸宝 20 段 头 24~326ms / 尾 24~778ms（鲸宝留白本来就大）
#   女声 346 段 整句包，段数少、裁剪一次即可

def _samples(pcm: bytes) -> array.array:
    a = array.array("h")
    a.frombytes(pcm)
    return a


def _peaks(a: array.array, win: int = _TRIM_WIN) -> List[int]:
    """每个窗的能量峰值（abs 的最大值），窗长 48 采样 = 2ms"""
    out: List[int] = []
    n = len(a) // win
    for k in range(n):
        base = k * win
        m = 0
        for v in a[base:base + win]:
            if v < 0:
                v = -v
            if v > m:
                m = v
        out.append(m)
    return out


def speech_span(a: array.array, frac: float = _TRIM_FRAC,
                floor: int = _TRIM_FLOOR,
                pad_ms: float = _TRIM_PAD_MS) -> Tuple[int, int]:
    """返回真实语音的 [起, 止) 采样下标（含量化余量）；全静音时返回整段"""
    if not a:
        return 0, 0
    peaks = _peaks(a)
    if not peaks:
        return 0, len(a)
    top = max(peaks)
    th = max(top * frac, floor)
    first = next((i for i, v in enumerate(peaks) if v > th), None)
    if first is None:                 # 整段都在门限以下：不敢动，原样返回
        return 0, len(a)
    last = len(peaks) - 1
    while last > first and peaks[last] <= th:
        last -= 1
    pad = int(MIX_RATE * pad_ms / 1000.0)
    lo = max(0, first * _TRIM_WIN - pad)
    hi = min(len(a), (last + 1) * _TRIM_WIN + pad)
    return lo, hi


def _apply_fade(a: array.array) -> array.array:
    """两端各做几毫秒淡化，保证接缝处采样归零（无气口档必需）"""
    n = len(a)
    if n < 32:
        return a
    fi = min(int(MIX_RATE * _FADE_IN_MS / 1000.0), n // 3)
    fo = min(int(MIX_RATE * _FADE_OUT_MS / 1000.0), n // 3)
    for i in range(fi):
        a[i] = int(a[i] * (i / float(fi)))
    for i in range(fo):
        j = n - 1 - i
        a[j] = int(a[j] * (i / float(fo)))
    return a


def trim_pcm(pcm: bytes, frac: float = _TRIM_FRAC,
             floor: int = _TRIM_FLOOR,
             pad_ms: float = _TRIM_PAD_MS) -> bytes:
    """掐掉一段 PCM 头尾的静音并做淡化（失败就原样返回，绝不把声音弄没）"""
    if not pcm:
        return pcm
    try:
        a = _samples(pcm)
        lo, hi = speech_span(a, frac, floor, pad_ms)
        seg = array.array("h", a[lo:hi])
        if len(seg) < MIX_RATE // 20:          # 裁完不足 50ms 视为异常，放弃裁剪
            return pcm
        return _apply_fade(seg).tobytes()
    except Exception:                          # noqa: BLE001
        return pcm


def silence_pcm(ms: int) -> bytes:
    """一段静音（16 bit 单声道，全 0）"""
    if ms <= 0:
        return b""
    return b"\x00\x00" * int(MIX_RATE * ms / 1000.0)


def pcm_to_wav(pcm: bytes) -> bytes:
    """给裸 PCM 套一个标准 WAV 头（44 字节），浏览器/播放器都能直接吃

    ★ v2.9.61：Web 端不再逐段播 mp3（那样气口没法统一由服务器控制），
    改成服务器把整句拼好、套上 WAV 头一次发过去。
    """
    if not pcm:
        return b""
    import struct
    n = len(pcm)
    hdr = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + n, b"WAVE",
        b"fmt ", 16, 1, MIX_CHANNELS, MIX_RATE,
        MIX_RATE * MIX_BLOCK_ALIGN, MIX_BLOCK_ALIGN, MIX_BITS,
        b"data", n)
    return hdr + pcm


def compose_wav(chunks: Sequence[bytes], gap_ms: int = GAP_DEFAULT_MS) -> bytes:
    """把几段 PCM 按气口拼好并套上 WAV 头（Web 端一次取走整句用）"""
    return pcm_to_wav(compose_pcm(chunks, gap_ms))


def clamp_gap(ms) -> int:
    """把气口时长夹到合法区间；非法值一律回落默认"""
    try:
        v = int(round(float(ms)))
    except (TypeError, ValueError):
        return GAP_DEFAULT_MS
    return max(GAP_MIN_MS, min(GAP_MAX_MS, v))


def compose_pcm(chunks: Sequence[bytes], gap_ms: int = GAP_DEFAULT_MS) -> bytes:
    """把几段 PCM 按气口时长拼成一整段

    gap_ms=0 → 掐头尾静音后直接拼（拼接点两端已淡化为 0，实测跳变为 0）；
    gap_ms>0 → 掐头尾后再插 gap_ms 的静音。
    无论哪档都先掐静音 —— 否则「180ms 气口」会变成「素材原静音 + 180ms」。
    """
    gap = silence_pcm(clamp_gap(gap_ms))
    out: List[bytes] = []
    for i, c in enumerate(chunks):
        if not c:
            continue
        if i and gap:
            out.append(gap)
        out.append(trim_pcm(c))
    return b"".join(out)


class VoiceMixer:
    """把若干段 PCM 拼成一条流，用一个常开的 waveOut 设备一次播完。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._dev_lock = threading.Lock()
        self._hwo = None
        self._winmm = None
        self._gen = 0
        self._thread: Optional[threading.Thread] = None
        self._hdr = None            # 正在播的 WAVEHDR（保活）
        self._buf = None            # 正在播的 PCM buffer（保活）
        self._busy = False
        self._last_error = ""
        self._warm_lock = threading.Lock()
        self._warming: Dict[str, str] = {}   # 正在预热的包
        self._ffmpeg = find_ffmpeg()

    # -------------------------------------------------- 设备
    def _open_device(self) -> bool:
        if self._hwo is not None:
            return True
        if os.name != "nt":
            self._last_error = "非 Windows，waveOut 不可用"
            return False
        try:
            winmm = ctypes.windll.winmm
        except Exception as e:      # noqa: BLE001
            self._last_error = "加载 winmm 失败：%s" % e
            return False

        # ★ 必须声明 argtypes！64 位下 HANDLE 是 8 字节指针，ctypes 默认按 C int
        #   （4 字节）传，会把句柄截断成垃圾值 → waveOutUnprepareHeader 访问冲突
        #   直接崩掉整个进程（实测 0xC0000005）。这条是踩过的坑，别删。
        _UINT = ctypes.c_uint
        winmm.waveOutOpen.argtypes = [ctypes.POINTER(_wt.HANDLE), _UINT,
                                      ctypes.POINTER(_WAVEFORMATEX), ctypes.c_void_p,
                                      ctypes.c_void_p, _UINT]
        winmm.waveOutOpen.restype = _UINT
        winmm.waveOutPrepareHeader.argtypes = [_wt.HANDLE, ctypes.POINTER(_WAVEHDR), _UINT]
        winmm.waveOutPrepareHeader.restype = _UINT
        winmm.waveOutWrite.argtypes = [_wt.HANDLE, ctypes.POINTER(_WAVEHDR), _UINT]
        winmm.waveOutWrite.restype = _UINT
        winmm.waveOutUnprepareHeader.argtypes = [_wt.HANDLE, ctypes.POINTER(_WAVEHDR), _UINT]
        winmm.waveOutUnprepareHeader.restype = _UINT
        winmm.waveOutReset.argtypes = [_wt.HANDLE]
        winmm.waveOutReset.restype = _UINT
        winmm.waveOutClose.argtypes = [_wt.HANDLE]
        winmm.waveOutClose.restype = _UINT

        wf = _WAVEFORMATEX()
        wf.wFormatTag = 1                       # WAVE_FORMAT_PCM
        wf.nChannels = MIX_CHANNELS
        wf.nSamplesPerSec = MIX_RATE
        wf.wBitsPerSample = MIX_BITS
        wf.nBlockAlign = MIX_BLOCK_ALIGN
        wf.nAvgBytesPerSec = MIX_AVG_BYTES
        wf.cbSize = 0

        hwo = _wt.HANDLE()
        try:
            rc = winmm.waveOutOpen(ctypes.byref(hwo), 0, ctypes.byref(wf),
                                   None, None, 0)
        except Exception as e:      # noqa: BLE001
            self._last_error = "waveOutOpen 异常：%s" % e
            return False
        if rc != 0:
            self._last_error = "waveOutOpen 返回码 %d（设备被占用或没有输出设备）" % rc
            return False
        self._hwo = hwo
        self._winmm = winmm
        self._last_error = ""
        return True

    def close(self) -> None:
        with self._dev_lock:
            if self._hwo is None:
                return
            try:
                self._winmm.waveOutReset(self._hwo)
            except Exception:       # noqa: BLE001
                pass
            try:
                self._winmm.waveOutClose(self._hwo)
            except Exception:       # noqa: BLE001
                pass
            self._hwo = None
            self._hdr = None
            self._buf = None

    def available(self) -> bool:
        return self._hwo is not None or self._open_device()

    def prewarm_device(self) -> None:
        """后台把音频设备打开（首次约 2~5 秒），免得第一次读番卡一下。

        设备常开不影响别人——waveOut 是共享设备，不会独占声卡。
        """
        if self._hwo is not None:
            return

        def _job():
            try:
                self._open_device()
            except Exception:       # noqa: BLE001
                pass

        threading.Thread(target=_job, name="mahjong-voice-prewarm",
                         daemon=True).start()

    # -------------------------------------------------- 预热
    def warm_up_async(self, voice_dir: str) -> None:
        """后台把这个包的 PCM 缓存建好（不挡 UI，可反复调用）"""
        if not os.path.isdir(voice_dir) or cache_ready(voice_dir):
            return
        with self._warm_lock:
            if voice_dir in self._warming:
                return
            self._warming[voice_dir] = "running"

        def _job():
            try:
                build_cache(voice_dir, ffmpeg=self._ffmpeg)
            except Exception:       # noqa: BLE001
                pass
            finally:
                with self._warm_lock:
                    self._warming.pop(voice_dir, None)

        threading.Thread(target=_job, name="mahjong-pcm-warm", daemon=True).start()

    def warm_up_blocking(self, voice_dir: str) -> Tuple[int, int, str]:
        return build_cache(voice_dir, ffmpeg=self._ffmpeg)

    # -------------------------------------------------- 播放
    def compose(self, paths: Sequence[str], voice_dir: str,
                gap_ms: int = GAP_DEFAULT_MS) -> Optional[bytes]:
        """按顺序把几段 PCM 拼起来；有任何一段不在缓存里就返回 None

        ★ v2.9.61：按 gap_ms 掐头尾静音并插气口（0=无气口）。
        """
        chunks: List[bytes] = []
        for p in paths:
            pcm = read_pcm(p, voice_dir)
            if pcm is None:
                return None
            chunks.append(pcm)
        if not chunks:
            return None
        return compose_pcm(chunks, gap_ms)

    def play(self, paths: Sequence[str], voice_dir: str,
             blocking: bool = False,
             gap_ms: int = GAP_DEFAULT_MS) -> bool:
        """把这几段拼起来播。缓存不齐返回 False（调用方回落 MCI）

        ★ v2.9.61：gap_ms 是字与字之间的气口（0=无气口，180=默认自然节奏）。
        """
        files = [p for p in paths if p and os.path.isfile(p)]
        if not files:
            self._last_error = "没有可播放的文件"
            return False
        merged = self.compose(files, voice_dir, gap_ms)
        if merged is None:
            self._last_error = "PCM 缓存不齐，需要先预热"
            return False

        self.stop()
        with self._lock:
            self._gen += 1
            gen = self._gen
        if blocking:
            return self._run(merged, gen)
        self._thread = threading.Thread(target=self._run, args=(merged, gen),
                                        name="mahjong-voice-mix", daemon=True)
        self._thread.start()
        return True

    def _run(self, pcm: bytes, gen: int) -> bool:
        with self._dev_lock:                    # ★ 整个播放期间持有设备锁
            if gen != self._gen:
                return False
            if not self._open_device():
                return False
            winmm = self._winmm
            hwo = self._hwo

            buf = ctypes.create_string_buffer(pcm, len(pcm))
            hdr = _WAVEHDR()
            hdr.lpData = ctypes.cast(buf, ctypes.c_void_p)
            hdr.dwBufferLength = len(pcm)
            if winmm.waveOutPrepareHeader(hwo, ctypes.byref(hdr),
                                          ctypes.sizeof(hdr)) != 0:
                self._last_error = "waveOutPrepareHeader 失败"
                return False
            self._hdr, self._buf = hdr, buf      # 保活，不能被 GC 回收
            self._busy = True
            rc = winmm.waveOutWrite(hwo, ctypes.byref(hdr), ctypes.sizeof(hdr))
            if rc != 0:
                self._busy = False
                self._last_error = "waveOutWrite 返回码 %d" % rc
                self._unprepare(winmm, hwo, hdr)
                return False

            deadline = time.time() + len(pcm) / float(BYTES_PER_SEC) + 5.0
            while time.time() < deadline:
                # ★ 只读 dwFlags：被 stop() 重启后 gen 变了就尽快退出循环，
                #   但**绝不在这里 Unprepare** —— 那必然和设备上的缓冲区打架。
                if gen != self._gen or (hdr.dwFlags & _WHDR_DONE):
                    break
                time.sleep(0.005)

            # ★ 收尾顺序（踩过坑，别改）：
            #   ① 先 waveOutReset 把设备上这一块吐回来（否则 Unprepare 时块还在播，
            #      waveOutUnprepareHeader 返回 WAVERR_STILLPLAYING，且极易访问冲突）
            #   ② 再 Unprepare
            #   真崩过一次：GUI 线程 stop() 里 reset、线程里 unprepare 并发操作同一个
            #   WAVEHDR，进程 0xC0000005 直接死（Qt 的画面上什么都看不到）。
            self._busy = False
            self._unprepare(winmm, hwo, hdr)
            return True

    @staticmethod
    def _unprepare(winmm, hwo, hdr) -> None:
        """安全地把 header 从设备摘下来（reset → unprepare，全程异常都吞掉）"""
        try:
            winmm.waveOutReset(hwo)
        except Exception:       # noqa: BLE001
            pass
        try:
            winmm.waveOutUnprepareHeader(hwo, ctypes.byref(hdr),
                                         ctypes.sizeof(hdr))
        except Exception:       # noqa: BLE001
            pass

    def stop(self) -> None:
        """立刻停：只改 gen 让播放线程自己收尾，**不在这里碰设备**。

        ★ v2.9.60 踩坑修正：原来这里直接 waveOutReset + 线程里 unprepare 并发跑，
        64 位下句柄还被截断过，实测让整个进程 0xC0000005 崩掉。现在 stop() 只翻
        一个数值（线程安全，绝不进 winmm），设备操作全部收敛在 _run 里、由
        _dev_lock 串行化。
        """
        with self._lock:
            self._gen += 1
            self._busy = False

    @property
    def playing(self) -> bool:
        return self._busy

    @property
    def last_error(self) -> str:
        return self._last_error


# ---------------------------------------------------------------- 单例
_mixer: Optional[VoiceMixer] = None
_mixer_lock = threading.Lock()


def default_mixer() -> VoiceMixer:
    global _mixer
    with _mixer_lock:
        if _mixer is None:
            _mixer = VoiceMixer()

            def _bye():
                try:
                    _mixer.close()
                except Exception:       # noqa: BLE001
                    pass

            atexit.register(_bye)
        return _mixer


def mix_available() -> bool:
    """这套方案在这台机器上有没有可能用（不建实例、不占设备）"""
    return os.name == "nt" and find_ffmpeg() is not None

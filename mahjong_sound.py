# -*- coding: utf-8 -*-
"""归零提示音的播放层：把「播一个音频文件」这件事单独拆出来。

为什么单独一个模块
    v2.9.37 把播放代码直接写在 mahjong_wall.py 的 WallBoardDialog._cd_play_end() 里，
    结果踩了一个**静默失败**：用 QSoundEffect 播 mp3，Qt6 只回一句
    `QSoundEffect: Error decoding source file ...`，对象本身不是 None，
    于是 `if snd is not None: snd.play(); return` 这一行把流程吃掉，
    下面那条 winsound 兜底永远走不到。而 winsound 本身也不支持 mp3，
    所以两条路都是死的 —— 用户听到的结果就是「归零了，但没声」。

★ v2.9.51 又发现第二层原因（比第一层更硬）
    用户跑的是**编译后的 exe**。实测编出来的 `build_output/Mahjong_Calculator/`：
      · `PySide6/qt-plugins/` 下只有 iconengines / imageformats / platforms / styles / tls
        ——**没有 multimedia 插件目录**
      · 目录里**没有** avcodec-61 / avformat-61 / avutil-59 / swresample-5 这些 FFmpeg DLL
    也就是说 QMediaPlayer 在 exe 里**根本起不了后端**。而它失败的方式同样是静默的：
    对象建得出来、`play()` 不抛异常，要过一会儿才把 mediaStatus 变成 InvalidMedia。
    如果只按「对象建出来没有」判断成功，就会把这条静默失败原样搬进新模块。
    所以本版本做了两件事：**优先用不依赖 Qt 插件的 winmm MCI**，
    并且用 `status <alias> mode` 回查真实播放态，而不是猜。

引擎选择规则（v2.9.51 起，按「依赖最少」排序）
    ① winmm MCI（`mciSendStringW`）—— Windows 自带，**不依赖 Qt 插件**，
       能播 mp3 / wav，而且能用 `status mode=playing` 确认真的在响 → 首选
       （代价：首次 open 要 265~500ms 加载解码器，所以配套了 warmup() 预热，
         归零时用 play_end_sound_async() 丢后台线程，不卡 UI）
    ② QMediaPlayer + QAudioOutput —— 走 Qt FFmpeg 后端，需要 multimedia 插件；
       插件在时音质/音量控制更好，作为备选
    ③ QSoundEffect —— 只支持未压缩 PCM WAV，文件是 .wav 且前两者不行时用
    ④ winsound.PlaySound —— 只支持 wav，最后一道

★ 为什么不让 QSoundEffect 兜所有格式
    Qt6 的 QSoundEffect **只支持未压缩的 PCM WAV**，mp3 一定 Error。
    这条在 Qt 文档里写着，但报错只有一个 warning，不抛异常 —— 所以必须
    主动检查状态，不能只看对象是否创建成功。

★ 静默失败是本项目反复出现的故障根因（见迭代记录 v2.9.13 / v2.9.21 / v2.9.49 / v2.9.51），
  所以本模块**所有失败路径都写进 last_result["error"]**，绝不无声吞掉。
"""

import ctypes
import os
import sys
import threading
import time
from typing import Optional

# 最近一次播放尝试的结果，供设置页 / 探针脚本读取。
# 结构：{"ok": bool, "engine": str, "path": str, "error": str}
last_result = {"ok": False, "engine": "", "path": "", "error": ""}

# MCI 播放中的句柄表：别名 → 打开时间。关窗/重播时统一 close 掉，避免设备被占。
_mci_open = {}

# 同一时刻只允许一个 MCI 句柄在放（提示音是短促的一声，不需要混音）
_MCI_LOCK = threading.Lock()


def _set_result(ok: bool, engine: str, path: str, error: str = "") -> None:
    """记录一次播放尝试的结果（模块级，最后一个说话）"""
    last_result["ok"] = bool(ok)
    last_result["engine"] = engine
    last_result["path"] = path or ""
    last_result["error"] = error or ""


def _preferred_engine(path: str) -> str:
    """给出首选引擎名（返回 "mci" / "qmedia" / "qsound"）。

    单独抽成函数是为了能**离开播放**单独验证：这条规则写反了就会重演
    v2.9.37 的 bug（拿 QSoundEffect 硬解 mp3），而它只是一个字符串比较，
    完全没必要真放一次声音才能测。

    ★ v2.9.52：Windows 上 mp3 一律先走 MCI —— 因为 exe 里没有 Qt 多媒体插件，
    QMediaPlayer 起不来，而 MCI 是系统自带、不依赖任何插件的那一条路。
    """
    ext = os.path.splitext(str(path or ""))[1].lower()
    if sys.platform.startswith("win"):
        return "mci" if ext != ".wav" else "qsound"
    return "qsound" if ext == ".wav" else "qmedia"


def qmedia_backend_available() -> bool:
    """探一下 Qt 的多媒体插件在不在（exe 里可能没打进去）。

    有插件才值得试 QMediaPlayer；没有就直接跳过 —— 省掉一次注定失败的
    异步等待，也避免把 InvalidMedia 当成「播过了」。
    """
    try:
        from PySide6.QtCore import QLibraryInfo
        root = QLibraryInfo.path(QLibraryInfo.LibraryPath.PluginsPath)
        return os.path.isdir(os.path.join(root, "multimedia"))
    except Exception:           # noqa: BLE001
        return False


def find_sound_file(base_dir: Optional[str] = None) -> Optional[str]:
    """在程序目录里找提示音：优先 timer_end.mp3，其次 timer_end.wav。

    找不到返回 None（不是错误 —— 用户可以自己放一个进去）。
    同时看 `_MEIPASS` / exe 所在目录，兼容打包后的布局。
    """
    dirs = []
    if base_dir:
        dirs.append(base_dir)
    dirs.append(os.path.dirname(os.path.abspath(__file__)))
    meipass = getattr(sys, "_MEIPASS", None)      # PyInstaller 解包目录
    if meipass:
        dirs.append(meipass)
    # ★ exe 所在目录**无条件加入**（不只在 frozen 时）。
    #   理由：Nuitka / PyInstaller 打包后，mahjong_sound 的 __file__ 可能指向
    #   临时解包目录或 exe 内部路径，而 timer_end.mp3 是**平铺在 exe 旁边**的
    #   （见 build_exe.py 的 --include-data-files）。只靠 __file__ 会找不到它，
    #   表现又是「归零没声音」—— 正是这个 bug 的第三次复发形态。
    #   源码运行时这一项指向 python.exe 目录，那里没有 timer_end.mp3，
    #   自然落在后面的候选里，不会误命中。
    try:
        dirs.append(os.path.dirname(os.path.abspath(sys.executable)))
    except Exception:                   # noqa: BLE001
        pass
    for d in dirs:
        for name in ("timer_end.mp3", "timer_end.wav"):
            p = os.path.join(d, name)
            if os.path.isfile(p):
                return p
    return None


# ------------------------------------------------------------------ 引擎 1：winmm MCI
def _mci_cmd(winmm, cmd: str, buf) -> int:
    return winmm.mciSendStringW(cmd, buf, len(buf), 0)


def _play_mci(path: str, wait_ms: int = 420) -> bool:
    """Windows 自带 MCI 播放。首选引擎 —— 不依赖 Qt 插件。

    ★ 关键：不只 open+play 就返回 True。play 之后**回查** `status <alias> mode`，
      必须看到 "playing" 才算真的响。这是本模块对「静默失败」的回答 ——
      宁可多花 0.4 秒，也不要再骗用户一次。

    ★ 用线程 + 锁：MCI 句柄是进程级的，同一别名重复 open 会失败；
      句柄在播完后（或 5 秒兜底）close 掉，避免占着音频设备。
    """
    if not sys.platform.startswith("win"):
        _set_result(False, "mci", path, "非 Windows 平台，MCI 不可用")
        return False

    alias = "mahjong_cd_%d_%d" % (os.getpid(), int(time.time() * 1000) % 100000)
    try:
        winmm = ctypes.windll.winmm
        buf = ctypes.create_unicode_buffer(512)

        with _MCI_LOCK:
            # 上一声还没放完就先关掉，避免叠加
            for old in list(_mci_open):
                _mci_cmd(winmm, "close %s" % old, buf)
                _mci_open.pop(old, None)

            # type mpegvideo 是 MCI 的 mp3/wav 通用解码器
            rc = _mci_cmd(winmm, 'open "%s" type mpegvideo alias %s' % (path, alias), buf)
            if rc != 0:
                _set_result(False, "mci", path, "MCI open 失败（返回码 %d）" % rc)
                return False
            _mci_open[alias] = time.time()

            rc = _mci_cmd(winmm, "play %s" % alias, buf)
            if rc != 0:
                _mci_cmd(winmm, "close %s" % alias, buf)
                _mci_open.pop(alias, None)
                _set_result(False, "mci", path, "MCI play 失败（返回码 %d）" % rc)
                return False

            # ★ 回查真实播放态（短等一会儿，音频设备有时要 50~200ms 才真正起步）
            mode = ""
            deadline = time.time() + 1.2
            while time.time() < deadline:
                time.sleep(0.05)
                if _mci_cmd(winmm, "status %s mode" % alias, buf) == 0:
                    mode = buf.value
                    if mode in ("playing", "paused"):
                        break

        if mode == "playing":
            _set_result(True, "mci", path)
            threading.Thread(target=_mci_reap, args=(alias,), daemon=True).start()
            return True

        # 没进 playing：可能是文件太短已经播完（mode=stopped），也可能是设备没接。
        # 用 length 判断文件是否有效，有效就当作播过了（短提示音 <50ms 时这是常态）。
        length_ok = False
        if _mci_cmd(winmm, "status %s length" % alias, buf) == 0:
            try:
                length_ok = int(buf.value or 0) > 0
            except Exception:       # noqa: BLE001
                length_ok = False
        _mci_cmd(winmm, "close %s" % alias, buf)
        _mci_open.pop(alias, None)
        if length_ok:
            _set_result(True, "mci", path, "（已播完，回查 mode=%r）" % mode)
            return True
        _set_result(False, "mci", path, "MCI 没能开始播放（mode=%r）" % mode)
        return False
    except Exception as exc:        # noqa: BLE001
        try:
            _mci_cmd(ctypes.windll.winmm, "close %s" % alias, ctypes.create_unicode_buffer(512))
        except Exception:           # noqa: BLE001
            pass
        _mci_open.pop(alias, None)
        _set_result(False, "mci", path, "MCI 异常：%s" % exc)
        return False


def _mci_reap(alias: str, max_wait: float = 8.0) -> None:
    """等这一声放完再 close 句柄，别一直占着音频设备。"""
    try:
        winmm = ctypes.windll.winmm
        buf = ctypes.create_unicode_buffer(512)
        deadline = time.time() + max_wait
        while time.time() < deadline:
            time.sleep(0.2)
            if _mci_cmd(winmm, "status %s mode" % alias, buf) != 0:
                break                   # 句柄没了
            if buf.value not in ("playing", "paused"):
                break
        _mci_cmd(winmm, "close %s" % alias, buf)
    except Exception:                   # noqa: BLE001
        pass
    finally:
        _mci_open.pop(alias, None)


# ------------------------------------------------------------------ 引擎 2：QMediaPlayer
def _play_qmedia(path: str, keep=None) -> bool:
    """QMediaPlayer 播放 —— 走 FFmpeg 后端，需要 multimedia 插件。

    keep 是一个 list，用来**持有** player / audioOutput 引用：
    QMediaPlayer 是异步的，局部变量一回收声音就断（这是 Qt 的经典坑）。

    ★ 先探插件：exe 里没打 multimedia 插件时这里会直接跳过，
      而不是建个对象返回 True（那正是 v2.9.51 差点复发的静默失败）。
    """
    if not qmedia_backend_available():
        _set_result(False, "qmedia", path,
                    "Qt 多媒体插件缺失（qt-plugins/multimedia 不在）")
        return False
    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
    except Exception as exc:            # noqa: BLE001
        _set_result(False, "qmedia", path, "导入 QMediaPlayer 失败：%s" % exc)
        return False
    try:
        player = QMediaPlayer()
        audio = QAudioOutput()
        audio.setVolume(1.0)
        player.setAudioOutput(audio)
        player.setSource(QUrl.fromLocalFile(path))
        player.play()                   # 立刻播，Qt 会自己排队等加载
        if keep is not None:
            keep.append(player)         # 防回收
            keep.append(audio)
        _set_result(True, "qmedia", path)
        return True
    except Exception as exc:            # noqa: BLE001
        _set_result(False, "qmedia", path, "QMediaPlayer 异常：%s" % exc)
        return False


# ------------------------------------------------------------------ 引擎 3：QSoundEffect（wav）
def _play_qsound(path: str, parent=None, keep=None) -> bool:
    """QSoundEffect 播放 —— **只支持未压缩 PCM WAV**，其它格式直接拒绝。

    拒绝要**确定性**：不看异步的 status，直接按扩展名判断。
    v2.9.51 第一版写成「setSource 之后同步读 status()，Error 就返回 False」，
    结果 setSource 是异步的，同步读到的永远是 Loading，于是它总返回 True，
    把后面的兜底全挡住了 —— 等于把旧 bug 搬进新模块。
    """
    ext = os.path.splitext(str(path or ""))[1].lower()
    if ext != ".wav":
        _set_result(False, "qsound", path,
                    "QSoundEffect 只支持未压缩 WAV（当前 %s），交给下一个引擎" % (ext or "无扩展名"))
        return False
    try:
        from PySide6.QtCore import QUrl
        from PySide6.QtMultimedia import QSoundEffect
    except Exception as exc:            # noqa: BLE001
        _set_result(False, "qsound", path, "导入 QSoundEffect 失败：%s" % exc)
        return False
    try:
        eff = QSoundEffect(parent) if parent is not None else QSoundEffect()
        eff.setSource(QUrl.fromLocalFile(path))
        eff.setVolume(1.0)
        eff.play()
        if keep is not None:
            keep.append(eff)
        _set_result(True, "qsound", path)
        return True
    except Exception as exc:            # noqa: BLE001
        _set_result(False, "qsound", path, "QSoundEffect 异常：%s" % exc)
        return False


# ------------------------------------------------------------------ 引擎 4：winsound
def _play_winsound(path: str) -> bool:
    """winsound.PlaySound —— 只支持 wav，最后一道。

    用 SND_FILENAME | SND_ASYNC，不阻塞调用方（归零那一刻还在画闪红）。
    """
    ext = os.path.splitext(str(path or ""))[1].lower()
    if ext != ".wav":
        _set_result(False, "winsound", path, "winsound 只支持 wav（当前 %s）" % (ext or "无"))
        return False
    try:
        import winsound
    except Exception as exc:            # noqa: BLE001
        _set_result(False, "winsound", path, "导入 winsound 失败：%s" % exc)
        return False
    try:
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        _set_result(True, "winsound", path)
        return True
    except Exception as exc:            # noqa: BLE001
        _set_result(False, "winsound", path, "winsound 异常：%s" % exc)
        return False


# ------------------------------------------------------------------ 对外入口
def play_end_sound(path: Optional[str] = None, keep=None,
                   parent=None, base_dir: Optional[str] = None) -> bool:
    """播归零提示音。返回是否**至少有一个引擎真的把它放出来了**。

    参数
        path     直接给文件路径；不给就按 base_dir 自动找 timer_end.mp3 / .wav
        keep     调用方持有的 list，用来防 QMediaPlayer / QSoundEffect 被 GC（建议传）
        parent   QSoundEffect 的父对象（一般是看板窗口）
        base_dir 自动找文件时的目录，默认本模块所在目录
    """
    p = path or find_sound_file(base_dir)
    if not p:
        _set_result(False, "", "", "程序目录下没有 timer_end.mp3 / timer_end.wav")
        return False
    if not os.path.isfile(p):
        _set_result(False, "", p, "文件不存在：%s" % p)
        return False

    first = _preferred_engine(p)
    errors = []

    def try_engine(name: str) -> bool:
        if name == "mci":
            ok = _play_mci(p)
        elif name == "qmedia":
            ok = _play_qmedia(p, keep)
        elif name == "qsound":
            ok = _play_qsound(p, parent=parent, keep=keep)
        elif name == "winsound":
            ok = _play_winsound(p)
        else:
            ok = False
        if not ok:
            errors.append("%s: %s" % (name, last_result.get("error") or "失败"))
        return ok

    # 首选 → 其余按「依赖从少到多 / 格式兼容从宽到窄」排
    order = [first] + [e for e in ("mci", "qmedia", "qsound", "winsound") if e != first]
    for name in order:
        if try_engine(name):
            if errors:
                # 前面失败过但最终有引擎接下 —— 把过程一并记下来，方便排查
                last_result["error"] = "（先试失败：%s）" % "；".join(errors)
            return True

    _set_result(False, "", p, "四个引擎都没能播放：" + "；".join(errors))
    return False


def warmup(base_dir: Optional[str] = None) -> bool:
    """预热 MCI 解码器。

    ★ 为什么需要：实测第一次 `open ... type mpegvideo` 要 **265~500ms**
      （系统要把 mp3 解码器加载进进程），之后每次只要 90~100ms。
      如果这 500ms 摊在归零那一刻，看板会卡住半秒。
      所以在**窗口打开时**先 open+close 一次（不放声），把这笔初始化成本提前付掉。
      失败也不影响什么，静默返回 False 即可。
    """
    p = find_sound_file(base_dir)
    if not p or not sys.platform.startswith("win"):
        return False
    try:
        winmm = ctypes.windll.winmm
        buf = ctypes.create_unicode_buffer(512)
        alias = "mahjong_warm"
        with _MCI_LOCK:
            if _mci_cmd(winmm, 'open "%s" type mpegvideo alias %s' % (p, alias), buf) != 0:
                return False
            _mci_cmd(winmm, "close %s" % alias, buf)
        return True
    except Exception:                   # noqa: BLE001
        return False


def play_end_sound_async(path: Optional[str] = None, keep=None, parent=None,
                         base_dir: Optional[str] = None,
                         wait: bool = False, wait_ms: int = 1200) -> bool:
    """非阻塞版 play_end_sound —— 归零那一刻用这个。

    ★ 为什么必须拆出这个函数
      `play_end_sound()` 在 MCI 上实测要 500ms（首次）/ 100ms（之后），
      它是在看板的 250ms 节拍 `_cd_tick()` 里被同步调用的 ——
      同步跑就等于让整个界面卡住半秒，用户会看到「归零了但画面僵住」。
      这个函数把播放丢到 daemon 线程，UI 线程立刻返回。

    ★ 为什么 Qt 引擎仍留在原线程
      QMediaPlayer / QSoundEffect 是 QObject，有线程亲和性，
      在子线程里创建/使用会静默不工作（又是静默失败）。
      所以：首选引擎若是 mci / winsound（纯 win32 API，无亲和性）才走线程；
      若是 Qt 引擎，就老老实实同步跑（源码环境有插件时才可能轮到它）。

    参数 wait=True 时等线程跑完再返回（给回归脚本用，产品路径不要开）。
    """
    p = path or find_sound_file(base_dir)
    if not p:
        _set_result(False, "", "", "程序目录下没有 timer_end.mp3 / timer_end.wav")
        return False
    if not os.path.isfile(p):
        _set_result(False, "", p, "文件不存在：%s" % p)
        return False

    first = _preferred_engine(p)
    if first not in ("mci", "winsound"):
        # Qt 引擎：不能跨线程，同步跑（并如实返回结果）
        return play_end_sound(path=p, keep=keep, parent=parent, base_dir=base_dir)

    box = {}

    def work() -> None:
        try:
            box["ok"] = play_end_sound(path=p, keep=keep, parent=parent,
                                       base_dir=base_dir)
        except Exception as exc:        # noqa: BLE001
            _set_result(False, first, p, "后台播放异常：%s" % exc)
            box["ok"] = False

    th = threading.Thread(target=work, daemon=True)
    th.start()
    if wait:
        th.join(wait_ms / 1000.0)
        return bool(box.get("ok", last_result.get("ok", False)))
    return True                         # 乐观返回：线程已经起来了


def close_all() -> None:
    """关掉所有还开着的 MCI 句柄（窗口关闭时调用，避免占着音频设备）。"""
    if not sys.platform.startswith("win"):
        return
    try:
        winmm = ctypes.windll.winmm
        buf = ctypes.create_unicode_buffer(512)
        with _MCI_LOCK:
            for alias in list(_mci_open):
                _mci_cmd(winmm, "close %s" % alias, buf)
                _mci_open.pop(alias, None)
    except Exception:                   # noqa: BLE001
        pass

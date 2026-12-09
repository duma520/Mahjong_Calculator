# -*- coding: utf-8 -*-
"""国标麻将算番器 —— **Web 版（手机/平板浏览器算番）的服务端**，附带页面内部用的 JSON 路由

★ 先分清两件事（v2.6.0）：
    · **给其它程序调用的「API」是 `mahjong_core`，不是这个文件**：
        能 import 的： from mahjong_core import MahjongFanCalculator   # 或 score_hand()
        不能 import 的： Mahjong_Calculator.exe --hand "..." --json
                        （开发时用 python mahjong_core.py --hand "..." --json）
        这两种方式都**不需要 HTTP、不需要端口、不需要先启动谁**。
    · ★ v2.9.0 读番：算完番可以把「合计 N 番」念出来（音频在程序目录的《数字》子目录）。
      **别的程序要用不用复制我们的文件** —— 把程序目录告诉它就行：
        · 进程内： score_hand(..., readout=True, base_dir=r"C:\Mahjong_Calculator",
                             voice_set="晓辰", voice_gap=180)
        · 命令行： Mahjong_Calculator.exe --hand "..." --readout --dir "C:\Mahjong_Calculator"
                   （加 `--voice-set 女声` 换语音包；★ v2.9.59 起默认用「晓辰」）
        · HTTP  ： GET /api/readout?total=123  → 中文读法 + 每段音频的文件名与下载地址
                   （加 `&set=女声` 换语音包；默认「晓辰」）
    · ★ v2.9.3 《数字》下可以放**多套**录音（一套一个子目录，目录名＝语音包名）；
    · 本文件只为**浏览器**服务：内联一份单文件 Web 客户端（手机/平板打开就能算番），
      `/api/*` 是这份页面自己用的路由。**默认不需要口令**（想加门槛再传 --token）。

单独运行（起 Web 版服务）：
    python mahjong_api.py [--host 127.0.0.1] [--port 8718] [--token 口令] [--anon web,info] [--verbose]
也可以由主程序内嵌启动：Mahjong_Calculator.py →「设置 → Web 版 → 启动 Web 版」（Ctrl+Alt+A）
（两者用同一份代码，行为一致）。

★ 默认只监听 127.0.0.1（仅本机可访问）。若要对局域网/手机开放，
   显式传 --host 0.0.0.0（建议只在自家网络用；需要门槛时再加 --token）。

★ 免口令白名单（v2.5.0）：设了口令后，可以**分项**允许某些东西「不用口令也能用」，
   主程序里在「设置 → Web 版 → 免口令访问设置…」逐项勾选（含 Web 客户端）。分组：
     web   = Web 客户端页面 + 牌面图（/、/web、/index.html、/manifest、/favicon、/tiles/*）
     debug = 自测页 /debug        info = /api/health·/version·/tiles·/fan_table·/help
     score = /api/score           waits = /api/waits·/waits_all·/wins
   默认等同于旧行为：web + debug 免口令，其余 `/api/*` 要口令。
   单独跑服务时用 `--anon web,score` 指定（`--anon none` = 全部要口令）。

★ Web 版界面布局与桌面版一致（v2.4.4，改 Web 布局请先看桌面版怎么排）：
    ① 牌选择区（索 / 筒 / 万 / 字牌 四行，点一下加一张、长按或右键减一张；
       ★ v2.8.0：圆点只显示张数，点它不再减牌；
       ★ v2.9.18：一张牌跨几类就并排几个彩色圆点（立牌红/暗杠紫/明杠橙/碰蓝/吃绿/胡牌金））
    ② 模式行（★ v2.9.5：重置 + 立牌/吃/碰/明杠/暗杠，重置在最左边；重置 = 全部复位；
       ★ v2.8.0：再点一次当前模式按钮 = 取消该模式，回到「立牌」；★ 重置要建在模式按钮之前）
    ③ 选项区固定四行：□自摸 □和绝张 □抢杠和/杠上开花 □海底捞月/妙手回春 ／
       风圈 ／ 风位 ／ 花牌（8 张小图 + 「N 张」；花牌**不在牌池里**）
    ④ 已选牌（副露 / 立牌 / 和张 / 花牌 + 提示行）→ ⑤ 听牌候选 → ⑥ 算番结果
       ★ v2.8.1：**已选牌这一整块都能点掉**，不必整手「重置」—— 点副露任意一张（含暗杠牌背）
       ＝撤销那一组吃/碰/杠；点立牌一张＝减一张；点和张＝取消和张；点花牌行一张＝取消那张花牌。

接口一览（全部返回 JSON，UTF-8；错误返回 {"ok":false,"error":"..."}）
    GET  /                ★ Web 版算番器（手机/平板/电脑浏览器直接打开就能算番）
    GET  /debug           浏览器自测页（表单 + 实时结果）
    GET  /manifest.webmanifest  可「添加到主屏」的应用清单
    GET  /tiles/<编号>.png     牌面图片（B1~B9/T1~T9/W1~W9/F1~F4/J1~J3/S1~S4/P1~P4/empty）
    GET  /api/help        接口说明（纯文本）
    GET  /api/health      存活探测 → {"ok":true,"server":"mahjong-api"}
    GET  /api/version     版本 / 牌张编码表 / 规则文件
    GET  /api/tiles       34 张牌：{tid, code, name, suit, num}
    GET  /api/fan_table   81 番种：[{value, fans:[{name, definition}]}]
    GET  /api/score?...   算番（GET 简写形式）
    POST /api/score       算番（推荐）
    POST /api/waits       听牌：13 张 → 每张听牌的番数
    POST /api/waits_all   听牌（不筛起和分，含不足 8 分的候选）
    POST /api/wins        /api/waits 的别名
    ★ v2.9.0 读番（把「合计 N 番」念出来）：
    GET  /api/readout?total=123   念法 + 音频清单：[{"word","file","url"}]（别的程序直接放音）
    POST /api/readout             同上（JSON 体：{"total":123,"speak":false}）
    GET  /audio/<文件名>          取读番音频片段（牌面图那样按白名单放行）
    另外 /api/score 的请求体加 "readout":true 会在结果里附 "readout" 字段；
    加 "speak":true 则在**这台电脑上**念出来（手机端请用 /api/readout 自己放音）。
    ★ v2.9.3 选语音包：《数字》下可以放**多套**录音（一套一个子目录，目录名就是包名，
    如 `数字\\鲸宝\\`、`数字\\女声\\`）。用哪一套一共有三个层次，就近覆盖：
        ① 请求参数：`/api/readout?total=123&set=女声`（POST 里写 "set"）；
        ② 服务器端默认：桌面端「设置 → 通用 → 语音包」（★ v2.9.59 起默认「晓辰」），
           起服务时也可用 `--voice-set 名字` 指定；/api/version 会报 voice_set / voice_sets；
        ③ 页面自己的选择：Web 页面上「语音：」下拉（存在浏览器本地，刷新还在）。
    取音频：默认套用 `/audio/<文件名>`，指定套用 `/audio/<语音包>/<文件名>`
    （读番接口返回的 url 已经带好包名，页面直接放就行）。
    名字不认识 / 那套被删了会自动回退（默认包 → 《数字》根目录 → 第一个可用包），不会没声音。
    ★ v2.9.1 自动读番的默认值：桌面端「设置 → 通用 → 默认开启自动读番」（默认开）会把
    Web 页面「🔊 读番」的初始状态也设成开（渲染进页面的 SPEAK_DEFAULT），
    所以**无论用桌面端还是手机/平板，都默认自动读番**；页面自己点过就以页面选择为准。
    起服务时可用 `--speak-default 0` 把页面默认改成关；/api/version 会报 speak_default。

牌张编码（与界面、图片文件名一致）
    B1~B9 = 1~9 筒    T1~T9 = 1~9 索    W1~W9 = 1~9 万
    F1~F4 = 东 南 西 北               J1~J3 = 中 发 白
    S1~S4 = 春 夏 秋 冬               P1~P4 = 梅 兰 竹 菊（花牌，每张 1 分、不计起和分）

请求体（POST，JSON）
{
  "melds": [ {"kind":"chi",  "tiles":["W1","W2","W3"], "concealed":false},
             {"kind":"kong", "tiles":["B7","B7","B7","B7"], "concealed":true} ],
  "concealed": ["W4","W5","W6","..."],        # 或 "counts":{"W4":2,...}
  "win": "W6",                                 # 可省；省了取 concealed 最后一张
  "options": {"tsumo":true, "last_tile":false, "rob_kong":false,
              "kong_bloom":false, "last_draw":false, "last_discard":false,
              "round_wind":"东", "seat_wind":"南",
              "flowers":2,                     # 花牌张数（每张 1 分）
              "flower_tiles":["S1","P4"]},     # 也可直接给花牌代码
  "readout": true,                             # ★ v2.9.0 结果里附读番（念法与音频清单）
  "speak": false                               # ★ 顺手在本机念出来（手机端用 /api/readout）
}
读番相关参数（★ v2.9.3）：`set=女声` 选用《数字》下的哪一套录音（不给＝服务器端默认，★ v2.9.59 默认「晓辰」）。

张数口径（易错）：`concealed` 是「整手牌」且**包含和张**，长度必须 = 14 - 3×副露数；
`win` 只用来指出其中哪一张是和张（可省，则取 concealed 最后一张）。
拿「13 张立牌 + 1 张和张」算番时，要把和张也拼进 concealed（听牌接口相反：给 13 张）。
杠虽然占 4 张实体牌，但按 1 个面子折算，所以 1 个杠 + 3 面子 + 将 = concealed 11 张。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, List, Optional, Tuple
from urllib.parse import parse_qs, quote, unquote, urlparse

from mahjong_stats import (StatsDB, hand_sig, user_key_from,  # noqa: E402
                           fans_text, fans_split)

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from mahjong_core import (APP_VERSION, BADGE_COLORS, BADGE_DARK_TEXT,  # noqa: E402
                          BADGE_ORDER,
                          BADGE_TEXTS, FLOWER_BADGE_COLORS,
                          FLOWER_BADGE_TEXT, flower_badge_colors,
                          flower_badge_palette_of, flower_badge_text,
                          MahjongFanCalculator, Meld, Options,
                          TILE_CODES, VOICE_DIR_NAME, VOICE_SET_DEFAULT, VoicePlayer,
                          all_badges, code_of, count_voice_clips, find_voice_dir,
                          name_of, num_of, readout_info, resolve_voice_dir, suit_of,
                          tile_of, voice_name_ok, voice_set_label, voice_set_names,
                          voice_set_of, voice_set_ok, voice_sets)
# ★ v2.9.61：Web 端改成「服务器把整句拼好发过来」——气口由服务器统一控制
#   （浏览器逐段播 mp3 时，段间间隔是浏览器自己决定的，服务器设的气口管不着）
try:
    import mahjong_voice_mix as _MIX
except Exception:       # noqa: BLE001
    _MIX = None

APP_NAME = "国标麻将算番器"
# ★ v2.9.7：Web 客户端（手机/平板/浏览器）的标题 —— 与桌面端区分开
WEB_TITLE = "国标算番器客户端"
API_NAME = "mahjong-api"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8718

SUIT_NAMES = {0: "筒", 1: "索", 2: "万", 3: "风", 4: "箭", 5: "花"}

# ★ v2.9.61：字与字之间的气口（毫秒）。0＝无气口（掐掉静音直接拼）。
#   数值真源在 mahjong_voice_mix（GAP_*），这里只做兜底副本，免得模块缺失时开不了服务。
VOICE_GAP_DEFAULT = 180
VOICE_GAP_MIN = 0
VOICE_GAP_MAX = 300
try:
    if _MIX is not None:
        VOICE_GAP_DEFAULT = int(_MIX.GAP_DEFAULT_MS)
        VOICE_GAP_MIN = int(_MIX.GAP_MIN_MS)
        VOICE_GAP_MAX = int(_MIX.GAP_MAX_MS)
except Exception:       # noqa: BLE001
    pass


def _gap_of(value) -> int:
    """把气口时长收拾成合法整数（0 是合法值，不能用 `or 默认值`）"""
    if value is None or value == "":
        return VOICE_GAP_DEFAULT
    try:
        v = int(round(float(value)))
    except (TypeError, ValueError):
        return VOICE_GAP_DEFAULT
    return max(VOICE_GAP_MIN, min(VOICE_GAP_MAX, v))


class ApiError(Exception):
    """请求错误（返回 400）"""

    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


# ------------------------------------------------------------------ 引擎封装

class Engine:
    """线程安全的算番引擎封装（引擎本身只读，这里再加一把锁更稳妥）"""

    def __init__(self, rules_path: Optional[str] = None, base_dir: Optional[str] = None,
                 speak_default: bool = True, voice_set: Optional[str] = None,
                 voice_gap: Optional[int] = None):
        self._lock = threading.Lock()
        self._calc = MahjongFanCalculator(rules_path=rules_path)
        # ★ v2.9.0：读番音频（《数字》目录）从哪儿找 —— 默认就找本文件所在目录
        self.base_dir = base_dir
        # ★ v2.9.1：Web 页面「🔊 读番」的默认状态（桌面端设置里的「默认开启自动读番」）
        self.speak_default = bool(speak_default)
        # ★ v2.9.3：**服务器端默认用哪一套录音**（《数字》下的子目录名，如「鲸宝」；
        #   空＝用默认包 VOICE_SET_DEFAULT）。请求里带 `set=` 可以覆盖它。
        self.voice_set = str(voice_set or "")
        # ★ v2.9.61：字与字之间的气口（桌面端「设置 → 每字间隔」传进来；
        #   Web 端跟着服务器走，手机不需要自己设置）
        self.voice_gap = _gap_of(voice_gap)
        self._voice: Optional[VoicePlayer] = None

    # ---- 读番（★ v2.9.0；★ v2.9.3 支持选语音包）
    def voice_dir(self, voice_set: Optional[str] = None) -> Optional[str]:
        """当前该用哪一套录音目录（voice_set=None → 用服务器端默认）"""
        name = self.voice_set if voice_set is None else str(voice_set or "")
        return resolve_voice_dir(name, self.base_dir)

    @staticmethod
    def _with_urls(info: dict) -> dict:
        """给每段音频补一个下载地址（文件名是中文，按 URL 规范转义）

        ★ v2.9.3：地址里带上语音包（`/audio/<语音包>/<文件>`），这样页面选了哪套就播哪套；
        根目录那套（没有包名）仍是 `/audio/<文件>`。
        """
        pack = str(info.get("voice_set") or "")
        head = "/audio/" + (quote(pack) + "/" if pack else "")
        info["clips"] = [dict(c, url=(head + quote(c["file"])) if c["file"] else "")
                         for c in info["clips"]]
        return info

    def readout(self, total: int, prefix: bool = True,
                voice_set: Optional[str] = None) -> dict:
        """「合计 N 番」怎么念：中文读法 + 每段音频（别的程序拿去自己放音即可）"""
        info = readout_info(total, base_dir=self.base_dir, prefix=prefix,
                            voice_set=self.voice_set
                            if voice_set is None else voice_set)
        info["gap_ms"] = _gap_of(self.voice_gap)
        return self._with_urls(info)

    def speak(self, total: int, prefix: bool = True,
              voice_set: Optional[str] = None) -> dict:
        """在本机念出来（Windows）；手机/浏览器端请拿 /api/readout 自己放音"""
        with self._lock:
            if self._voice is None:
                self._voice = VoicePlayer()
            voice = self._voice
        info = readout_info(total, base_dir=self.base_dir, prefix=prefix,
                            voice_set=self.voice_set if voice_set is None else voice_set)
        played = False
        if info["ok"]:
            played = voice.play([c["path"] for c in info["clips"]],
                                voice_dir=str(info.get("dir") or "") or None,
                                gap_ms=self.voice_gap)
        info["gap_ms"] = _gap_of(self.voice_gap)
        self._with_urls(info)
        info["played"] = played
        return info

    # ---- 拼好的整句音频（★ v2.9.61，给 Web 端一次取走）
    def readout_wav(self, total: int, prefix: bool = True,
                    voice_set: Optional[str] = None) -> Optional[bytes]:
        """把「合计 N 番」拼成一整段 WAV（气口按服务器端设置）

        为什么需要它：浏览器逐段播 mp3 时，段间间隔由浏览器自己决定
        （每段 onended 到下一段出声之间不定），服务器设的气口根本管不着。
        改成服务器拼好一整段发过来，气口才真正由电脑端统一控制，
        手机上也不再有段间抖动。

        返回 None 表示拼不出来（没有 ffmpeg / 缓存没预热好 / 缺音频），
        调用方应回退到「逐段取 mp3」的老路子。
        """
        if _MIX is None:
            return None
        info = readout_info(total, base_dir=self.base_dir, prefix=prefix,
                            voice_set=self.voice_set
                            if voice_set is None else voice_set)
        if not info.get("ok"):
            return None
        vdir = str(info.get("dir") or "") or None
        if not vdir:
            return None
        chunks = []
        missing = False
        for c in info["clips"]:
            pcm = _MIX.read_pcm(str(c["path"]), vdir)
            if pcm is None:
                missing = True
                break
            chunks.append(pcm)
        if missing:
            # ★ v2.9.62：缓存没建好时**就地补建**，而不是直接回 503。
            #   手机第一次点读番、或刚换过语音包、或别人拿到 exe 第一次跑，
            #   缓存都可能是空的；这时回 503 会让页面静默退回逐段播 mp3，
            #   气口又不受控了 —— 正是「Web 气口跟电脑端不一样」的第三个来源。
            #   补建只需一次（之后 read_pcm 直接命中），耗时可接受。
            try:
                _MIX.build_cache(vdir, force=False)
            except Exception:       # noqa: BLE001
                return None
            chunks = []
            for c in info["clips"]:
                pcm = _MIX.read_pcm(str(c["path"]), vdir)
                if pcm is None:
                    return None
                chunks.append(pcm)
        if not chunks:
            return None
        try:
            return _MIX.compose_wav(chunks, int(self.voice_gap))
        except Exception:       # noqa: BLE001
            return None

    # ---- 工具
    def tiles_of(self, codes) -> List[int]:
        out = []
        for c in codes:
            if not isinstance(c, str) or c not in TILE_CODES:
                raise ApiError("无效的牌张代码：%r（应为 B1~B9/T1~T9/W1~W9/F1~F4/J1~J3）" % (c,))
            out.append(tile_of(c))
        return out

    def parse_melds(self, data) -> List[Meld]:
        melds: List[Meld] = []
        if data in (None, ""):
            return melds
        if not isinstance(data, list):
            raise ApiError("melds 必须是数组")
        for i, item in enumerate(data):
            if isinstance(item, dict):
                kind = str(item.get("kind") or item.get("type") or "").lower()
                codes = item.get("tiles") or item.get("codes") or []
                concealed = bool(item.get("concealed", False))
            elif isinstance(item, (list, tuple)):
                kind, codes, concealed = "chi", list(item), False
            else:
                raise ApiError("melds[%d] 格式不对" % i)
            kind = {"chi": "chi", "chow": "chi", "吃": "chi",
                    "pong": "pong", "peng": "pong", "碰": "pong",
                    "kong": "kong", "gang": "kong", "杠": "kong",
                    "mkong": "kong", "akang": "kong"}.get(kind, kind)
            if kind not in ("chi", "pong", "kong"):
                raise ApiError("melds[%d].kind 应为 chi/pong/kong，收到 %r" % (i, kind))
            tiles = self.tiles_of(codes)
            want = 4 if kind == "kong" else 3
            if len(tiles) != want:
                raise ApiError("melds[%d] 需要 %d 张牌，收到 %d 张" % (i, want, len(tiles)))
            if kind != "chi" and len(set(tiles)) != 1:
                raise ApiError("melds[%d] 碰/杠 必须是同一种牌" % i)
            if kind == "chi":
                t = sorted(tiles)
                if not (t[0] + 1 == t[1] and t[1] + 1 == t[2]
                        and num_of(t[0]) + 2 == num_of(t[2])):
                    raise ApiError("melds[%d] 吃 必须是同花色相连的 3 张" % i)
            melds.append(Meld(kind, tuple(tiles), concealed))
        return melds

    def parse_concealed(self, data) -> List[int]:
        if isinstance(data, dict):                    # {"W4":2,"T3":1}
            codes: List[str] = []
            for code, n in data.items():
                try:
                    cnt = int(n)
                except Exception:                     # noqa: BLE001
                    raise ApiError("counts[%s] 张数不是整数" % code)
                if cnt < 0:
                    raise ApiError("counts[%s] 张数不能为负" % code)
                codes.extend([code] * cnt)
            return self.tiles_of(codes)
        if not isinstance(data, list):
            raise ApiError("concealed 必须是数组或 {牌:张数} 对象")
        return self.tiles_of(data)

    def readout_request(self, body: dict) -> dict:
        """读番接口的请求体解析（GET 查询串 / POST JSON 共用）

        {"total":123,"prefix":true,"speak":false,"set":"晓辰"} → 念法 + 音频清单
        ★ v2.9.3：`set`（别名 voice_set / pack）＝用《数字》下哪一套录音；不给就用服务器端默认。
        """
        raw = body.get("total", body.get("n"))
        if raw in (None, ""):
            raise ApiError("缺少 total（要念的番数），例：/api/readout?total=123")
        try:
            total = int(str(raw).strip())
        except Exception:                             # noqa: BLE001
            raise ApiError("total 必须是整数，收到 %r" % (raw,))
        if total < 0:
            raise ApiError("total 不能是负数，收到 %d" % total)
        prefix = body.get("prefix")
        with_prefix = True if prefix is None else \
            str(prefix).lower() not in ("0", "false", "no", "off")
        # ★ v2.9.3：语音包（不给＝服务器端默认；给了就用它，名字不认识会自动回退）
        pack = None
        for key in ("set", "voice_set", "pack"):
            if body.get(key) not in (None, ""):
                pack = str(body[key]).strip()
                break
        if body.get("speak"):
            return self.speak(total, prefix=with_prefix, voice_set=pack)
        return self.readout(total, prefix=with_prefix, voice_set=pack)

    def parse_options(self, data) -> Options:
        d = data or {}
        if not isinstance(d, dict):
            raise ApiError("options 必须是对象")
        flowers = d.get("flowers")
        ft = d.get("flower_tiles")
        if ft is not None:
            if not isinstance(ft, list):
                raise ApiError("options.flower_tiles 必须是数组")
            flowers = len([c for c in ft if c])
        try:
            flowers = max(0, int(flowers or 0))
        except Exception:                             # noqa: BLE001
            raise ApiError("options.flowers 必须是整数 0~8")
        if flowers > 8:
            raise ApiError("options.flowers 最多 8 张")
        rw = d.get("round_wind", "东")
        sw = d.get("seat_wind", "东")
        for label, v in (("round_wind", rw), ("seat_wind", sw)):
            if v not in ("东", "南", "西", "北"):
                raise ApiError("options.%s 应为 东/南/西/北，收到 %r" % (label, v))
        return Options(
            tsumo=bool(d.get("tsumo", False)),
            last_tile=bool(d.get("last_tile", False)),
            rob_kong=bool(d.get("rob_kong", False)),
            kong_bloom=bool(d.get("kong_bloom", False)),
            last_draw=bool(d.get("last_draw", False)),
            last_discard=bool(d.get("last_discard", False)),
            round_wind=rw, seat_wind=sw, flowers=flowers,
        )

    # ---- 业务
    @staticmethod
    def score_json(score) -> dict:
        return {
            "total": int(score.total),
            "base": int(score.base),
            "flowers": int(score.flowers),
            "reach_standard": bool(score.ok),
            "pattern": score.pattern,
            "message": score.message,
            "fans": [{"name": n, "value": v} for n, v in score.fans],
            # ★ v2.9.39：落选番种 + 人话解释（回答「为什么没算 X 番」）
            "dropped": [{"name": n, "value": v, "by": by}
                        for n, v, by in getattr(score, "dropped", [])],
            "explain": getattr(score, "explain_text", "") or "",
        }

    def score(self, body: dict) -> dict:
        melds = self.parse_melds(body.get("melds"))
        concealed = self.parse_concealed(body.get("concealed"))
        opts = self.parse_options(body.get("options"))
        win = body.get("win")
        win_tid = None if win in (None, "") else self.tiles_of([win])[0]
        self.check_shape(melds, concealed, win_tid)
        with self._lock:
            res = self._calc.score(melds, concealed, win_tid, opts)
        out = self.score_json(res)
        out.update({
            "ok": True,
            "win": code_of(win_tid) if win_tid is not None else (
                code_of(concealed[-1]) if concealed else None),
            "melds": [[code_of(t) for t in m.tiles] for m in melds],
        })
        # ★ v2.9.0 读番：只要 "readout"（清单）/ "speak"（本机出声）任一为真就附上读番信息
        if body.get("readout") or body.get("speak"):
            out["readout"] = (self.speak(res.total) if body.get("speak")
                              else self.readout(res.total))
        return out

    def check_shape(self, melds: List[Meld], concealed: List[int],
                    win_tid: Optional[int]) -> None:
        """输入合法性前置校验（不合法直接 400，而不是返回一个 0 番结果）"""
        want = 14 - 3 * len(melds)
        if len(concealed) != want:
            raise ApiError("concealed 应为 %d 张（14 - 3×副露数 %d），收到 %d 张"
                           % (want, len(melds), len(concealed)))
        if win_tid is not None and win_tid not in concealed:
            raise ApiError("win（和张 %s）不在 concealed 里" % code_of(win_tid))
        total = [0] * 34
        for t in concealed:
            total[t] += 1
        for m in melds:
            for t in m.tiles:
                total[t] += 1
        over = [code_of(i) for i, v in enumerate(total) if v > 4]
        if over:
            raise ApiError("有牌超过 4 张：%s（请检查输入）" % "、".join(over))

    def waits(self, body: dict, only_reach: bool = True) -> dict:
        melds = self.parse_melds(body.get("melds"))
        concealed = self.parse_concealed(body.get("concealed"))
        opts = self.parse_options(body.get("options"))
        want = 14 - 3 * len(melds)
        if len(concealed) != want - 1:
            raise ApiError("听牌时 concealed 应为 %d 张（14 - 3×副露数 - 1），收到 %d 张"
                           % (want - 1, len(concealed)))
        with self._lock:
            tiles = self._calc.waiting_tiles(melds, concealed)
            items = []
            for t in tiles:
                s = self._calc.score(melds, list(concealed) + [t], t, opts)
                if only_reach and not s.ok:
                    continue
                item = self.score_json(s)
                item.update({"tile": code_of(t), "name": name_of(t)})
                items.append(item)
        items.sort(key=lambda it: (-it["total"], it["tile"]))
        return {"ok": True, "count": len(items),
                "concealed": [code_of(t) for t in concealed],
                "waits": items}

    def tiles_table(self) -> List[dict]:
        out = []
        for tid in range(34):
            out.append({"tid": tid, "code": code_of(tid), "name": name_of(tid),
                        "suit": SUIT_NAMES.get(suit_of(tid), "?"), "num": num_of(tid)})
        return out

    def fan_table(self) -> List[dict]:
        with self._lock:
            rows = self._calc.fan_table()
        return [{"value": v,
                 "fans": [{"name": n, "definition": d} for n, d in items]}
                for v, items in rows]

    def version(self) -> dict:
        rules = getattr(self._calc, "rules_path", "")
        voice_dir = self.voice_dir()
        sets = voice_sets(self.base_dir)
        return {"ok": True, "server": API_NAME, "app": APP_NAME,
                # ★ v2.9.38：版本号。以前这里没有，Web 端没法显示「服务端是哪一版」
                "version": APP_VERSION,
                "engine_fans": len(getattr(self._calc, "fan_values", {})),
                "rules_file": os.path.basename(rules) if rules else "",
                "rules_loaded": bool(getattr(self._calc, "rules", None)),
                # ★ v2.9.0 读番：音频目录 + 片段数 + 本机能不能出声
                # ★ v2.9.3：语音包（可选哪几套 / 服务器端默认用哪一套）
                "voice_dir": voice_dir or "",
                "voice_clips": count_voice_clips(self.base_dir, self.voice_set),
                "voice_set": voice_set_of(voice_dir),
                "voice_set_default": VOICE_SET_DEFAULT,
                # ★ v2.9.61：字间气口（毫秒，0＝无气口）—— Web 端与别的程序都按它念
                "voice_gap": int(self.voice_gap),
                "voice_set_server": self.voice_set,
                "voice_sets": [{"name": s["name"], "label": voice_set_label(str(s["name"])),
                                "clips": s["clips"]} for s in sets],
                "voice_can_play": VoicePlayer.available(),
                # ★ v2.9.1：Web 页面「🔊 读番」的默认状态（别的程序也能据此跟着念）
                "speak_default": bool(self.speak_default)}


# ------------------------------------------------------------------ HTTP 层

HELP_TEXT = __doc__

# ------------------------------------------------------------------ 牌面图
# Web 客户端直接用程序自带的《麻将图》里的 PNG（B1~B9/T1~T9/W1~W9/F1~F4/J1~J3/S1~S4/P1~P4/empty）
import re                                                      # noqa: E402

TILE_FILE_RE = re.compile(r"^(?:B[1-9]|T[1-9]|W[1-9]|F[1-4]|J[1-3]|S[1-4]|P[1-4]|empty)\.png$")

# ★ v2.9.0：读番音频（《数字》目录）按白名单放行，别的文件名一律 404。
# ★ v2.9.2：录音改成「一个文件＝一个中文词」，白名单也随之改成**词形匹配**
#   （合计 / 番 / 1~3 个中文数字词 + .mp3/.wav）—— 重录增删片段都不用改代码。
#   防目录穿越靠 `voice_name_ok()` 里「不含 / 与 \\」那两条。

# ------------------------------------------------------------------ 免口令白名单
# ★ v2.5.0：设了口令后，哪些东西可以「不用口令也能用」由调用方（GUI 设置）逐项勾选。
#   口令为空时本来就不校验口令，这里不生效。
#   分组表：key → 该组的路径；**以 "*" 结尾表示前缀匹配**，否则要求路径完全相等
#   （注意 "/" 必须当「精确项」——写成前缀就会把一切路径都放行）
ANON_GROUPS = {
    "web":   ("/", "/web", "/index.html", "/manifest.webmanifest",
               "/favicon.ico", "/apple-touch-icon.png", "/tiles/*",
               "/audio/*",
               # ★ v2.9.62：整句拼好的 WAV。它和 /audio/* 性质一样（只是服务器拼好的读番语音），
               #   不放它进来就会出 401：手机拿不到整句就退回逐段播 mp3，
               #   气口就又不受控了（v2.9.61 漏掉的一处）
               "/voice.wav",
               # ★ v2.9.35：大屏看板网页版 —— 电视盒子没地方输口令，
               #   跟着「Web 客户端」一起免口令最合理（关掉 web 组就一起要口令）
               "/wall", "/api/wall",
               # ★ v2.9.49：网页四区块配色 —— 手机打开页面就要先拿到配色，
               #   若需口令会先闪一版默认色（甚至拿不到）；它只吐四个色值，
               #   不泄漏任何别的设置，跟 web 组一起免口令是安全的。
               "/api/client_cfg"),
    "debug": ("/debug",),
    "info":  ("/api/health", "/api/version", "/api/tiles",
               "/api/fan_table", "/api/help",
               "/api/readout"),      # ★ v2.9.0：读番属于查询类接口
    "score": ("/api/score",
               "/api/stats",
               "/api/stats_detail",   # ★ v2.9.9：逐手明细跟统计走（不然点明细会被 401 挡回）
               "/api/set_nick"),      # ★ v2.9.12：设昵称跟算番走（不然免口令的手机设不了）
    "waits": ("/api/waits", "/api/waits_all", "/api/wins"),
}
# 默认值：与 v2.4.x 行为完全一致（Web 页面/牌面图/自测页免口令，`/api/*` 要口令）
ANON_DEFAULT = ("web", "debug")

# ★ v2.7.5：Web 页面模式行里的两个「工具按钮」——默认**都不显示**
#   （对只想算番的人来说它们是干扰：一个是开发者自测页，一个是换口令）。
#   想用就在桌面端「设置 → Web 版 → 页面按钮显示设置…」里勾上（或命令行 --show debug,token）。
WEB_SHOW_ITEMS = (
    ("debug", "接口自测页", "页面上的「接口自测页」按钮（打开 /debug 表单页，逐项试接口）"),
    ("token", "换口令", "页面上的「换口令」按钮（换成新口令后记在浏览器里）"),
)
WEB_SHOW_KEYS = [k for k, _, _ in WEB_SHOW_ITEMS]
WEB_SHOW_DEFAULT: Tuple[str, ...] = ()      # 默认：两个都不显示

# ★ v2.9.7：统计面板「显示哪些列」—— 两端（桌面端统计窗口 / Web 统计弹窗）共用同一套 key
STATS_COL_ITEMS = (
    ("user",    "用户"),
    ("nick",    "昵称"),        # ★ v2.9.12：用户在客户端「设置」里自己填的
    ("ctype",   "客户端"),
    ("os",      "系统"),        # ★ v2.9.12：鸿蒙 6.0 / Android / iOS 17.0
    ("browser", "浏览器"),      # ★ v2.9.12：微信 / Chrome / 华为浏览器
    ("dev",     "设备型号"),    # ★ v2.9.12：三星 SM-S918U（安卓16+/鸿蒙/iOS 常为空）
    ("ip",      "IP"),
    ("ua",      "UA（设备）"),
    ("fan",     "合计番数"),
    ("cnt",     "次数"),
    ("reach",   "达标"),
    ("last",    "最近"),
    ("fans",    "番种"),        # ★ v2.9.9：番种汇总（「无番和×3、碰碰和×1」）
)
STATS_COL_KEYS = tuple(k for k, _ in STATS_COL_ITEMS)
# Web 客户端默认＝用户指定的 7 列 + v2.9.12 认人四件套（不含 UA：手机上 UA 基本没用，
# 还占地方；也不含「番种」——那串字太长，手机上会挤爆；想要就在「设置 → 统计列」里勾）
STATS_COLS_WEB_DEFAULT = ("user", "nick", "ctype", "os", "browser", "dev",
                          "ip", "fan", "cnt", "reach", "last")
# 桌面端默认＝全部列全开（能把 UUID / IP / UA / 番种都摊开，方便认人）
STATS_COLS_DESKTOP_DEFAULT = STATS_COL_KEYS
# ★ v2.9.9：老设置里没有的新列，启动时自动补到末尾（用户从没见过这一列，
#   不算违背他的选择；只有他**主动勾掉过**才尊重他的选择——见 stats_cols_new_merged）
STATS_COL_NEW_KEYS = ("fans",) + ("nick", "os", "browser", "dev")   # v2.9.12

# ★ v2.9.10：**逐手明细**「显示哪些列」—— 与统计列同一套机制，两端（桌面明细窗口 /
#   Web 明细面板）共用同一套 key。明细是 v2.9.9 才有的，所以没有「老设置」要补。
DETAIL_COL_ITEMS = (
    ("day",     "日期"),
    ("time",    "时间（毫秒）"),
    ("nick",    "昵称"),        # ★ v2.9.12：这一手牌时该用户填的昵称（改名不改历史）
    ("ctype",   "客户端"),
    ("os",      "系统"),        # ★ v2.9.12
    ("browser", "浏览器"),      # ★ v2.9.12
    ("dev",     "设备型号"),    # ★ v2.9.12
    ("ip",      "IP"),
    ("ua",      "UA（设备）"),
    ("fan",     "番数"),
    ("base",    "起番"),
    ("reach",   "达标"),
    ("fans_n",  "番种数"),
    ("fans",    "番种"),
)
DETAIL_COL_KEYS = tuple(k for k, _ in DETAIL_COL_ITEMS)
# Web 客户端默认：原来 6 列 + v2.9.12 认人四件套（手机上横向放不下 14 列，
# 先给「认得出这一手」最有用的几列；想要剩下的在「设置 → 明细列」里勾上）
DETAIL_COLS_WEB_DEFAULT = ("time", "nick", "ctype", "os", "browser", "dev",
                           "ip", "fan", "reach", "fans")
# 桌面端默认＝全部列全开
DETAIL_COLS_DESKTOP_DEFAULT = DETAIL_COL_KEYS
# ★ v2.9.12：明细列第一次有新列要补（老用户升级后自动勾上，不勾就永远看不到）
DETAIL_COL_NEW_KEYS = ("nick", "os", "browser", "dev")

# ★ v2.9.22：桌面端「统计」页最下面那张「最近记录」表显示哪几列 ——
#   这张表**只有桌面端有**（Web 统计弹窗只有「按人聚合 + 逐手明细」两张），
#   所以这套 key 不参与「电脑端统一下发给手机」，只存在桌面设置里。
#   以前这 8 列是写死在 _build_stats_page 里的，v2.9.22 起可勾选。
REC_COL_ITEMS = (
    ("time",    "时间"),
    ("nick",    "昵称"),
    ("ctype",   "客户端"),
    ("user",    "用户"),
    ("os",      "系统"),
    ("browser", "浏览器"),
    ("dev",     "设备型号"),
    ("ip",      "IP"),
    ("ua",      "UA（设备）"),
    ("fan",     "番数"),
    ("base",    "起番"),
    ("reach",   "达标"),
    ("fans_n",  "番种数"),
    ("fans",    "番种"),
)
REC_COL_KEYS = tuple(k for k, _ in REC_COL_ITEMS)
# 默认＝原来写死的那 8 列，顺序也照旧（升级后第一眼看到的和以前一模一样）
REC_COLS_DEFAULT = ("time", "nick", "ctype", "fan", "base", "reach",
                    "fans_n", "fans")


def _cols_normalize(val, keys, default) -> tuple:
    """列序规整的**唯一实现**（统计列 / 明细列共用）：去非法、去重、保序。

    全部不合法就退回默认值；**绝不返回空**（空列＝表格全白，等于功能坏了）。
    """
    if isinstance(val, (list, tuple)):
        res, seen = [], set()
        for k in val:
            k = str(k)
            if k in keys and k not in seen:
                seen.add(k)
                res.append(k)
        if res:
            return tuple(res)
    return tuple(default)


def _cols_new_merged(val, keys, default, new_keys) -> tuple:
    """★ v2.9.24 起已废弃：主程序不再调它，也不要再新调。

    原意：老设置 + 新增列，把用户没见过的新列补到末尾。
    真实后果：它分不清「用户主动勾掉」与「老版本没这个字段」，
    于是把用户刚删掉的列在下次启动又补回来（设置存不住）。
    保留函数只为兼容旧脚本；主程序一律用 normalize。
    """
    cur = list(_cols_normalize(val, keys, default))
    for k in new_keys:
        if k in keys and k not in cur:
            cur.append(k)
    return tuple(cur)


def stats_cols_normalize(val, default=STATS_COLS_WEB_DEFAULT) -> tuple:
    """把任意输入（JSON / 设置项）规整成合法的**统计列**序"""
    return _cols_normalize(val, STATS_COL_KEYS, default)


def detail_cols_normalize(val, default=DETAIL_COLS_WEB_DEFAULT) -> tuple:
    """把任意输入规整成合法的**明细列**序（★ v2.9.10）"""
    return _cols_normalize(val, DETAIL_COL_KEYS, default)


def rec_cols_normalize(val, default=REC_COLS_DEFAULT) -> tuple:
    """把任意输入规整成合法的**最近记录列**序（★ v2.9.22）"""
    return _cols_normalize(val, REC_COL_KEYS, default)


def stats_cols_new_merged(val, default=STATS_COLS_DESKTOP_DEFAULT,
                          new_keys=STATS_COL_NEW_KEYS) -> tuple:
    """★ v2.9.9：老设置 + 新增列 —— 把用户没见过的**新列**补到末尾

    为什么需要：v2.9.8 存下来的设置里没有 `fans`，如果直接沿用，用户升级后
    「番种」列永远不出现，等于新功能白做。但也不能无脑用默认值覆盖 —— 那会
    把用户自己勾掉的列又勾回来。所以只补「新版本才有的 key」，且补到末尾。

    ★ v2.9.24：主程序已不再调用本函数（见 _cols_new_merged 的说明）。
    """
    return _cols_new_merged(val, STATS_COL_KEYS, default, new_keys)


def detail_cols_new_merged(val, default=DETAIL_COLS_DESKTOP_DEFAULT,
                           new_keys=DETAIL_COL_NEW_KEYS) -> tuple:
    """★ v2.9.10 旧接口；★ v2.9.24 起主程序不再调用。"""
    return _cols_new_merged(val, DETAIL_COL_KEYS, default, new_keys)

WEB_CLIENT = r"""<!doctype html>
<html lang="zh-CN"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="theme-color" content="#2f7ff0">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="麻将算番">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="apple-touch-icon" href="/tiles/J1.png">
<title>__APP_TITLE__</title>
<style>
:root{--blue:#2f7ff0;--bg:#f4f6fa;--card:#fff;--line:#dde3ec;--grey:#6b7684;--red:#e74c3c;
 /* ★ v2.9.25：按钮专用「危险色」—— 跟牌区语义色 --red 分开，改它不会影响牌面圆点/番数 */
 --danger:#c0392b;--danger-dk:#a93226;
 /* ★ v2.7.0 牌尺寸全部改成变量：这组默认值 = 「布局：38px（默认）」，
    与老版本逐个像素一致（38/52、34/46、28/38、间距 3/4）；
    ★ v2.8.4 起其余档位由 JS 按 W/38 **等比缩放这 12 个值**（不再看屏幕），
    选「38px（默认）」时清掉内联变量回到这里 ⇒ 老布局一个像素都不差 */
 --tw:38px;--th:52px;--pw:34px;--ph:46px;
 --gw:4px;--pgap:3px;
 --fw:34px;--fh:46px;--fwi:28px;--fhi:38px;
 --ww:28px;--wh:38px;
 /* ★ v2.7.6 按钮尺寸档位（客户端模式行「按钮：…」循环切换，共 5 档）：
    这组默认值 = 升级前的样子（字号 15px、内边距 7/11px）——
    选「默认（3/5）」这一档时 JS 会把内联变量清掉、回落到这里 ⇒ 与老版本逐像素一致 */
 --btn-fs:15px;--btn-pad-y:7px;--btn-pad-x:11px}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{margin:0;background:var(--bg);color:#1f2937;
 font-family:system-ui,-apple-system,"Microsoft YaHei",sans-serif;font-size:15px}
header{position:sticky;top:0;z-index:9;background:var(--blue);color:#fff;
 padding:10px 12px;display:flex;align-items:center;gap:8px;box-shadow:0 1px 6px #0002;
 /* ★ v2.9.7：标题要**严格居中**（不受左右控件宽度影响），用绝对定位实现。
    position:sticky 本身就提供定位上下文，h1 的 left:50% 以 header 为基准 */
 justify-content:space-between}
/* ★ v2.9.7：标题绝对定位到正中间（严格居中，不受左右控件宽度影响）。
   窄屏兜底：屏幕太窄时标题改为常规流、铺满一行，避免和两侧下拉重叠 */
header h1{font-size:16px;margin:0;font-weight:600;
 position:absolute;left:50%;transform:translateX(-50%);
 white-space:nowrap;pointer-events:none}
header .st{font-size:11px;opacity:.9;white-space:nowrap;margin-left:auto}
/* ★ v2.9.7：顶栏里的「布局/按键」——同尺寸变量，跟底部按钮一起缩放 */
header .selwrap{color:#fff;opacity:.95}
header select{background:#fff}
/* ★ v2.9.7：窄屏（手机竖屏）—— 顶栏放不下「两个下拉 + 居中标题」，改成两行：
   第一行标题，第二行左右两个下拉。宁可换行，也不让标题被压住。 */
@media (max-width:560px){
  header{flex-wrap:wrap;row-gap:6px}
  header h1{position:static;transform:none;order:-1;width:100%;
            text-align:center;pointer-events:auto}
  header .st{margin-left:auto}
}
main{padding:10px 10px 120px;max-width:760px;margin:0 auto}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;
 padding:8px 10px;margin:0 0 10px}

/* ★ v2.9.49：四组按钮的区块底色（模式 / 开关 / 风圈 / 风位）
   这四色由服务端「上墙设置 → 网页配色」决定，默认马卡龙；JS 启动时把
   实际色值写进下面这四个变量，所以这里的默认值只是「还没拿到配置时的兜底」，
   与 mahjong_web_blocks.BLOCK_PALETTES["macaron"] 保持一致。
   ★ 注意：这是「区块色」，跟看板的 wall_palette（牌色，同色相渐层）不是一套东西。 */
:root{--blk-mode:#EBBCD0;--blk-opts:#BCEBD0;--blk-rwind:#EBE2BC;--blk-swind:#D0BCEB}
.blk{--_bg:transparent;--_fg:#333333;--_chip:#FFFFFF;--_btnfg:#333333;--_line:#00000000;
 background:var(--_bg);color:var(--_fg);
 border-radius:10px;padding:5px 8px;margin:0 0 6px}
.blk.blk-mode{--_bg:var(--blk-mode)}
.blk.blk-opts{--_bg:var(--blk-opts)}
.blk.blk-rwind{--_bg:var(--blk-rwind)}
.blk.blk-swind{--_bg:var(--blk-swind)}
/* 深色区块：文字转白、小方框改半透明白（纯白会像贴了块膏药）
   ★ v2.9.49 注意 --_btnfg 不能跟着 --_fg 走：小方框是「半透明白」，
     框里的字若也用白就成了白字压白底（对比度 1.0，等于看不见）。
     所以按钮文字固定深色，跟着「框」走而不是跟着「区块」走。 */
.blk.dark{--_fg:#FFFFFF;--_chip:rgba(255,255,255,.72);--_btnfg:#2A2A2A}
/* 区块内的普通按钮跟着区块走；.on（选中）与 .warn（重置）保持自己的语义色 */
.blk button:not(.on):not(.warn){background:var(--_chip);color:var(--_btnfg)}
.blk .mod button:not(.on):not(.warn){background:var(--_chip);color:var(--_btnfg)}
/* 复选框 / 单选框的方框颜色跟随文字色（否则深底上黑框看不见） */
.blk.dark input[type=checkbox],.blk.dark input[type=radio]{accent-color:#FFFFFF}
/* ★ v2.9.50：四块改成「两行两列」的网格 —— 互不嵌套，谁也不把底色盖到别人身上。
   v2.9.49 的做法是让开关组自带底色（.modrow>.inline-opts），那只是把「被包住」
   这件事画得像四色，DOM 里粉块仍然裹着绿块。用户 m06603 要求真正的两行两列，
   所以改由网格布局承载位置，内层不再需要任何补丁样式。
   ★ 宽屏两列（≥560px），窄屏（手机竖屏 420px 这类）自动折成一列 —— 一列时每块
     独占一整行，按钮不会被压扁，四块依然互不覆盖。
   ★ 四块是 .blkgrid 的直接子项、同一层级，所以 .blk 不再需要 margin：
     间距全交给 gap，避免「网格 gap + margin」叠成双倍空隙。 */
.blkgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));
 gap:6px 8px;align-items:start}
.blkgrid>.blk{margin:0}
/* ★ v2.9.53：这四块里的按键一律不换行（用户 m07910「这4个区域的按键不要自动换行」）。
   分两层：
   ① CSS 保证「绝不折行」——三个行容器 nowrap，按钮 flex:0 0 auto（只按内容宽排、
      不被拉伸也不被压缩），再配 white-space:nowrap，字永远不会断成两行。
   ② 列数交给 JS 实测（.blkgrid.onecol）：两列所需宽 = 第一行两块较大的 +
      第二行两块较大的 + 列间距，放得下就两行两列，放不下整个网格退成四行一列
      （用户 m07934 允许）。不用媒体查询写死 px 断点，是因为按钮宽度会随
      「布局 / 按键」两档设置变化，固定断点在某些档位下必然判错。 */
.blkgrid .btns,.blkgrid .mod,.blkgrid .modrow{flex-wrap:nowrap}
.blkgrid .btns>button,
.blkgrid .modrow>button,
.blkgrid .modrow>.mod>button{white-space:nowrap;flex:1 1 0;min-width:0}
/* ★ v2.9.63：改成「同块内等宽铺满整行」（用户 m02691：「碰 和 吃 的按键太窄了，
   不好按，按第二排4按键按键的宽度，其他排的按键也平均按这个宽度，然后自动调节
   每个按键的宽度」）。
   上一版（v2.9.53）是 flex:0 0 auto —— 只按内容宽排、不拉伸，实测 390px 屏：
   重置 44 / 立牌 44 / **吃 29 / 碰 29** / 明杠 44 / 暗杠 44，而第二排四个是
   61/76/76/91。同一屏里宽窄差三倍，单字键只有 29px，确实难点中。
   现在每块内部一律 flex:1 1 0 均分整行，同块内绝对等宽；块与块之间的差异只剩
   「按钮个数」（模式块 6 个、其余 4 个），所以模式块每个略窄 —— 那是 6 个键挤一行
   的物理结果，不是漏改。
   ★ .mod 用 display:contents 把内层 5 个模式键「提升」到 .modrow 的 flex 上下文，
     让「重置 + 立牌/吃/碰/明杠/暗杠」共 6 个成为同一行的 6 等分。不这么做的话
     重置是先占一份、剩下 5 个再分，重置会明显宽于另外 5 个 —— 那正是用户截图里
     参差不齐的来源之一。 */
.blkgrid .modrow>.mod{display:contents}
/* ★ 测量专用：syncBlockCols 要量「不换行到底需要多宽」，按钮必须回到内容宽。
   否则 flex:1 会把每个按钮量成「当前列宽 ÷ 按钮数」，结果永远是「放得下」，
   四行一列的判断就彻底失效（窄屏该退一列时却硬撑两列，按钮被压扁）。 */
.blkgrid .blk.measuring .btns>button,
.blkgrid .blk.measuring .modrow>button,
.blkgrid .blk.measuring .modrow>.mod>button{flex:0 0 auto}
/* ★ v2.9.63：只靠 flex:1 1 0 还不够 —— flex 均分的是「内容空间」，
   各按钮的左右 padding 不一样时不打平。实测横屏：「重置」是 .warn、padding 11px，
   另外 5 个 padding 4px，结果是 74.3 / 60.3 五连 —— 依然参差。
   改用 grid 的「列数 = 子项数、每列 1fr」，宽度/边框/padding 全部算进 1fr 里，
   子项数变了也自动跟着变（不用写死 6）。测量时（.measuring）退回 flex，
   否则量到的是均分后的宽度，四行一列的判断会失效。 */
.blkgrid .btns,
.blkgrid .modrow{display:grid;grid-auto-flow:column;grid-auto-columns:1fr;
 align-items:center;justify-items:stretch}
.blkgrid .blk.measuring .btns,
.blkgrid .blk.measuring .modrow{display:flex}
/* 兜底：块内放不下时横向滚动，绝不裁掉按钮、也绝不折行。平时不出滚动条。 */
.blkgrid>.blk{overflow-x:auto;overflow-y:hidden}
/* 一列时按钮左右留白收紧，给窄屏再多腾约 40px —— 用户说的「左右宽度自动适用」 */
.blkgrid.onecol{grid-template-columns:minmax(0,1fr)}
.blkgrid.onecol .btns>button,
.blkgrid.onecol .modrow>button,
.blkgrid.onecol .modrow .mod>button{padding-left:6px;padding-right:6px}
/* ★ v2.9.53：一列且收到 6px 仍放不下（360px 手机：开关块要 305px、行容器只有 287px，
   差 18px），再收紧一档到 3px 并把按钮间距从 6px 降到 4px。
   —— 不写媒体查询断点，由 JS 量完再加 .tight：按钮宽度跟着「布局 / 按键」两档
   设置变，写死 px 在某些档位下会判错（同一条理由见上）。 */
.blkgrid.tight .btns>button,
.blkgrid.tight .modrow>button,
.blkgrid.tight .modrow .mod>button{padding-left:3px;padding-right:3px}
.blkgrid.tight .btns,.blkgrid.tight .mod{gap:4px}
/* ★ v2.9.53：收到 3px 还差一点点（360px 下开关块 310px vs 可用 303px，差 7px），
   最后一档 2px + 间距 3px。仍由 JS 量完才加 —— 只在最窄的屏上出现。 */
.blkgrid.tight2 .btns>button,
.blkgrid.tight2 .modrow>button,
.blkgrid.tight2 .modrow .mod>button{padding-left:2px;padding-right:2px}
.blkgrid.tight2 .btns,.blkgrid.tight2 .mod{gap:3px}
/* ★ v2.9.63：改 grid 等分后，「需要宽度」比 flex 时代大了一截（390px 屏开关块
   tight2 要 359px、可用只有 348px，差 11px）。只差这么一点就掉到收小字太亏，
   所以补一档「留白收到 1px + 按钮间距 1px + 字距 -0.2px」，字号仍是 15px。
   实测 390px：区开关块 359 → 345px（可用 348），放得下且不裁字。
   —— 这一档只压留白与字距，不动字号，肉眼几乎看不出变化。 */
.blkgrid.tight3 .btns>button,
.blkgrid.tight3 .modrow>button,
.blkgrid.tight3 .modrow .mod>button{padding-left:1px;padding-right:1px;
 letter-spacing:-0.2px}
.blkgrid.tight3 .btns,.blkgrid.tight3 .mod{gap:1px;column-gap:1px}
/* ★ v2.9.63：再往下就是「文字本身放不下」了（320px 屏：开关块内容宽 290px，
   可用 278px，差 12px；均分后每键 63px 装不下「☐ 海底捞月」的 83px 文字，
   只能溢出被裁）。前三档收紧的都是留白，这一档才收字号 —— 15px → 12px，
   实测 320px 下需要宽度降到 223px，278px 里放得下且不再裁字。
   ★ 只动字号与字距，不动 --btn-fs（那是「按键」设置档位，用户自己选的，
     全局改动会影响到别处的按钮）。 */
.blkgrid.ultra .btns>button,
.blkgrid.ultra .modrow>button,
.blkgrid.ultra .modrow>.mod>button{font-size:12px;padding-left:0;padding-right:0;
 letter-spacing:-0.2px}
.blkgrid.ultra .btns,.blkgrid.ultra .mod{gap:1px;column-gap:1px}
.card h2{font-size:13px;color:var(--grey);margin:0 0 6px;font-weight:600}
.row{display:flex;align-items:center;gap:6px;min-height:46px;flex-wrap:wrap}
.row .lb{width:44px;flex:none;color:var(--grey);font-size:13px}
.tiles{display:flex;gap:var(--gw);flex-wrap:wrap;align-items:center}
.tiles img{width:var(--pw);height:var(--ph);display:block}
/* ★ v2.9.56：立牌区「空位虚线框」。原来是 #dde3ec（表格线的颜色）配 1px 虚线，
   在白卡底上实测几乎看不见 —— 用户要的是「更直观地知道牌的数量」，就得看得清。
   现在：边框加深到 #9aa8b8、虚线改为 4/3 的疏密、加极浅底色，尺寸跟牌一样大。 */
.tiles .ph{width:var(--pw);height:var(--ph);border:1px dashed #9aa8b8;border-radius:4px;
 background:#f7f9fc;display:flex;align-items:center;justify-content:center;
 color:#b9c2cd;font-size:11px;box-sizing:border-box}
.meldgap{display:inline-block;width:10px;flex:none}
.empty{color:#9aa3ae;font-size:13px}
.tot{font-size:30px;font-weight:700;line-height:1.1}
.tot.low{color:var(--red)}
.tags{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
.tag{background:#eef3fb;border:1px solid #d6e3fa;border-radius:6px;padding:2px 6px;font-size:13px}
.tag b{color:var(--blue);margin-right:4px}
/* ★ v2.9.39：落选番种的解释区 */
#explain .by{color:#9aa0a6;font-size:12px}
.waits{display:flex;flex-wrap:wrap;gap:6px}
.wait{border:1px solid var(--line);border-radius:8px;background:#fff;padding:4px 6px;
 display:flex;flex-direction:column;align-items:center;min-width:52px;cursor:pointer}
.wait.on{border-color:var(--blue);background:#eaf2ff}
.wait img{width:var(--ww);height:var(--wh)}
.wait span{font-size:11px;color:var(--grey)}
.wait span.low{color:var(--red)}
.btns{display:flex;gap:6px;flex-wrap:wrap}
button{font:inherit;font-size:var(--btn-fs);border:1px solid var(--line);background:#fff;
 border-radius:8px;padding:var(--btn-pad-y) var(--btn-pad-x);cursor:pointer}
button.on{background:var(--blue);border-color:var(--blue);color:#fff}
/* ★ v2.9.25：「重置」是**破坏性**按钮，做成红底白字、明显比旁边的模式按钮更「烫手」——
   以前是浅橙底深橙字，跟蓝色「立牌」挨在一起，手机小屏上老点错 —— 清空整手牌的操作不能离模式按钮这么像。
   白字在 --danger(#c0392b) 上对比度 5.44:1，达到 WCAG AA 正文标准；
   hover/active 再压深一档（#a93226，6.62:1），按下有明确的视觉反馈。 */
button.warn{background:var(--danger);border-color:var(--danger);color:#fff;font-weight:700}
button.warn:hover{background:var(--danger-dk);border-color:var(--danger-dk)}
button.warn:active{background:var(--danger-dk);border-color:var(--danger-dk)}
button:active{transform:translateY(1px)}
/* ★ v2.7.9：页面不足一屏时「跳转」按钮置灰；被跳转到的区块闪一下边框作为反馈 */
button:disabled{opacity:.45;cursor:default}
.card.flash{outline:2px solid var(--blue);outline-offset:2px}
/* ★ v2.8.3：「布局」「按键」是下拉框（原来是一圈圈循环的按钮，选起来费劲）——
   跟 button 同一套尺寸变量，所以「按键」档位一变它也一起变 */
select{font:inherit;font-size:var(--btn-fs);border:1px solid var(--line);background:#fff;
 border-radius:8px;padding:var(--btn-pad-y) var(--btn-pad-x);cursor:pointer;max-width:46vw}
.selwrap{display:inline-flex;align-items:center;gap:4px;color:var(--grey);font-size:var(--btn-fs)}
.mod{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px}
/* ★ v2.9.5：「重置」挪到「立牌」左边 —— 与模式按钮同一行、一起换行，不再单独占一行
   （`flex:1 1 0` 让模式块可以压到 0 宽：窄屏时是**行内**继续换行，而不是整块跳到下一行） */
.modrow{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:6px}
.modrow .mod{margin-bottom:0;flex:1 1 0;min-width:0}
.pool{margin:0 0 8px}
.pool .line{display:flex;gap:3px;flex-wrap:wrap}
.tile{position:relative;width:var(--tw);height:var(--th);border:2px solid transparent;border-radius:7px;
 background:#fff;display:flex;align-items:center;justify-content:center;cursor:pointer;
 -webkit-user-select:none;user-select:none;-webkit-touch-callout:none;touch-action:manipulation}
.tile img{width:calc(var(--tw) - 6px);height:calc(var(--th) - 8px);pointer-events:none}
.tile.sel{border-color:var(--blue);background:#eaf2ff}
/* ★ v2.8.0：圆点只显示张数，不再可点 —— pointer-events:none 让点击落到牌上。
   以前它是「−1」减牌按钮，但圆点太像删除键，误触一下手牌就少一张，所以这个操作已取消。
   ★ v2.9.18：一张牌可能同时是立牌 + 碰 + 胡牌 …… 所以改成**一列彩色圆点**：
   每类一个圆点、各显示自己的张数，颜色/顺序/文案与桌面版同源（mahjong_core.BADGE_*，
   由服务端注入成 BADGE_ORDER / BADGE_COLORS / BADGE_TEXTS）。圆点仍然只显示张数、
   不再减牌。容器 44px 宽 ⇒ 一行最多 2 个，再多自动换第二排。 */
.tile .bds{position:absolute;top:-5px;right:-5px;display:flex;flex-wrap:wrap;justify-content:flex-end;
 gap:1px;width:calc(var(--tw) + 6px);pointer-events:none}
.tile .bd{width:20px;height:20px;border-radius:50%;background:var(--red);color:#fff;
 font-size:11px;font-weight:700;line-height:20px;text-align:center;
 box-shadow:0 0 0 2px #fff;pointer-events:none}
.tiles img.clk{cursor:pointer}
.tiles img.clk:active{opacity:.55}
/* ★ 牌池每行必须横排（索/筒/万/字牌 4 行，每行 9/9/9/7 张）——
   不能只靠祖先 .pool 类（v2.4.4 漏过一次：类名没带上，结果每张牌各占一行） */
#pool .line,.pool .line{display:flex;gap:var(--pgap);flex-wrap:wrap;margin:0 0 3px}
#pool .line:last-child,.pool .line:last-child{margin-bottom:0}
/* ★ 花牌小图（选项区第 4 行，与桌面版 FLOWER_SIZE 一样比普通牌小一圈） */
.ftile{position:relative;width:var(--fw);height:var(--fh);border:2px solid transparent;border-radius:7px;
 background:#fff;display:flex;align-items:center;justify-content:center;cursor:pointer}
.ftile img{width:var(--fwi);height:var(--fhi);pointer-events:none}
.ftile.sel{border-color:var(--blue);background:#eaf2ff}
/* ★ v2.9.54：花牌角标 —— 8 张各一个颜色，数字＝已选张数
   与牌池那套 .bds/.bd 分开：牌池角标可能一张牌挂好几个圆点，
   花牌每张只能选一次，一张花牌永远只有一个角标。
   未选中时 .fb 不存在（与牌池「有才显示」同口径）。 */
.ftile .fb{position:absolute;top:-7px;right:-7px;min-width:18px;height:18px;
 padding:0 3px;border-radius:9px;font-size:11px;font-weight:700;line-height:18px;
 text-align:center;box-shadow:0 0 0 2px #fff;pointer-events:none}
.fcount{color:var(--grey);font-size:13px;margin-left:4px}
.tip{color:var(--grey);font-size:12px;line-height:1.6}
  /* ★ v2.9.46：所有模式都隐藏的「说明书」文字 —— 牌选择区那句说明、选项标题、
     复制结果那一栏、底部手机长提示，以及风圈/风位/花牌三个行标签。
     用户 m04632「竖屏模式下，这些都可以不显示」。
     与 .hide-land 的区别：那个只管横屏（留给「已选牌」标题）。
     去标签后仍认得出来：风圈/风位按钮自带「圈/位」字样，花牌行右边有「N 张」计数。 */
  .hide-all{display:none !important}
.dlg{position:fixed;inset:0;background:#0006;display:none;align-items:center;justify-content:center;z-index:20}
.dlg.show{display:flex}
.dlg .box{background:#fff;border-radius:12px;padding:16px;width:min(92vw,360px)}
.dlg input{font:inherit;width:100%;padding:8px;border:1px solid var(--line);border-radius:8px}
footer{position:fixed;left:0;right:0;bottom:0;background:#fff;border-top:1px solid var(--line);
 padding:8px 10px;display:flex;gap:8px;justify-content:center;align-items:center;
 /* ★ v2.9.4：底栏里多了「布局 / 按键 / 设置」，窄屏放不下就换行（2 行也够用） */
 flex-wrap:wrap;row-gap:6px}
footer .selwrap{font-size:var(--btn-fs)}
footer select{max-width:42vw}
.livetot{font-size:12px;color:#2f7ff0;margin-right:auto}
/* ★ v2.9.42：底栏可收起。收起后只留右下角一个小把手，点一下回来 */
body.v42-fbar-hidden footer{display:none}
body.v42-fbar-hidden main{padding-bottom:16px}
#fbar_hide{padding:2px 9px;min-width:0;line-height:1.5;opacity:.72;font-size:13px}
#fbar_hide:hover{opacity:1}
#fbar_show{position:fixed;right:8px;bottom:8px;z-index:20;padding:5px 11px;
 border-radius:8px;border:1px solid var(--line);background:rgba(255,255,255,.96);
 color:#2f7ff0;font-size:14px;line-height:1.2;box-shadow:0 1px 6px #0003;opacity:.85}
#fbar_show:hover{opacity:1}
/* ★ v2.9.48：全屏按钮（在「统计」与收起手柄之间）。
   用户说「先全屏，再点收起，空间不是更大了」—— 两者可以叠加用。
   全屏下底栏依然可用（浏览器不会把它藏起来），所以先全屏再收底栏是有意义的。 */
#btn_full{padding:2px 9px;min-width:0;line-height:1.5;font-size:13px}
.statsdlg .box{width:min(94vw,440px);max-height:84vh;overflow:auto}
.statsdlg table{width:100%;border-collapse:collapse;font-size:13px}
.statsdlg th,.statsdlg td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right}
.statsdlg th:first-child,.statsdlg td:first-child{text-align:left;max-width:150px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.statsdlg .sum{margin:8px 0;font-weight:bold}
.statsdlg select{font:inherit;padding:6px;border:1px solid var(--line);border-radius:8px;max-width:42vw}
/* ★ v2.9.11：弹窗内的**分页标签**（统计弹窗：统计 / 明细；设置弹窗：读番 / 列显示）
   手机上弹窗本来就是一屏，内容一多就「什么都挤在一起」——用标签一页只显示一类内容。 */
.tabs{display:flex;gap:4px;border-bottom:1px solid var(--line);margin:0 0 10px}
.tabs button{border:none;background:none;padding:6px 10px;border-radius:8px 8px 0 0;
 color:var(--grey);font-size:14px;cursor:pointer;position:relative;top:1px}
.tabs button.on{color:#2f7ff0;font-weight:600;background:#eef3fb;
 border:1px solid var(--line);border-bottom-color:#eef3fb}
.tabpane{display:none}
.tabpane.show{display:block}
/* ★ v2.9.29：原来这里有一组 .colswrap 样式，给设置弹窗里「统计列 / 明细列」的
   只读勾选框用。那两块勾选区已整块撤掉，样式跟着删 —— 留着也是死代码。 */
/* ★ v2.9.40：横屏自适应 —— 手机横过来（或平板/桌面宽屏）时自动切紧凑布局，
   竖屏一个像素都不变（下面每条规则都在这个媒体查询里，竖屏永不命中）。

   做三件事（按用户给的横屏截图）：
   ① 牌池 4 行 → 2 行：索+筒 一行、万+字牌 一行；
   ② 模式行（重置 / 立牌 / 吃 / 碰 / 明杠 / 暗杠）压成一行、按钮均分铺满，不再折行；
   ③ main 解除 760px 宽度上限，整屏铺满（横屏 1000px 宽却只渲染 760 宽，两边大片空白）。

   ★ 宽度下限 820px 是算出来的，不是拍的：18 张牌 × 38px(--tw) + 17 个间距 × 3px(--pgap)
     = 735px，加上左右各 12px 内边距 = 759px。低于 820px 时 18 列会横向溢出，
     所以宁可不切两行（回落到竖屏的 4 行），也不让牌池被截掉或出现横向滚动条。
     注：iPhone SE 横屏只有 667px，不会命中本查询，仍是 4 行 —— 那是刻意的兜底。 */
/* ===== ★ v2.9.41：横屏进一步紧凑化（用户 m03251 的四点要求）=====
   ① 顶栏隐藏（截图里没有那条蓝条）；但顶栏里有「布局 / 按键」两个下拉和连接状态，
      直接藏掉入口就没了 —— 所以下面有 JS 把它们搬进底栏的 #fbar_sel，功能不丢。
   ② 风位并入风圈那一行（北风圈右边）。
   ③ 和张并入立牌那一行（立牌右边）。
   ④ 上面三件事横竖屏都要生效，「横屏才做」只是指「紧凑到什么程度」。 */
/* 搬进底栏的两个下拉：白底黑字（底栏是白底，原来在蓝条上是反白的） */
#fbar_sel{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
#fbar_sel .selwrap{color:#333;font-size:13px}
#fbar_sel select{background:#fff;border:1px solid var(--line);border-radius:6px;
  padding:2px 4px;font-size:13px;max-width:38vw}
/* 合并后的行：子容器改成 inline-flex，让两组的牌接在一行里，不要各占一整行 */
.row.merged{flex-wrap:wrap}
.row.merged>div:not(.lb){display:flex;align-items:center;gap:var(--gw);flex-wrap:wrap}
/* 合并时第二组的标签（「风位」/「和张」）左边留一点距离，视觉上分组 */
.row.merged .lb+.btns, .row.merged .lb+.tiles{margin-left:2px}
.row.merged .lb.sep2{margin-left:14px}
/* 被并进来的那一整行（#row_swind / #row_win）：不换行、不占满、左边留间距 */
.row.merged>div.row{margin-left:14px;flex:none;min-height:0}
/* 顶栏隐藏后 main 顶到视口最上面，留一点呼吸 */
body.v41-nobar main{padding-top:8px}

@media (orientation:landscape) and (min-width:820px){
  /* ③ 铺满整屏（底栏是 position:fixed，底部留出它的高度） */
  main{max-width:none;padding:8px 12px 74px}
  /* ① 牌池 2 行 2 列（v2.9.43 起）：#pool 是 2 列网格，而 POOL 正好 4 组
     （索 T / 筒 B / 万 W / 字牌 F+J），按行优先落进 2 列就是：
       第一行 = 索 1-9 | 筒 1-9
       第二行 = 万 1-9 | 字牌 7 张
     ★ 只改布局、不改数据：POOL 数组仍是 4 组，牌的点击/角标逻辑一行没动。
     ★ 这里不能再用 display:contents：那样 34 张牌会逐张填进 2 列、一列一张交错，
       顺序会乱；必须保留 .line 让它自己当网格项。 */
  #pool{display:grid;grid-template-columns:repeat(2,max-content);
        gap:6px 22px;justify-content:start;align-items:start;overflow-x:auto}
  /* ★ v2.9.43：保留 .line 让 4 组花色各成一块（2 行 2 列），
     块内 nowrap 保证 9 张牌排成一行、不折行 */
  #pool .line{display:flex;flex-wrap:nowrap;gap:var(--pgap);margin:0}
  /* ② 模式行压成一行。
     ★ v2.9.53：这里原来是「模式块 flex:1 1 0 等分铺满整行」，但等分会把按钮
     压到小于内容宽，文字只能溢出或折行 —— 与「按键不换行」直接冲突，已废止。
     现在按钮宽度只由内容决定（见 .blkgrid 那几条），横屏只保留更紧凑的左右留白。 */
  .modrow{flex-wrap:nowrap}
  .blkgrid .modrow .mod>button{padding-left:4px;padding-right:4px}
  /* ★ v2.9.63：原来是「重置不参与压缩」= flex:none，结果横屏下重置 54px、
     另外 5 个 64px，仍是参差不齐 —— 与用户「其他排的按键也平均按这个宽度」相违。
     改成同样 flex:1 1 0，横屏竖屏都严格 6 等分（横屏 820px 起才命中本查询）。 */
  .modrow>button.warn{flex:1 1 0;min-width:0}
  /* ★ v2.9.50：原来这里给「被搬进模式行的 #opts」压行（.modrow>.inline-opts）。
     四块改成同级网格后不再搬家，#opts 有自己的格子，这些补丁样式一并撤掉。
     开关块内的按钮在横屏下仍要紧凑：由下面的 .blkgrid 单元格规则统一处理。 */
  /* 横屏宽度充裕，四格仍两列；模式行的「重置」不参与等分 */
  .blkgrid{gap:6px 10px}
  /* ★ v2.9.46：只剩「已选牌」标题是仅横屏隐藏 —— 用户明确要留它在竖屏当分区提示，
     而牌选择区说明/选项标题/复制栏/长提示都改成所有模式都不显示了（见下面 .hide-all）。 */
  .hide-land{display:none !important}
}
</style></head><body>
<header id="topbar">
  <!-- ★ v2.9.7：「布局 / 按键」从底栏搬到顶栏左侧，标题居中 -->
  <span class="selwrap">布局：<select id="lysel" onchange="setLayout(this.value)"></select></span>
  <span class="selwrap">按键：<select id="szsel" onchange="applyBtnSize(this.value)"></select></span>
  <h1>__APP_TITLE__</h1>
  <div class="st" id="st">连接中…</div>
</header>
<main>
  <!-- ① 牌选择区（与桌面版一致：索 / 筒 / 万 / 字牌 四行） -->
  <div class="card" id="c_pool">
    <h2 class="hide-all">牌选择区（点一下加一张；减牌请在下面「已选牌」里点一张）</h2>
    <div class="pool" id="pool"></div>
  </div>

  <!-- ② 模式行（★ v2.9.5：「重置」在「立牌」左边，同一行；★ v2.9.4：读番/语音/布局/按键都搬走了） -->
  <!-- ★ v2.9.49：四组按钮各自一块底色（模式 / 开关 / 风圈 / 风位），
       色值由服务端设置决定，默认马卡龙；这里只挂 blk 类，取色靠 CSS 变量 -->
  <!-- ★ v2.9.50：四组按钮改成**同级网格的四格**（两行两列），谁也不包住谁。
       v2.9.49 是「外层块包住内层块」：横屏把 #opts 搬进 .modrow、把 #row_swind 搬进
       #row_rwind，于是粉色块整条裹住绿色块、黄色块整条裹住紫色块 —— 外层底色必然
       盖到内层，四色看起来只有两种。用户 m06603 明确要求「前面的背景色不覆盖到后面，
       相当于两行两列」。
       现在四格是 .blkgrid 的直接子项：宽屏 2 列（粉绿一行 / 黄紫一行），
       窄屏自动折成一列，四块永远互不重叠。 -->
  <div class="card" id="c_btns">
    <h2 class="hide-all">选项</h2>
    <div class="blkgrid">
      <div class="blk blk-mode" id="row_mode">
        <div class="modrow">
          <button class="warn" id="btn_reset" onclick="resetAll()">重置</button>
          <div class="mod" id="modes"></div>
        </div>
      </div>
      <div class="blk blk-opts" id="row_opts"><div class="btns" id="opts"></div></div>
      <div class="blk blk-rwind" id="row_rwind"><div class="lb hide-all">风圈</div><div class="btns" id="rwind"></div></div>
      <div class="blk blk-swind" id="row_swind"><div class="lb hide-all">风位</div><div class="btns" id="swind"></div></div>
    </div>
    <div class="btns" style="margin-top:8px">
      <button id="btn_debug" style="__SHOW_DEBUG__" onclick="window.open('/debug','_blank')">接口自测页</button>
      <button id="btn_token" style="__SHOW_TOKEN__" onclick="setToken()">换口令</button>
    </div>
    <div class="row"><div class="lb hide-all">花牌</div><div class="tiles" id="flowers"></div>
      <span class="fcount" id="fcount">0 张</span></div>
  </div>

  <!-- ④ 已选牌 -->
  <div class="card">
    <h2 class="hide-land">已选牌</h2>
    <div class="row"><div class="lb">副露</div><div class="tiles" id="m_melds"></div></div>
    <div class="row" id="row_hand"><div class="lb">立牌</div><div class="tiles" id="m_hand"></div></div>
    <div class="row" id="row_win"><div class="lb">和张</div><div class="tiles" id="m_win"></div></div>
    <!-- ★ v2.9.54：这里原本还有一行「花牌」，与上方选项区第 4 行重复，
         用户 m08607「删除 和牌下面一行的花牌，因为上面已经选择，
         不需要重复显示」—— 已删除。
         取消已选花牌的方式：再点上方那张小图（toggleFlower）。 -->
    <div class="tip" id="hint"></div>
  </div>

  <!-- ⑤ 听牌候选 -->
  <div class="card" id="c_wait" style="display:none">
    <h2>听牌候选（点一下设为和张）</h2>
    <div class="waits" id="waits"></div>
  </div>

  <!-- ⑥ 算番结果 -->
  <div class="card" id="c_res">
    <h2>算番结果 <span id="pat" class="tip"></span></h2>
    <div class="tot" id="tot">—</div>
    <div class="tip" id="msg"></div>
    <div class="tags" id="fans"></div>
    <!-- ★ v2.9.39：落选番种（本来成立、被「不计」覆盖），有才显示 -->
    <div class="tip" id="explain" style="display:none;margin-top:8px;color:#8a8a8a"></div>
    <!-- ★ v2.9.39：一键复制算番结果（只复制文字，方便贴群里） -->
    <div class="row hide-all" style="margin-top:8px">
      <button id="btn_copy" onclick="copyResult()" style="display:none">📋 复制结果</button>
    </div>
    <div class="tip hide-all" style="margin-top:6px">
      手机：点牌加一张；<b>点错了不用「重置」</b>，「已选牌」里那一块都能点掉 ——
      点<b>立牌</b>一张减一张、点<b>副露</b>一张撤销那一组（吃/碰/杠）、点<b>和张</b>取消和张、
      点<b>花牌</b>行取消那张（牌上的圆点只是张数，点它不再减牌；
      颜色区分类别：<b style="color:#e74c3c">立牌</b> / <b style="color:#8e44ad">暗杠</b> /
      <b style="color:#e67e22">明杠</b> / <b style="color:#2f7ff0">碰</b> /
      <b style="color:#27ae60">吃</b> / <b style="color:#b7950b">胡牌</b>）。
      立牌满 13 张（有副露时 13 − 3×副露数）会自动列出听牌；点牌池里的牌或候选牌即可出结果。
    </div>
  </div>
</main>
<footer>
  <!-- ★ v2.9.41：顶栏隐藏后，「布局 / 按键 / 连接状态」搬到这里，入口不能丢 -->
  <span id="fbar_sel"></span>
  <span class="livetot" id="livetot"></span>
  <button id="jump_pool" onclick="gotoBlock('c_pool')">↑ 牌池</button>
  <button id="jump_res" onclick="gotoBlock('c_res')">↓ 结果</button>
  <!-- ★ v2.9.7：「布局 / 按键」已搬到**顶部蓝条**（标题左右居中那一带），底栏不再放 -->
  <!-- ★ v2.9.4：设置按钮 —— 读番开关与语音包都收进这个弹窗里 -->
  <button id="btn_set" onclick="showSet()" title="设置：读番 / 语音">设置</button>
  <!-- ★ v2.9.6：统计按钮（在「设置」右边）—— 查看所有用户的算番统计 -->
  <button id="btn_stats" onclick="showStats()" title="查看所有人的算番统计">统计</button>
  <!-- ★ v2.9.48：全屏按钮 —— 先全屏再收底栏，屏幕就全给牌池和结果了 -->
  <button id="btn_full" onclick="toggleFull()" title="全屏（再点一次退出）">⛶</button>
  <!-- ★ v2.9.42：底栏可收起（横屏想多留点地方时用），收起后右下角有把手点回来 -->
  <button id="fbar_hide" onclick="hideFbar()" title="收起底栏（点右下角的小箭头可以再展开）">🔻</button>
</footer>

<!-- ★ v2.9.42：底栏收起后的「点回来」把手 —— 必须一直可见，否则弹层里的布局/按键下拉就再也拿不回来了 -->
<button id="fbar_show" onclick="showFbar()" title="显示底栏" style="display:none">🔺</button>

<!-- ★ v2.9.4：页面「设置」弹窗（读番开关 + 语音包）—— 原来这两个在模式行里，太占地方 -->
<div class="dlg" id="setdlg" onclick="if(event.target===this)hideSet()"><div class="box">
  <h3 style="margin:0 0 8px">设置</h3>
  <div class="row">
    <div class="lb">读番</div>
    <button id="btn_speak" onclick="toggleSpeak()"
            title="读出总番：合计 N 番（音频在电脑端《数字》目录，手机也会出声）">🔊 读番</button>
    <span class="tip">开启后每算出一手牌就念一次</span>
  </div>
  <!-- ★ v2.9.12：昵称（这台设备在统计里叫什么）——真正的「设备名称」浏览器不给，
       只能让用户自己填；填了统计表里一眼就能认出是谁 -->
  <div class="row">
    <div class="lb">昵称</div>
    <input id="nickinput" type="text" maxlength="24" placeholder="比如：老张的红米"
           style="flex:1;min-width:0" onchange="onNickChange(this.value)"
           onkeydown="if(event.key==='Enter')this.blur()">
    <button onclick="onNickChange(el('nickinput').value)">保存</button>
  </div>
  <div class="row"><div class="lb"></div>
    <span id="nickhint" class="tip"></span>
  </div>
  <!-- ★ v2.9.29：统计列 / 明细列由**电脑端统一管理**，本机勾不动、改了也不算数，
       所以这两块只读勾选区整块撤掉 —— 手机上设置弹窗短一大截 -->
  <div class="tip">
    「读番」＝把「合计 N 番」念出来（音频在电脑端《数字》目录里，手机自己出声）。<br>
    「语音」「气口」＝<b>由电脑端统一设置</b>（设置 → 通用 → 读番语音包 / 字间气口），
    这台设备不用设、也设不了；改一次所有手机、平板下次读番都跟着变。<br>
    「昵称」＝这台设备在统计里叫什么（只认人用，随便填；重名会自动加 #2）。<br>
    「统计列」「明细列」＝<b>由电脑端统一设置</b>（这里不再列出来，也没必要列）。<br>
    想增减列 / 调整顺序，请去电脑端「设置 → 统计列」勾选 —— 改完<b>所有手机、平板下次打开（刷新）都跟着变</b>。<br>
    <span style="opacity:.8">注：「系统 / 浏览器 / 设备型号」是从浏览器自报的 UA 里读的 ——
    安卓 16+ 与鸿蒙的型号浏览器不再提供，所以「设备型号」可能显示「-」，属正常。</span>
  </div>
  <div class="btns" style="margin-top:10px">
    <button class="on" onclick="hideSet()">关闭</button>
  </div>
</div></div>

<div class="dlg" id="dlg"><div class="box">
  <h3 style="margin:0 0 8px">需要访问口令</h3>
  <p class="tip" id="dlgmsg">请输入电脑端「设置 → Web 版 → 地址与用法」里显示的口令。</p>
  <input id="tkin" placeholder="口令" autocomplete="one-time-code">
  <div class="btns" style="margin-top:10px">
    <button class="on" onclick="saveToken()">确定</button>
    <button onclick="hideDlg()">取消</button>
  </div>
</div></div>

<!-- ★ v2.9.6：统计弹窗（查看全部人的算番统计，按天聚合）
     ★ v2.9.11：拆成「统计 / 明细」两个分页标签 —— 原来表格 + 明细挤在一屏，太乱 -->
<div class="dlg statsdlg" id="statsdlg" onclick="if(event.target===this)hideStats()"><div class="box">
  <h3 style="margin:0 0 8px">算番统计</h3>
  <div class="tabs">
    <button id="stab_stat" class="on" onclick="showStatTab('stat')">统计</button>
    <button id="stab_detail" onclick="showStatTab('detail')">明细</button>
  </div>

  <!-- ---- 分页 1：统计表（按人聚合） -->
  <div class="tabpane show" id="spane_stat">
    <div class="row">
      <div class="lb">日期</div>
      <select id="statday" onchange="loadStats()"></select>
      <button onclick="loadStats()">刷新</button>
    </div>
    <div class="sum" id="statsum"></div>
    <div style="overflow:auto">
      <!-- ★ v2.9.7：表头由 JS 按「设置」里勾选的列动态生成（不在 HTML 里写死） -->
      <table id="stattab"><thead><tr id="stathead"></tr></thead>
        <tbody id="statbody"></tbody></table>
    </div>
    <div class="tip">IP+UUID 为主、IP+UA 兜底；按天统计，毫秒级时间戳；桌面端本地算番也计入。<br>
      ★ 点表格里<b>任意一行</b>切到「明细」页看这个人的<b>逐手记录</b>（每一手的时间/番数/番种）。</div>
  </div>

  <!-- ---- 分页 2：逐手明细（点统计表某一行后自动切过来） -->
  <div class="tabpane" id="spane_detail">
    <!-- ★ v2.9.9：逐手牌明细；★ v2.9.11 挪进单独一页 -->
    <div id="statdetail"><div class="tip">在「统计」页点一个人的那一行，这里就显示他的逐手明细。</div></div>
  </div>

  <div class="btns" style="margin-top:10px"><button class="on" onclick="hideStats()">关闭</button></div>
</div></div>

<script>
const POOL=[["T1","T2","T3","T4","T5","T6","T7","T8","T9"],
            ["B1","B2","B3","B4","B5","B6","B7","B8","B9"],
            ["W1","W2","W3","W4","W5","W6","W7","W8","W9"],
            ["F1","F2","F3","F4","J1","J2","J3"]];
/* ★ 花牌不在牌池里：与桌面版一致，放在**选项区第 4 行**（点一下选/再点取消） */
const FLOWER=["S1","S2","S3","S4","P1","P2","P3","P4"];
const MODES=[["stand","立牌"],["chi","吃"],["peng","碰"],["minggang","明杠"],["angang","暗杠"]];
/* ★ v2.9.18：牌池彩色角标的颜色/顺序/文案 —— 与桌面版**同一份定义**
   （mahjong_core.BADGE_ORDER / BADGE_COLORS / BADGE_TEXTS / BADGE_DARK_TEXT），
   服务端渲染页面时注入。改颜色只改 mahjong_core.py，两端一起变，不要在这里写死。 */
const BADGE_ORDER=__BADGE_ORDER__;
const BADGE_COLORS=__BADGE_COLORS__;
/* ★ v2.9.54：花牌角标的 8 种颜色 —— 同样与桌面版共用
   mahjong_core.FLOWER_BADGE_COLORS / FLOWER_BADGE_TEXT，不要在这里写死。 */
const FLOWER_BADGE_COLORS=__FLOWER_BADGE_COLORS__;
const FLOWER_BADGE_TEXT=__FLOWER_BADGE_TEXT__;
const BADGE_TEXTS=__BADGE_TEXTS__;
const BADGE_DARK_TEXT=__BADGE_DARK_TEXT__;
const ROUNDS=["东","南","西","北"];
const NAMES={};["B","T","W"].forEach(s=>{for(let i=1;i<=9;i++)NAMES[s+i]=(i)+(s=="B"?"筒":s=="T"?"索":"万")});
["东","南","西","北"].forEach((n,i)=>NAMES["F"+(i+1)]=n);
["中","发","白"].forEach((n,i)=>NAMES["J"+(i+1)]=n);
["春","夏","秋","冬"].forEach((n,i)=>NAMES["S"+(i+1)]=n);
["梅","兰","竹","菊"].forEach((n,i)=>NAMES["P"+(i+1)]=n);
const SPECIAL_PREFIX={"stand":"","chi":"吃","peng":"碰","minggang":"明杠","angang":"暗杠"};

let S={melds:[],concealed:{},win:null,flowers:[],mode:"stand",pending:[],
       layout:"fixed",     /* ★ v2.7.0：fixed=经典（默认，与老版本一样）/ auto=自适应 */
       opts:{tsumo:false,last_tile:false,special_a:false,special_b:false,round:"东",seat:"东"}};
let TOKEN="";
let BUSY=false;

/* ---------- 工具 ---------- */
function q(u){return u+(TOKEN?("?"+(u.includes("?")?"&":"")+"token="+encodeURIComponent(TOKEN)):"");}
async function api(path,body){
  const h={"Content-Type":"application/json"};
  if(TOKEN)h["X-Api-Token"]=TOKEN;
  if(MY_UUID)h["X-Client-UUID"]=MY_UUID;   /* ★ v2.9.6：客户端唯一标识，服务端据此区分用户 */
  const r=await fetch(path,{method:body?"POST":"GET",headers:h,
                            body:body?JSON.stringify(body):undefined});
  if(r.status===401){showDlg();throw new Error("需要访问口令");}
  const j=await r.json();
  if(j.ok===false)throw new Error(j.error||"接口错误");
  return j;
}
function el(id){return document.getElementById(id);}
/* ---------- 布局（★ v2.7.0 起是 CSS 变量；★ v2.8.4 起＝**精确 px 档位**，28~80 每 2px） ----------
   用户要求（v2.8.4）：「布局：38px（默认），其他只写多少px；从 38px 起每减 2px 一档到 28px，
   每加 2px 一档到 80px」⇒ **28 / 30 / … / 80 共 27 档**，默认 38px。
   档位数字＝**牌池一张牌有多宽**（CSS 的 `--tw`）；其余 11 个尺寸变量按 38px 时的原值
   **等比缩放**（牌间距、已选牌行、花牌、候选牌一起缩），所以整块版面比例不变。
   ★ 「38px（默认）」这一档＝**清掉内联变量、回落 CSS 原值** ⇒ 与升级前逐个像素一致。
   ★ 尺寸不再跟屏幕走（原来「自适应」那档按屏幕算）—— 手机觉得大的话直接选小几档即可；
     牌池仍是 flex-wrap，放不下会自动换行，不会溢出。
   选择记在 localStorage（mj_layout4，存**档位下标**），刷新/切页都保留 */
const LAYOUT_PX_MIN=28, LAYOUT_PX_STEP=2, LAYOUT_PX_MAX=80, LAYOUT_PX_DEFAULT=38;
const LAYOUT_LEVELS=(()=>{const a=[];for(let p=LAYOUT_PX_MIN;p<=LAYOUT_PX_MAX;p+=LAYOUT_PX_STEP){a.push(p);}return a;})();
const LAYOUT_DEFAULT=(LAYOUT_PX_DEFAULT-LAYOUT_PX_MIN)/LAYOUT_PX_STEP;   /* 38px 落在下标 5 */
const LAYOUT_KEY="mj_layout4";   /* ★ v2.8.4 再换键名：档位表从「7 个名字档」变成「27 个 px 档」，
                                    下标含义完全不同（老键 mj_layout3 的 2＝经典，这里 2＝32px），不再读 */
/* 38px 这一档在 CSS 里的原值（其余档＝按 W/38 等比缩放）—— 改 CSS 的这组默认值要同步改这里 */
const LAYOUT_BASE={"--tw":38,"--th":52,"--pw":34,"--ph":46,"--gw":4,"--pgap":3,
                   "--fw":34,"--fh":46,"--fwi":28,"--fhi":38,"--ww":28,"--wh":38};
const LAYOUT_VARS=Object.keys(LAYOUT_BASE);
const LAYOUT_TIP="布局：一张牌多宽（px）。默认 38px；往小每 2px 一档到 28px，"
  +"往大每 2px 一档到 80px，共 "+LAYOUT_LEVELS.length+" 档。只改牌的大小，不影响算番。";
const BTN_TIP="按键大小：字号 px。默认 15px；往小每 2px 到 11px、往大每 2px 到 23px。"
  +"模式行 / 重置 / 两个下拉框 / 选项 / 风圈风位 / 底部按钮一起变。";
let LAYOUT_IDX=LAYOUT_DEFAULT;
function loadLayout(){
  try{const v=parseInt(localStorage.getItem(LAYOUT_KEY),10);
      if(v>=0&&v<LAYOUT_LEVELS.length)return v;}catch(e){}
  return LAYOUT_DEFAULT;
}
function layoutPx(){return LAYOUT_LEVELS[LAYOUT_IDX];}
function layoutLabel(p,i){return (i===LAYOUT_DEFAULT)?(p+"px（默认）"):(p+"px");}
function fillLayoutOptions(){
  const s=el("lysel");
  if(!s)return;
  if(s.options.length!==LAYOUT_LEVELS.length){
    s.innerHTML=LAYOUT_LEVELS.map((_,i)=>'<option value="'+i+'"></option>').join("");
  }
  LAYOUT_LEVELS.forEach((p,i)=>{         /* 只改文字，不重建（重建会把当前选中/展开的列表打断） */
    s.options[i].value=String(i);
    s.options[i].textContent=layoutLabel(p,i);   /* ★ 用户要求：只有默认档写「（默认）」，其余只写 px */
  });
  s.value=String(LAYOUT_IDX);
  s.title=LAYOUT_TIP;
}
function setLayout(idx,remember){
  LAYOUT_IDX=Math.max(0,Math.min(LAYOUT_LEVELS.length-1,idx|0));
  S.layout=layoutPx();                   /* 只作状态记录/调试用 */
  autoSize();
  fillLayoutOptions();
  syncBlockCols();                     /* ★ v2.9.53 牌尺寸变了，四块门槛跟着变 */
  if(remember!==false){try{localStorage.setItem(LAYOUT_KEY,String(LAYOUT_IDX));}catch(e){}}
}
/* ---------- 按键尺寸（★ v2.7.6 多档；★ v2.7.7 默认＝最小档；★ v2.8.2 补两个更小的档；
                 ★ v2.8.3 按钮 → 下拉框，选项里直接写清多少 px） ----------
   用户要求：默认＝现在的大小，再往大 4 档、往小 2 档（v2.8.2），一级级调看哪级顺手。
   只改 3 个 CSS 变量（--btn-fs / --btn-pad-y / --btn-pad-x）——
   模式行（立牌/吃/碰/明杠/暗杠）、重置、布局与按键两个下拉框、选项勾选、风圈/风位、
   底部 ↑↓、弹窗按钮 一次全跟着变。
   ★ 默认档（下标 BTN_DEFAULT）＝**清掉内联变量、回落 CSS 默认值** ⇒ 与升级前逐像素一致 */
const BTN_KEY="mj_btnsize3";   /* ★ v2.8.2 换键名：档位表变了（默认档由下标 0 变 2），
                                  老键 mj_btnsize2 存的下标含义已不同，不再读 */
const BTN_LEVELS=[
  {name:"极小",fs:11,py:3, px:5},    /* ★ v2.8.2：比「最小」小两档 */
  {name:"更小",fs:13,py:5, px:8},
  {name:"最小",fs:15,py:7, px:11},   /* ★ 默认档＝与升级前一模一样，别改这行（下标＝BTN_DEFAULT） */
  {name:"大",  fs:17,py:9, px:14},
  {name:"更大",fs:19,py:11,px:17},
  {name:"很大",fs:21,py:13,px:20},
  {name:"最大",fs:23,py:15,px:23},
];
const BTN_DEFAULT=2;                   /* ★ v2.8.2：默认仍是「最小」（＝升级前的大小），下标由 0 变 2 */
let BTN_IDX=BTN_DEFAULT;
function loadBtnSize(){
  try{const v=parseInt(localStorage.getItem(BTN_KEY),10);
      if(v>=0&&v<BTN_LEVELS.length)return v;}catch(e){}
  return BTN_DEFAULT;
}
/* ★ v2.8.3：下拉框各档的 px ＝字号（与 CSS 变量同一口径，所以「按键：15px」就是实际字号） */
function fillBtnOptions(){
  const s=el("szsel");
  if(!s)return;
  if(s.options.length!==BTN_LEVELS.length){
    s.innerHTML=BTN_LEVELS.map((_,i)=>'<option value="'+i+'"></option>').join("");
  }
  BTN_LEVELS.forEach((L,i)=>{
    s.options[i].value=String(i);
    s.options[i].textContent=(i===BTN_DEFAULT)?(L.fs+"px（默认）"):(L.fs+"px");  /* 同布局：只默认档写「（默认）」 */
  });
  s.value=String(BTN_IDX);
  s.title=BTN_TIP;
}
function applyBtnSize(idx,remember){
  BTN_IDX=Math.max(0,Math.min(BTN_LEVELS.length-1,idx|0));
  const L=BTN_LEVELS[BTN_IDX];
  const root=document.documentElement;
  if(BTN_IDX===BTN_DEFAULT){           /* 默认档：清内联值 → CSS 默认（老样子） */
    ["--btn-fs","--btn-pad-y","--btn-pad-x"].forEach(k=>root.style.removeProperty(k));
  }else{
    root.style.setProperty("--btn-fs",L.fs+"px");
    root.style.setProperty("--btn-pad-y",L.py+"px");
    root.style.setProperty("--btn-pad-x",L.px+"px");
  }
  fillBtnOptions();
  syncBlockCols();                     /* ★ v2.9.53 按钮字号/内边距变了，四块门槛跟着变 */
  if(remember!==false){try{localStorage.setItem(BTN_KEY,String(BTN_IDX));}catch(e){}}
}
/* ★ v2.8.4：尺寸＝**直接按档位 px 等比缩放**（不再看屏幕）——
   默认 38px 那一档清掉内联变量、回落 CSS 原值 ⇒ 与升级前逐像素一致；
   其余档按 W/38 缩放全部 12 个变量（`--tw` 缩完正好＝W，所以下拉框里写的 px 就是牌的实际宽度）。 */
function autoSize(){
  const root=document.documentElement;
  const W=layoutPx();
  if(W===LAYOUT_PX_DEFAULT){             /* 默认档：回到 CSS 原值（老样子，一个像素都不差） */
    LAYOUT_VARS.forEach(k=>root.style.removeProperty(k));
    return;
  }
  const f=W/LAYOUT_PX_DEFAULT;           /* 等比缩放；--tw 缩完＝round(38*f)＝＝W */
  LAYOUT_VARS.forEach(k=>root.style.setProperty(k,Math.max(1,Math.round(LAYOUT_BASE[k]*f))+"px"));
}
let asTimer=null;
function autoSizeLater(){clearTimeout(asTimer);asTimer=setTimeout(()=>{
  autoSize();updateJumpBtns();},120);}   /* 尺寸是固定 px，不再随屏幕变；resize 只需重算跳转按钮 */
window.addEventListener("resize",autoSizeLater);
window.addEventListener("orientationchange",autoSizeLater);
/* ★ v2.7.9：底部两个「跳转」按钮——滚到牌池 / 结果**区块**并闪一下边框。
   原来是无反馈的 scrollTo 顶/底：页面本来就在顶部/底部、或内容不足一屏时，
   点了自然「没反应」（那是正常的）—— 现在改成滚到区块 + 高亮，且没得滚时置灰 */
function gotoBlock(id){
  const box=el(id);
  if(!box)return;
  const hd=document.querySelector("header");
  const off=(hd?hd.offsetHeight:0)+6;          /* 躲开固定顶栏 */
  const top=box.getBoundingClientRect().top+(window.pageYOffset||0)-off;
  window.scrollTo({top:Math.max(0,top),behavior:"smooth"});
  box.classList.remove("flash");
  void box.offsetWidth;                        /* 强制重排，让动画能重播 */
  box.classList.add("flash");
  setTimeout(()=>box.classList.remove("flash"),1300);
}
function updateJumpBtns(){
  const can=document.documentElement.scrollHeight>window.innerHeight+8;
  const bp=el("jump_pool"),br=el("jump_res");
  if(bp){bp.disabled=!can;bp.title=can?"滚到「牌选择区」":"页面内容不足一屏，无需滚动";}
  if(br){br.disabled=!can;br.title=can?"滚到「算番结果」":"页面内容不足一屏，无需滚动";}
}
/* ★ v2.5.0：图片地址也用 q() 带上口令 —— 这样即使「Web 客户端」被设成要口令，
   用 http://ip:端口/?token=xxx 打开页面时牌面图照样能加载（不会一片碎图） */
function img(code){return '<img src="'+q("/tiles/"+code+".png")+'" alt="'+code+'" title="'+(NAMES[code]||"")+'">';}
/* 已选牌也可点：手机/平板没有右键，点一下就是减一张（桌面鼠标同样好用）。
   ★ v2.8.1：fn 指定点击时调用的函数（默认 minus；花牌行用 toggleFlower） */
function imgClk(code,fn){return '<img class="clk" onclick="'+(fn||"minus")+'(\''+code+'\')" src="'+
  q("/tiles/"+code+".png")+'" alt="'+code+'" title="点上一下可减一张">';}
function mkTiles(box,codes,emptyText,clickable,fn){
  /* ★ v2.9.57：emptyText 显式传空串时表示「空着就空着，一个字都不要」——
     不能被下面的 ||"（空）" 兜底成「（空）」。立牌行/和张行靠这条留白，
     再由 handSlots() 补空位虚线框（用户 m10320：「首先这些字可以删除了」）。 */
  if(!codes.length && emptyText === ""){ box.innerHTML = ""; return; }
  box.innerHTML = codes.length? codes.map(c=>clickable?imgClk(c,fn):img(c)).join("")
    : '<div class="empty">'+(emptyText||"（空）")+'</div>';
}
/* ★ v2.9.56：立牌区补「空位虚线框」—— 还差几张就补几个框，一眼看出牌够不够。
   用户 m09553：「立牌区增加小框框，更直观地知道牌的数量情况，这些小框框要根据
   屏幕宽度自动换行」。.tiles 本身是 flex-wrap:wrap，框天然会自动换行，
   所以这里只负责按 needConcealed() 算出缺几张、拼一串 .ph 出来。
   need<=0 或已经够张时返回空串，不影响原有渲染。 */
function handSlots(need){
  /* ★ S.concealed 是 {牌:张数} 的对象，不是数组 —— 不能直接取 .length，
     必须走 concealedList() 展开成张数才准（v2.9.56 首版错用 .length，
     对象没有 length 得 undefined，算出来是 NaN，空手牌时一个框都不出）。 */
  const have = concealedList().length;
  const gap = Math.max(0, (need|0) - have);
  if(!gap) return "";
  let out = "";
  for(let i=0;i<gap;i++) out += '<span class="ph"></span>';
  return out;
}
/* ★ 副露渲染（与桌面版一致，v2.7.1 修）：
   明杠 / 碰 / 吃 = 全部正面；**暗杠 = 面·背·背·面**（中间两张用 empty.png 牌背）；
   不同副露之间留一段间隔（桌面版用 GAP 哨兵，这里用 .meldgap）。
   ★ v2.8.1：每一张都能点（**含暗杠的牌背**）＝**撤销那一组吃/碰/杠** ——
   点错牌不用整手「重置」，点一下那一组就没了（与桌面版 v2.7.2 同口径）。 */
function meldHtml(){
  if(!S.melds.length)return "";   /* ★ v2.9.57：空着就空着，不再显示「（暂无吃碰杠）」 */
  return S.melds.map((m,i)=>{
    const t=(m.tiles||[]).slice();
    let codes=t;
    if(m.kind==="kong"&&m.concealed&&t.length>=4){
      codes=[t[0],"empty","empty",t[3]];          /* 面·背·背·面 */
    }
    const body=codes.map(c=>c==="empty"
      ? '<img class="clk" onclick="removeMeld('+i+')" src="'+q("/tiles/empty.png")+'" alt="暗杠" title="暗杠（点一下撤销这一组）">'
      : '<img class="clk" onclick="removeMeld('+i+')" src="'+q("/tiles/"+c+".png")+'" alt="'+c+'" title="点一下撤销这一组吃碰杠">'
    ).join("");
    return (i?'<span class="meldgap"></span>':'')+body;
  }).join("");
}
/* ★ v2.8.1：点副露里的任意一张＝撤销那一组（不必整手「重置」） */
function removeMeld(gi){
  const i=+gi;
  if(!(i>=0&&i<S.melds.length))return;
  S.melds.splice(i,1);
  S.win=null;                /* 副露变了，和张要重新指定（与桌面版一致） */
  render();
}

/* ---------- 请求体 ---------- */
function concealedList(){const a=[];for(const k in S.concealed)for(let i=0;i<S.concealed[k];i++)a.push(k);return a;}
function meldsBody(){
  return S.melds.map(m=>({kind:m.kind,tiles:m.tiles,concealed:!!m.concealed}));
}
function optsBody(){
  const o={round_wind:S.opts.round,seat_wind:S.opts.seat};
  o.tsumo=!!S.opts.tsumo;o.last_tile=!!S.opts.last_tile;
  const t=!!S.opts.tsumo;
  o.kong_bloom=!!(S.opts.special_a&&t); o.rob_kong=!!(S.opts.special_a&&!t);
  o.last_draw=!!(S.opts.special_b&&t);  o.last_discard=!!(S.opts.special_b&&!t);
  o.flowers=S.flowers.length;
  return o;
}
function totalTiles(){let n=concealedList().length;
  S.melds.forEach(m=>n+=3); if(S.win)n+=1; return n;}
function needConcealed(){return 13-3*S.melds.length;}

/* ---------- 交互 ---------- */
function tap(code){
  if(/^[SP]/.test(code)){toggleFlower(code);return;}   /* 花牌：点一下选/再点取消 */
  if(S.mode=="chi"){chiTap(code);return;}
  if(S.mode!="stand"){meldFromPool(code);return;}
  const used=countUsed(code);   /* ★ v2.9.30：必须含副露（吃逐张各 1、碰 3、杠 4），
                                   以前只算立牌和张 → 吃 123 万后还能再摸进 5 张 */
  if(used>=4){flash("这种牌最多 4 张");return;}
  if(S.win){                       /* 已有和张：再点一张 = 换和张（点同一张则取消） */
    S.win=(S.win===code)?null:code;render();return;
  }
  if(concealedList().length>=needConcealed()){S.win=code;render();return;}
  S.concealed[code]=(S.concealed[code]||0)+1;
  render();
}
function longTap(code){
  if(/^[SP]/.test(code)){toggleFlower(code);return;}
  if(S.mode=="chi"&&S.pending.length){S.pending.pop();render();return;}
  if(S.win===code){S.win=null;render();return;}
  if(S.mode=="stand"&&S.concealed[code]){
    S.concealed[code]--;if(!S.concealed[code])delete S.concealed[code];}
  render();
}
function meldFromPool(code){
  const kind=S.mode=="peng"?"pong":(S.mode=="stand"?"pong":"kong");
  const want=kind=="kong"?4:3;
  const isNumber=/^[BTW]/.test(code);
  if(kind=="pong"&&!isNumber&&false){}
  if(/^[SP]/.test(code)){flash("花牌请点花牌行选择");return;}
  const used=countUsed(code);
  if(used+want>4){flash("这种牌超过 4 张");return;}
  if(kind=="pong"){
    const t=[[code,code,code]];
    pushMeld(kind,t[0],false);
  }else{
    pushMeld("kong",[code,code,code,code],S.mode=="angang");
  }
}
function pushMeld(kind,tiles,concealed){
  if(S.melds.length>=4){flash("副露最多 4 组");return;}
  S.melds.push({kind,tiles,concealed});
  S.win=null;render();
}
function chiTap(code){
  if(!/^[BTW]/.test(code)){flash("吃只能吃数牌");return;}
  const tids=S.pending.concat([code]);
  S.pending=tids;
  if(S.pending.length==3){
    const nums=S.pending.map(c=>parseInt(c[1])).sort((a,b)=>a-b);
    const suit=S.pending[0][0];
    const sameSuit=S.pending.every(c=>c[0]===suit);
    if(sameSuit&&nums[0]+1===nums[1]&&nums[1]+1===nums[2]){
      /* ★ v2.9.30：吃也是实牌。以前这里完全不查 4 张上限，
         吃 123 万之后还能再杠 2 万 / 3 万，凑出 5 张。 */
      if(S.pending.some(c=>countUsed(c)+1>4)){
        flash("这种牌最多 4 张");S.pending=[];render();return;
      }
      pushMeld("chi",S.pending.slice(),false);S.pending=[];
    }else{flash("吃需要 3 张同花色相连的牌");S.pending=[];}
  }
  render();
}
function countUsed(code){
  let n=S.concealed[code]||0;
  S.melds.forEach(m=>m.tiles.forEach(t=>{if(t===code)n++;}));
  if(S.win===code)n++;
  return n;
}
function chooseWin(code){
  const n=countUsed(code);      /* ★ v2.9.30：同上，必须含副露 */
  if(n>=4&&S.win!==code){flash("这种牌最多 4 张");return;}
  S.win=(S.win===code)?null:code;render();
}
function resetAll(){/* ★ 全部重置（与桌面版一致） */
  stopSpeak();                     /* ★ v2.9.0：正在念的也停掉（「读番」开关本身不动） */
  S.melds=[];S.concealed={};S.win=null;S.pending=[];S.flowers=[];S.mode="stand";
  S.opts={tsumo:false,last_tile:false,special_a:false,special_b:false,
          round:"东",seat:"东"};
  /* ★ v2.9.39：清掉上一次结果，否则「复制结果」会把重置前的旧数据复制走 */
  lastResult=null;
  const cb0=el("btn_copy");if(cb0)cb0.style.display="none";
  const ex0=el("explain");if(ex0){ex0.style.display="none";ex0.innerHTML="";}
  render();
}
/* 减一张（★ 手机友好入口：「已选牌」的立牌 / 和张行里点一张；
   v2.8.0 起牌池上的圆点不再可点；v2.9.18 起按类别上色） */
function minus(code){
  if(S.mode=="chi"&&S.pending.length){S.pending.pop();render();return;}
  if(S.win===code){S.win=null;render();return;}
  if(S.concealed[code]){
    S.concealed[code]--;
    if(!S.concealed[code])delete S.concealed[code];
  }
  render();
}
function toggleFlower(code){
  const i=S.flowers.indexOf(code);
  if(i>=0)S.flowers.splice(i,1);else S.flowers.push(code);
  S.flowers=FLOWER.filter(c=>S.flowers.includes(c));   /* 固定顺序（春夏秋冬梅兰竹菊），与桌面版一致 */
  render();
}
function setMode(m){/* ★ v2.8.0：再点一次当前模式按钮＝取消该模式，回到「立牌」 */
  if(m!=="stand"&&S.mode===m)m="stand";
  S.mode=m;S.pending=[];render();}
function toggleOpt(k){S.opts[k]=!S.opts[k];
  if(k==="tsumo"){S.opts.special_a=false;S.opts.special_b=false;}
  render();}
function setWind(k,v){S.opts[k]=v;render();}
let flashTimer=null;
function flash(t){el("hint").textContent=t;clearTimeout(flashTimer);
  flashTimer=setTimeout(()=>{el("hint").textContent=baseHint();},2500);}
function baseHint(){return "立牌还差 "+Math.max(0,needConcealed()-concealedList().length)+
  " 张；已选 "+totalTiles()+" 张（副露 "+S.melds.length+" 组）";}

/* ---------- 渲染 ---------- */
function render(){
  setTimeout(updateJumpBtns,0);           /* ★ v2.7.9：内容长度变了→跳转按钮该亮/该灰 */
  el("m_melds").innerHTML=meldHtml();      /* ★ 副露：暗杠要显示为 面·背·背·面 */
  mkTiles(el("m_hand"),concealedList(),"",true);   /* 点一张 = 减一张；空态不再显示文字 */
  /* ★ v2.9.56：立牌区补空位虚线框（还差几张补几个，宽度不够自动换行） */
  el("m_hand").insertAdjacentHTML("beforeend",handSlots(needConcealed()));
  /* ★ v2.9.57：和张这一格也画成空位虚线框（不再显示「（未指定）」文字）——
     用户 m10320：「图3 的应该是 14 个，不是 13 个，还少一个，就是和牌那里少了一个」。
     立牌 13 格 + 和张 1 格 ＝ 14 格，才是完整的一手牌。 */
  if(S.win){ mkTiles(el("m_win"),[S.win],"",true); }
  else { el("m_win").innerHTML='<span class="ph"></span>'; }
  el("hint").textContent=baseHint();

  /* 模式 */
  el("modes").innerHTML=MODES.map(([k,t])=>
    '<button class="'+(S.mode===k?"on":"")+'" onclick="setMode(\''+k+'\')">'+t+'</button>').join("");
  /* 选项区第 1 行：复选框（☐/☑ 对应桌面版 QCheckBox，文案随「自摸」切换） */
  const t=!!S.opts.tsumo;
  el("opts").innerHTML=
    '<button class="'+(S.opts.tsumo?"on":"")+'" onclick="toggleOpt(\'tsumo\')">'+(S.opts.tsumo?"☑":"☐")+' 自摸</button>'+
    '<button class="'+(S.opts.last_tile?"on":"")+'" onclick="toggleOpt(\'last_tile\')">'+(S.opts.last_tile?"☑":"☐")+' 和绝张</button>'+
    '<button class="'+(S.opts.special_a?"on":"")+'" onclick="toggleOpt(\'special_a\')">'+(S.opts.special_a?"☑":"☐")+' '+(t?"杠上开花":"抢杠和")+'</button>'+
    '<button class="'+(S.opts.special_b?"on":"")+'" onclick="toggleOpt(\'special_b\')">'+(S.opts.special_b?"☑":"☐")+' '+(t?"妙手回春":"海底捞月")+'</button>';
  /* 选项区第 2 行：圈风；第 3 行：风位（●/○ 对应桌面版 QRadioButton） */
  el("rwind").innerHTML=ROUNDS.map(w=>'<button class="'+(S.opts.round===w?"on":"")+
    '" onclick="setWind(\'round\',\''+w+'\')">'+(S.opts.round===w?"●":"○")+' '+w+'风圈</button>').join("");
  el("swind").innerHTML=ROUNDS.map(w=>'<button class="'+(S.opts.seat===w?"on":"")+
    '" onclick="setWind(\'seat\',\''+w+'\')">'+(S.opts.seat===w?"●":"○")+' '+w+'风位</button>').join("");
  /* 牌池（只建一次，刷新只改状态：手机快速连点不会因为重建 DOM 丢点击） */
  updatePool();
  /* 选项区第 4 行：花牌（8 张小图，点一下选/取消，右侧显示张数） */
  updateFlowers();
  compute();
}
/* 花牌行：与桌面版一样，8 张小图 + 「N 张」；只建一次，刷新只改选中状态 */
let FLOWER_BUILT=false;
/* ★ v2.9.54：每张花牌自己一个颜色的角标，显示「已选张数」。
   花牌每张只能选一次，所以选中必然是 1；未选中时不渲染 .fb（与牌池
   「有才显示」同口径）。颜色取 FLOWER_BADGE_COLORS（源头在 mahjong_core）。 */
function flowerBadge(code,n){
  if(!n)return "";
  const bg=FLOWER_BADGE_COLORS[code]||"#666666";
  return '<span class="fb" style="background:'+bg+';color:'+FLOWER_BADGE_TEXT+'">'+n+'</span>';
}
function buildFlowers(){
  el("flowers").innerHTML=FLOWER.map(code=>
    '<div class="ftile" data-code="'+code+'">'+img(code)+flowerBadge(code,0)+'</div>').join("");
  document.querySelectorAll("#flowers .ftile").forEach(node=>{
    node.addEventListener("click",e=>{e.preventDefault();toggleFlower(node.dataset.code);});
  });
  FLOWER_BUILT=true;
}
function updateFlowers(){
  if(!FLOWER_BUILT){buildFlowers();return;}
  document.querySelectorAll("#flowers .ftile").forEach(node=>{
    const code=node.dataset.code, on=S.flowers.includes(code);
    node.classList.toggle("sel",on);
    /* 角标跟着选中状态同步：选中才有，数字固定 1 */
    const old=node.querySelector(".fb");
    if(!on){ if(old)old.remove(); }
    else if(!old){ node.insertAdjacentHTML("beforeend",flowerBadge(code,1)); }
  });
  el("fcount").textContent=S.flowers.length+" 张";
}
let POOL_BUILT=false;
function buildPool(){
  el("pool").innerHTML=POOL.map(row=>'<div class="line">'+row.map(code=>
    '<div class="tile" data-code="'+code+'">'+img(code)+
    '<div class="bds"></div></div>').join("")+'</div>').join("");
  bindPool();
  POOL_BUILT=true;
}
/* ★ v2.8.0：圆点不再绑定任何事件（只显示张数）——
   以前它是「−1」减牌按钮，红圈太像删除键、容易误触；现在点它＝点这张牌（加一张）。
   CSS 里 .bds / .bd 已设 pointer-events:none，事件自然落到 .tile 上。 */
/* ★ v2.9.18：一张牌可能同时属于多类（立牌/暗杠/明杠/碰/吃/胡牌），
   **每类一个圆点、各显示自己的张数**，不合并。计数口径与桌面版同源：真值来自
   mahjong_core.all_badges()，这里按同一规则在本地算一遍，点一下即时刷新不用等服务器。 */
function poolBadges(code){
  const m={};
  const add=(k,n)=>{ if(n>0) m[k]=(m[k]||0)+n; };
  add("stand", S.concealed[code]||0);
  if(S.mode=="chi") add("chi", S.pending.filter(c=>c===code).length);
  (S.melds||[]).forEach(md=>{
    const t=md.tiles||[];
    if(!t.length) return;
    if(md.kind=="kong"){ if(t[0]===code) add(md.concealed?"angang":"minggang", t.length); }
    else if(md.kind=="pong"){ if(t[0]===code) add("peng", t.length); }
    else if(md.kind=="chi"){ add("chi", t.filter(c=>c===code).length); }
  });
  if(S.win===code) add("win", 1);
  return m;
}
function badgeHtml(m){
  const kinds=BADGE_ORDER.filter(k=>(m[k]||0)>0);
  if(!kinds.length) return "";
  const size=kinds.length==1?20:(kinds.length==2?16:13);
  const font=size>=20?11:(size>=16?10:9);
  return kinds.map(k=>{
    const dark=(BADGE_DARK_TEXT||[]).indexOf(k)>=0;
    return '<span class="bd" data-kind="'+k+'" title="'+esc(BADGE_TEXTS[k]||k)+'"'
      +' style="width:'+size+'px;height:'+size+'px;line-height:'+size+'px;font-size:'+font+'px;'
      +'background:'+(BADGE_COLORS[k]||"#e74c3c")+';color:'+(dark?"#333":"#fff")+'">'
      +m[k]+'</span>';
  }).join("");
}
function updatePool(){
  if(!POOL_BUILT){buildPool();return;}
  document.querySelectorAll("#pool .tile").forEach(node=>{
    const code=node.dataset.code;
    const m=poolBadges(code);
    const any=Object.keys(m).length>0;
    node.classList.toggle("sel", any||S.pending.includes(code));
    const box=node.querySelector(".bds");
    if(box){
      const html=badgeHtml(m);
      if(box.getAttribute("data-sig")!==html){ box.innerHTML=html; box.setAttribute("data-sig",html); }
    }
  });
}
function bindPool(){
  document.querySelectorAll("#pool .tile").forEach(node=>{
    const code=node.dataset.code;
    let timer=null,long=false;
    const start=(e)=>{
      /* ★ v2.9.38：只认同左键。以前不判断按键，右键按下也会启动「长按减牌」计时器，
         松手时先被当成左键加了一张，紧接着 contextmenu 又减一张，一加一减正好抵消
         —— 表现就是「右键减牌没反应」。触摸事件传进来的是 event 但没有 button
         （undefined），所以这个判断不会误伤手机端。 */
      if(e&&typeof e.button==="number"&&e.button!==0)return;
      long=false;timer=setTimeout(()=>{long=true;longTap(code);},450);};
    const end=(e)=>{
      /* ★ v2.9.38：右键松手既不加牌，也不去清左键的长按计时器 */
      if(e&&typeof e.button==="number"&&e.button!==0)return;
      clearTimeout(timer);if(!long)tap(code);};
    node.addEventListener("mousedown",start);
    node.addEventListener("mouseup",end);
    node.addEventListener("mouseleave",()=>clearTimeout(timer));
    node.addEventListener("contextmenu",e=>{e.preventDefault();longTap(code);});
    node.addEventListener("touchstart",e=>{e.preventDefault();start();},{passive:false});
    node.addEventListener("touchend",e=>{e.preventDefault();end();},{passive:false});
  });
}

/* ---------- 算番 / 听牌 ----------
   ★ v2.9.64：BUSY 以前是「忙就 return」—— 用户在算番请求飞行中再点一张牌，
   状态（S.win / S.concealed）已经改了、render() 也画了，可 compute() 被直接
   丢掉，结果区停在旧值上不更新。用户只能"再点一次"才看到新番数，主观感受就是
   「点选牌有延迟」。现在改成：
     ① 忙时记一个「欠一次」标记（dirty），正在跑的那次跑完再补跑；
     ② 每次请求带自增序号 seq，只有最新一次的响应允许写 DOM —— 否则先发的
        慢响应会覆盖后发的快响应，出现「结果回到上一手」的错觉。
   实测每次点击的端到端延迟从 226~273ms（还要再点一次）降到一次到位。 */
let COMPUTE_SEQ=0, COMPUTE_DIRTY=false;
async function compute(){
  if(BUSY){COMPUTE_DIRTY=true;return;}        /* 忙：记下欠一次，跑完补 */
  BUSY=true;
  const mySeq=++COMPUTE_SEQ;
  try{
    const n=concealedList().length, need=needConcealed();
    const withWin=n+(S.win?1:0);
    if(withWin>=need+1){                /* 14-3m：算番（含「13 张 + 指定和张」） */
      el("c_wait").style.display="none";
      const hand=concealedList().slice();      /* ★ 接口要「含和张」的整手牌 */
      if(S.win)hand.push(S.win);
      /* ★ v2.9.12：顺带把昵称和（能问到的）设备型号报上去 */
      const body={melds:meldsBody(),concealed:hand,
                  win:S.win||null,options:optsBody(),uuid:MY_UUID,
                  nick:MY_NICK,model:MY_MODEL};
      const j=await api("/api/score",body);
      if(mySeq!==COMPUTE_SEQ)return;   /* ★ v2.9.64：已有更新的请求在路上，旧结果不许覆盖 */
      /* ★ v2.9.64：本次跑的过程中用户又点过（dirty）—— 这份结果是过期的，
         不写 DOM，交给 finally 里的补跑（会拿到最新状态）。避免先闪一次旧番数。 */
      if(COMPUTE_DIRTY)return;
      el("tot").textContent=j.total+" 番";
      el("tot").className="tot"+(j.reach_standard?"":" low");
      el("pat").textContent=j.pattern?("牌型："+j.pattern):"";
      el("msg").textContent=j.message||(j.reach_standard?"已达起和标准（8 分）":
                                         "番种合计 "+j.base+" 分，未达 8 分起和标准");
      el("fans").innerHTML=(j.fans||[]).map(f=>'<div class="tag"><b>'+f.value+
        '</b>'+f.name+'</div>').join("");
      /* ★ v2.9.39：把「本来成立但被不计」的番种也列出来（灰色小字），
         回答「为什么没算 X 番」；没有落选就整块隐藏 */
      const ex=el("explain");
      if(ex){
        const ds=j.dropped||[];
        if(ds.length){
          ex.style.display="";
          ex.innerHTML='<b>未计（被更高番种覆盖）</b>：'+ds.map(d=>
            esc(d.name)+d.value+'番<span class="by">（因'+esc(d.by)+'不计）</span>'
            ).join("　");
        }else{ex.style.display="none";ex.innerHTML="";}
      }
      /* ★ v2.9.0：记下总番；开着「读番」就念出来（合计 N 番） */
      currentTotal=j.total;
      /* ★ v2.9.39：留一份源数据给「复制结果」用，并让复制按钮出现 */
      lastResult=j;
      const cb=el("btn_copy");
      if(cb)cb.style.display="";
      if(SPEAK)speakTotal(j.total);
      /* ★ v2.9.6：本机实时累计（仅当天；同一手牌只计一次，避免选项切换刷数） */
      const hs=sigHand();
      if(hs!==lastHandSig){lastHandSig=hs;liveTotal+=j.total||0;liveCount++;updateLive();}
    }else if(n===need){                 /* 13-3m：列听牌候选 */
      el("c_wait").style.display="";
      try{
        const j=await api("/api/waits_all",{melds:meldsBody(),
          concealed:concealedList(),win:null,options:optsBody()});
        if(mySeq!==COMPUTE_SEQ)return;   /* ★ v2.9.64：同上，旧听牌结果不覆盖新结果 */
        if(COMPUTE_DIRTY)return;         /* 期间又点过，等补跑那次再画，免得闪旧候选 */
        drawWaits(j.waits||[]);
      }catch(e){el("waits").innerHTML='<div class="empty">听牌查询失败：'+e.message+'</div>';}
      el("tot").textContent="—";el("fans").innerHTML="";
      el("msg").textContent="已选满 13 张，点上面的候选或点一张牌作为和张即可出结果。";
      el("tot").className="tot";
      currentTotal=null;
    }else{
      el("c_wait").style.display="none";
      el("tot").textContent="—";el("tot").className="tot";
      el("pat").textContent="";el("fans").innerHTML="";
      el("msg").textContent="已选共 "+totalTiles()+" 张，再选 "+
        Math.max(0,(need+1)-totalTiles())+" 张即可算番。";
      currentTotal=null;
    }
  }catch(e){
    if(mySeq===COMPUTE_SEQ)el("msg").textContent="接口错误："+e.message;
  }finally{
    BUSY=false;
    /* ★ v2.9.64：跑完了发现期间又被点过（dirty），立刻补跑一次，
       不再让用户的点击白点。递归深度最多 1 层（补跑时 dirty 已被清掉）。 */
    if(COMPUTE_DIRTY){COMPUTE_DIRTY=false;compute();}
  }
}
function drawWaits(list){
  if(!list.length){el("waits").innerHTML='<div class="empty">（没有能和的牌）</div>';return;}
  el("waits").innerHTML=list.map(w=>{
    const low=w.reach_standard?"":" low";
    const on=S.win===w.tile?" on":"";
    return '<div class="wait'+on+'" onclick="chooseWin(\''+w.tile+'\')">'+img(w.tile)+
           '<span>'+NAMES[w.tile]+'</span><span class="'+low+'">'+w.total+'番</span></div>';
  }).join("");
}

/* ---------- 读番（★ v2.9.0）：把「合计 N 番」读出来 ----------
   点模式行的「🔊 读番」开/关；开着时每算出总番就念一遍。
   ★ v2.9.61：主路径是 `/voice.wav?total=N` —— 服务器按电脑端的语音包与气口
   **把整句拼成一整段 WAV** 发过来，一次播完。为什么不用逐段 mp3：
   浏览器「上一段 onended → 下一段出声」之间的间隔不可控，手机上听着就是一顿一顿，
   服务器设的气口也管不着。拼好的整句不受这些影响，各设备听感完全一致。
   回退路径（拿不到整句时）：/api/readout?total=N 给清单（中文读法 + 每段文件名），
   /audio/<文件名> 是音频本身 —— 所以**手机/平板自己出声**，电脑不用装任何东西、也不占电脑喇叭。
   ★ v2.9.61：《数字》下多套录音（`数字\晓辰\`、`数字\女声\`、`数字\鲸宝\`）
   与字间气口**都由电脑端统一设置**（设置 → 通用 → 读番语音包 / 字间气口），
   这台设备不设、也设不了；改一次所有设备下次读番都跟着变。
   别的程序（微信小程序 / 网页 / 自家软件）同样调这些接口即可，**不用复制音频文件**。 */
const SPEAK_KEY="mj_speak";
/* ★ v2.9.1：默认是否自动读番 —— 由**服务器端设置**（桌面端「设置 → 通用 → 默认开启自动读番」）
   渲染进来，默认 true。这样「无论用哪个端，都能自动读番」。 */
const SPEAK_DEFAULT=__SPEAK_DEFAULT__;
let SPEAK=SPEAK_DEFAULT, speakQueue=[], speakAudio=null, currentTotal=null;
/* ★ v2.9.39：一键复制 —— 把最近一次算番结果存成纯文本。
   为什么不现从 DOM 抓：DOM 里番种是按「值+名字」两段拼的，抓回来顺序容易乱；
   直接留一份源数据更稳，也顺便能带上「因 X 不计」的解释。 */
let lastResult=null;
function resultText(){
  if(!lastResult)return "";
  const r=lastResult, parts=[];
  parts.push("合计 "+r.total+" 番"+(r.reach_standard?"":"（未达 8 分起和）"));
  if(r.pattern)parts.push("牌型："+r.pattern);
  if((r.fans||[]).length)
    parts.push("番种："+r.fans.map(f=>f.name+" "+f.value+"番").join("、"));
  if((r.dropped||[]).length)
    parts.push("未计："+r.dropped.map(d=>d.name+" "+d.value+"番（因"+d.by+"不计）").join("、"));
  return parts.join("\\n");
}
function copyToast(msg){
  /* 页面上没有全局 toast，就直接改按钮文字，2 秒后还原 —— 最省事也最不容易出错 */
  const b=el("btn_copy");
  if(!b)return;
  if(!b.dataset.orig)b.dataset.orig=b.textContent;
  b.textContent=msg;
  clearTimeout(b._t);
  b._t=setTimeout(()=>{b.textContent=b.dataset.orig;},2000);
}
function copyResult(){
  const t=resultText();
  if(!t){copyToast("还没有结果可复制");return;}
  const done=()=>copyToast("✓ 已复制，可直接粘贴");
  const fail=()=>copyToast("复制失败，请手动选择");
  /* navigator.clipboard 只在 https 或 localhost 下可用；
     局域网用 http 打开（手机连电脑 IP）时它是 undefined，所以必须留 execCommand 兜底。 */
  if(navigator.clipboard&&navigator.clipboard.writeText){
    navigator.clipboard.writeText(t).then(done).catch(()=>legacyCopy(t)?done():fail());
  }else{legacyCopy(t)?done():fail();}
}
function legacyCopy(t){
  try{
    const ta=document.createElement("textarea");
    ta.value=t;
    ta.style.position="fixed";ta.style.top="-1000px";ta.style.opacity="0";
    document.body.appendChild(ta);
    ta.focus();ta.select();
    const ok=document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  }catch(e){return false;}
}
function loadSpeak(){
  /* 这个浏览器自己选过（点过「🔊 读番」）就听本机的；没选过才用服务器给的默认值 */
  try{const v=localStorage.getItem(SPEAK_KEY);
      SPEAK=(v===null||v===undefined)?SPEAK_DEFAULT:(v==="1");}
  catch(e){SPEAK=SPEAK_DEFAULT;}
}
function markSpeak(){
  const b=el("btn_speak");
  if(b)b.className=SPEAK?"on":"";
  /* ★ v2.9.4：读番开关收进「设置」了，就在设置按钮上留个提示，免得不知道现在开着没 */
  const s=el("btn_set");
  if(s)s.title="设置：读番"+((SPEAK?"开启":"关闭"))+" / 语音包";
}
function toggleSpeak(){
  SPEAK=!SPEAK;
  try{localStorage.setItem(SPEAK_KEY,SPEAK?"1":"0");}catch(e){}
  markSpeak();
  if(SPEAK)speakTotal(currentTotal!==null?currentTotal:0); /* 点开就先念一次（顺便解锁自动播放） */
  else stopSpeak();
}
function stopSpeak(){
  speakQueue=[];
  if(speakAudio){try{speakAudio.pause();}catch(e){} speakAudio=null;}
}
function playClips(urls){
  speakQueue=urls.slice();
  const next=()=>{
    if(!speakQueue.length){speakAudio=null;return;}
    const a=new Audio(q(speakQueue.shift()));      /* q() 带上口令（设了口令时） */
    speakAudio=a;
    a.onended=next; a.onerror=next;
    a.play().catch(()=>{speakAudio=null;});         /* 浏览器不让自动播就安静放弃 */
  };
  next();
}
async function speakTotal(n){
  if(n===null||n===undefined||n==="")return;
  /* ★ v2.9.61：语音包与气口**全由服务器端决定**，本机不选、也不记住。
     先请服务器把整句拼成一整段 WAV 一次播完 —— 这样做有两个好处：
       ① 字与字的气口是服务器拼出来的，各设备听到的完全一致；
       ② 只有一段音频，不会出现「上一段 onended 到下一段出声」之间的抖动
          （浏览器那段时间不可控，逐段播时手机上听着就是一顿一顿）。
     服务器拼不出来（没 ffmpeg / 缓存没预热好）才回退逐段播 mp3。 */
  try{
    const one="/voice.wav?total="+encodeURIComponent(n);
    if(await probeAudio(one)){ playOne(one); return; }
  }catch(e){}
  try{
    const j=await api("/api/readout?total="+encodeURIComponent(n));
    const urls=(j.clips||[]).map(c=>c.url).filter(u=>u);
    if(urls.length)playClips(urls);
  }catch(e){/* 读番失败不影响算番 */}
}
/* 探一下这个地址能不能出声（HEAD 不一定被支持，所以直接建 Audio 试 load） */
function probeAudio(url){
  return new Promise(res=>{
    let a;
    try{a=new Audio();}catch(e){return res(false);}
    const done=(ok)=>{try{a.src="";}catch(e){} res(ok);};
    const t=setTimeout(()=>done(false),2500);
    a.oncanplaythrough=()=>{clearTimeout(t);done(true);};
    a.onerror=()=>{clearTimeout(t);done(false);};
    try{a.src=q(url);a.load();}catch(e){clearTimeout(t);done(false);}
  });
}
function playOne(url){
  stopSpeak();
  try{
    const a=new Audio(q(url));
    speakAudio=a;
    a.onended=()=>{speakAudio=null;};
    a.onerror=()=>{speakAudio=null;};
    a.play().catch(()=>{speakAudio=null;});
  }catch(e){}
}

/* ---------- 设置弹窗（★ v2.9.4：读番开关 + 语音包；点底栏「设置」打开） ---------- */
function showSet(){el("setdlg").classList.add("show");}
function hideSet(){el("setdlg").classList.remove("show");}

/* ---------- 口令 ---------- */
function showDlg(){el("dlg").classList.add("show");}
function hideDlg(){el("dlg").classList.remove("show");}
function setToken(){el("tkin").value=TOKEN;showDlg();}
function saveToken(){TOKEN=el("tkin").value.trim();try{localStorage.setItem("mj_token",TOKEN);}catch(e){}
  hideDlg();render();}
function loadToken(){
  const m=location.search.match(/[?&]token=([^&]+)/);
  if(m){TOKEN=decodeURIComponent(m[1]);try{localStorage.setItem("mj_token",TOKEN);}catch(e){}}
  else{try{TOKEN=localStorage.getItem("mj_token")||"";}catch(e){TOKEN="";}}
}

/* ---------- 统计（★ v2.9.6）：客户端唯一标识 + 本机实时累计 + 查看全部人 ---------- */
const UUID_KEY="mj_uuid";
let MY_UUID="";
let liveTotal=0, liveCount=0, lastHandSig="";

/* ---------- ★ v2.9.12：昵称（自己填的设备名）+ 设备型号（能问到就上报） ----------
   浏览器**不提供**设备名称，只能让用户自己填；型号则试试 UA-CH 的
   getHighEntropyValues(['model'])（只有 Chromium + HTTPS 才给，局域网明文多半失败，
   失败了就是空串，服务端退回 UA 解析，不影响别的）。 */
const NICK_KEY="mj_nick", MODEL_KEY="mj_model";
let MY_NICK="", MY_MODEL="";
function loadNick(){
  try{MY_NICK=localStorage.getItem(NICK_KEY)||"";}catch(e){MY_NICK="";}
  const i=el("nickinput"); if(i)i.value=MY_NICK;
}
function nickHint(t){const h=el("nickhint"); if(h)h.textContent=t||"";}
function onNickChange(v){
  const raw=String(v||"").trim().slice(0,24);
  const i=el("nickinput"); if(i)i.value=raw;
  nickHint("保存中…");
  api("/api/set_nick",{uuid:MY_UUID,nick:raw}).then(function(j){
    if(!j||!j.ok){nickHint("保存失败："+((j&&j.error)||"未知错误"));return;}
    MY_NICK=j.nick||raw;
    try{localStorage.setItem(NICK_KEY,MY_NICK);}catch(e){}
    const i2=el("nickinput"); if(i2)i2.value=MY_NICK;
    /* 服务端可能因为重名给加了 #2 —— 必须如实告诉用户，否则他不知道自己显示成啥 */
    if(!MY_NICK)nickHint("昵称已清空");
    else if(MY_NICK===raw)nickHint("已保存：统计里会显示「"+MY_NICK+"」");
    else nickHint("同名已存在，你被记为「"+MY_NICK+"」");
    if(el("statsdlg")&&el("statsdlg").classList.contains("show"))loadStats();
  }).catch(function(e){nickHint("保存失败："+e);});
}
function probeModel(){
  try{MY_MODEL=localStorage.getItem(MODEL_KEY)||"";}catch(e){}
  try{
    const ud=navigator.userAgentData;
    if(ud&&ud.getHighEntropyValues){
      ud.getHighEntropyValues(["model"]).then(function(d){
        const m=(d&&d.model)?String(d.model).slice(0,40):"";
        if(m&&m!==MY_MODEL){MY_MODEL=m;try{localStorage.setItem(MODEL_KEY,m);}catch(e){}}
      }).catch(function(){});
    }
  }catch(e){}
}
function clientUUID(){
  try{let u=localStorage.getItem(UUID_KEY);
    if(!u){u=(window.crypto&&crypto.randomUUID)?crypto.randomUUID()
            :"u"+Date.now().toString(16)+Math.random().toString(16).slice(2);
      try{localStorage.setItem(UUID_KEY,u);}catch(e){}}
    return u;}catch(e){return "";}
}
function sigHand(){
  /* 手牌签名（含牌/副露/和张），同手牌只累计一次，避免选项切换刷数 */
  try{return JSON.stringify(concealedList())+"|"+JSON.stringify(meldsBody())+"|"+(S.win||"");}
  catch(e){return ""+Math.random();}
}
function updateLive(){
  const e=el("livetot");
  if(e)e.textContent="今日累计 "+liveTotal+" 番（"+liveCount+" 手）";
}
/* UUID / UA 是**客户端可控**的字符串，不能直接拼进 innerHTML，否则一个恶意
   客户端就能往别人的统计表里塞标签。统一过一遍转义。 */
function esc(s){return String(s==null?"":s).replace(/[&<>"']/g,function(c){
  return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c];});}

/* ---------- ★ v2.9.7：统计面板「显示哪些列」（可自定义） ----------
   STAT_COLS_DEF  = 全部可选列（服务端给，与桌面端同一套 key）
   STAT_COLS_DEF0 = 服务端当前生效的那几列（桌面端「设置 → 统计列」）
   ★ v2.9.21：**只读** —— 以前本机勾选会存 localStorage 覆盖服务端，
     现在一律以服务端为准（电脑端设一次、所有 Web 客户端统一）。  */
const STAT_COLS_DEF=__STATS_COL_DEF__;
const STAT_COLS_DEF0=__STATS_COL_DEFAULT__;
const STATCOLS_KEY="mj_statscols";
/* ★ v2.9.10：明细列（与统计列同一套机制，只是换了一组 key 和 localStorage 键） */
const DETAIL_COLS_DEF=__DETAIL_COL_DEF__;
const DETAIL_COLS_DEF0=__DETAIL_COL_DEFAULT__;
const DETAILCOLS_KEY="mj_detailcols";
/* ★ v2.9.21：列由**电脑端统一管理** —— 这里只读。
   以前本机在「设置」里勾选会存 localStorage 覆盖服务端，
   结果「电脑端改了——手机不变」；现在一律以服务端下发的 def0 为准。 */

/* 一次性清掉老版本留下的本机覆盖，免得用户以为「我明明改过」 */
function purgeColOverride(){
  try{localStorage.removeItem(STATCOLS_KEY);}catch(e){}
  try{localStorage.removeItem(DETAILCOLS_KEY);}catch(e){}
}
/* ★ v2.9.29：本机已经没有任何「自定义列」的入口了（设置里的两个只读勾选区已撤掉），
   这里只需要一个「当前生效是哪几列」的取值器，不再需要 key / save / render。
   参数名 def / def0 沿用老叫法，免得调用处一大堆名字要跟着改。 */
function colStore(def,def0){
  return {
    get:function(){
      const a=(def0||[]).slice();
      const ok=a.filter(k=>def.some(d=>d.k===k));
      return ok.length?ok:def.map(d=>d.k);
    },
  };
}
const STATC=colStore(STAT_COLS_DEF,STAT_COLS_DEF0);
const DETAILC=colStore(DETAIL_COLS_DEF,DETAIL_COLS_DEF0);
function statCols(){return STATC.get();}
function detailCols(){return DETAILC.get();}
function buildStatHead(){
  const h=el("stathead"); if(!h)return;
  const cur=statCols();
  /* ★ v2.9.24：表头必须按 cur 的顺序画 —— 以前按 STAT_COLS_DEF 的定义顺序，
     而单元格按 cur 顺序，两者只要不同就会错列。
     现在两边都只认 cur，名字按 key 查字典（查不到就退回 key）。 */
  h.innerHTML=cur.map(k=>{const d=STAT_COLS_DEF.find(x=>x.k===k)||{n:k};
    return "<th>"+esc(d.n)+"</th>";}).join("");
}
function statCell(k,u){
  switch(k){
    case "user":  return esc((u.uuid||u.user_key||"?").slice(0,16));
    case "ctype": return u.client_type==="desktop"?"桌面":"Web";
    case "ip":    return '<span style="font-size:12px">'+esc(u.ip||"-")+"</span>";
    case "ua":    return '<span style="font-size:12px">'+esc(uaBrief(u.ua))+"</span>";
    case "fan":   return String(u.total_fan||0);
    case "cnt":   return String(u.cnt||0);
    case "reach": return String(u.reach_cnt||0);
    case "last":  return '<span style="font-size:12px">'
      +esc(u.last_ts?new Date(u.last_ts/1).toLocaleString("zh-CN"):"-")+"</span>";
    /* ★ v2.9.9：番种汇总（「无番和×3、碰碰和×1」），太长会挤，所以小字 + 完整串挂 title */
    case "fans":  return '<span style="font-size:12px" title="'+esc(u.fans||"")+'">'
      +esc(u.fans||"-")+"</span>";
    /* ★ v2.9.12：认人四件套。os/browser/dev/nick 都是服务端算好塞进来的，
       这里不用再解析一遍 UA（两端规则一致靠的就是这件事） */
    case "nick":    return nickHtml(u.nick);
    case "os":      return '<span style="font-size:12px">'+esc(u.os||"-")+"</span>";
    case "browser": return '<span style="font-size:12px">'+esc(u.browser||"-")+"</span>";
    case "dev":     return '<span style="font-size:12px" title="'+esc(u.dev||"")+'">'
      +esc(u.dev||"-")+"</span>";
  }
  return "";
}
/* 昵称：认人的主力，稍微显眼一点；没填就一个淡淡的「-」 */
function nickHtml(n){
  n=(n||"").trim();
  if(!n)return '<span style="font-size:12px;opacity:.45">-</span>';
  return '<b style="font-size:12px">'+esc(n)+"</b>";
}
/* 把一长串 User-Agent 压成一个一眼认得出的设备名（与桌面端 _ua_brief 同一套判断） */
function uaBrief(ua){
  const low=(ua||"").toLowerCase();
  if(!low)return "-";
  const M=[["micromessenger","微信"],["ipad","iPad"],["iphone","iPhone"],
           ["harmony","鸿蒙"],["android","Android"],["windows","Windows"],
           ["macintosh","Mac"],["mac os x","Mac"],["linux","Linux"]];
  for(let i=0;i<M.length;i++) if(low.indexOf(M[i][0])>=0) return M[i][1];
  return (ua||"").split("/")[0].trim().slice(0,14)||"-";
}
function showStats(){
  el("statsdlg").classList.add("show");
  showStatTab("stat");          /* ★ v2.9.11：每次打开都回到「统计」页 */
  loadStats();
}
function hideStats(){el("statsdlg").classList.remove("show");closeDetail();}
/* ---------- ★ v2.9.11：统计弹窗的两个分页标签（统计 / 明细） ----------
   `_statTab` 记住当前页。注意：切页**不重新拉数据** ——
   统计表已经画好了，明细是点某一行时才拉的（切回「统计」不该把表格刷没）。 */
let _statTab="stat";
function showStatTab(name){
  _statTab=(name==="detail")?"detail":"stat";
  const a=el("stab_stat"), b=el("stab_detail");
  const pa=el("spane_stat"), pb=el("spane_detail");
  if(a)a.classList.toggle("on",_statTab==="stat");
  if(b)b.classList.toggle("on",_statTab==="detail");
  if(pa)pa.classList.toggle("show",_statTab==="stat");
  if(pb)pb.classList.toggle("show",_statTab==="detail");
}

/* ---------- ★ v2.9.9：逐手牌明细（点统计表某一行展开） ----------
   统计表是「按人聚合」的，看不出他到底打了哪几手；明细把 score_log 的原始行
   按时间倒序列出来，时间精确到毫秒，并列出这一手算了哪些番种。            */
let DETAIL_UK="";
function statRowClick(ev){
  const tr=(ev.target&&ev.target.closest)?ev.target.closest("tr"):null;
  if(!tr)return;
  const uk=tr.getAttribute("data-uk")||"";
  if(!uk)return;
  if(DETAIL_UK===uk){closeDetail();return;}   /* 再点同一行 = 收起 */
  openDetail(uk);
}
function closeDetail(){
  DETAIL_UK="";
  const d=el("statdetail");
  /* ★ v2.9.11：显隐由「统计 / 明细」标签页管（原来是自己控制 display） */
  if(d)d.innerHTML='<div class="tip">在「统计」页点一个人的那一行，这里就显示他的逐手明细。</div>';
}
function openDetail(uk){
  DETAIL_UK=uk;
  const d=el("statdetail");
  if(!d)return;
  showStatTab("detail");        /* ★ v2.9.11：点统计表某行 → 自动切到「明细」页 */
  d.innerHTML='<div class="tip">正在读取明细…</div>';
  const day=(el("statday")&&el("statday").value)||"";
  const q="user_key="+encodeURIComponent(uk)+(day?"&day="+encodeURIComponent(day):"");
  api("/api/stats_detail?"+q).then(j=>{
    if(DETAIL_UK!==uk)return;                 /* 期间又点了别人 → 丢弃这次结果 */
    d.innerHTML=(!j||j.ok===false)
      ? '<div class="tip">明细读取失败：'+esc((j&&j.error)||"未知错误")+'</div>'
      : detailHtml(j);
  }).catch(e=>{
    if(DETAIL_UK!==uk)return;
    d.innerHTML='<div class="tip">明细读取失败：'+esc(e)+'</div>';
  });
}
/* 毫秒级时间：2026/10/9 00:12:33.456 */
function msTime(ts){
  if(!ts)return "-";
  const d=new Date(ts/1);
  return d.toLocaleString("zh-CN")+"."+String(ts%1000).padStart(3,"0");
}
function detailHtml(j){
  const rows=j.rows||[];
  let h='<div style="margin:8px 0 4px;font-weight:600">逐手明细'
       +'　<span style="font-weight:400;color:#6b7684">'+esc(j.user_key||"")
       +'　'+rows.length+' 手'+(j.day?("　"+esc(j.day)):"（全部日期）")+'</span></div>';
  if(j.fans&&j.fans.length)
    h+='<div class="tip">这个人打出的番种：'
      +j.fans.map(f=>esc(f.name)+"×"+f.cnt).join("、")+'</div>';
  if(!rows.length){h+='<div class="tip">没有明细记录。</div>';return h;}
  /* ★ v2.9.10：只画「设置 → 明细列」里勾上的那几列
     ★ v2.9.24：表头**按 cur 的顺序**画（以前按 DETAIL_COLS_DEF 定义顺序，
     与下面按 cur 画的单元格不一致就会错列） */
  const cur=detailCols();
  h+='<div style="max-height:240px;overflow:auto"><table><thead><tr>'
    +cur.map(k=>{const d=DETAIL_COLS_DEF.find(x=>x.k===k)||{n:k};
      return "<th>"+esc(d.n)+"</th>";}).join("")
    +'</tr></thead><tbody>';
  rows.forEach(r=>{
    h+='<tr>'+cur.map(k=>"<td>"+detailCell(k,r)+"</td>").join("")+'</tr>';
  });
  return h+'</tbody></table></div>';
}
/* ★ v2.9.10：明细单元格按列 key 取值（与统计表的 statCell 一一对应） */
function detailCell(k,r){
  switch(k){
    case "day":    return esc(r.day||"-");
    case "time":   return esc(msTime(r.ts_ms));
    case "ctype":  return r.client_type==="desktop"?"桌面":"Web";
    case "ip":     return esc(r.ip||"-");
    case "ua":     return '<span style="font-size:12px" title="'+esc(r.ua||"")+'">'
                     +esc(uaBrief(r.ua))+"</span>";
    case "fan":    return String(r.total_fan||0);
    case "base":   return String(r.base||0);
    case "reach":  return r.reach?"是":"否";
    case "fans_n": return String(r.fans_n||0);
    case "fans":   {const fs=(r.fans||"").split("|").filter(s=>s.trim());
                    const t=fs.join("、")||"-";
                    return '<span title="'+esc(t)+'">'+esc(t)+"</span>";}
    /* ★ v2.9.12：明细里的 nick 是「这一手牌时」的昵称（改名不改历史），
       os/browser/dev 由服务端算好塞进来 */
    case "nick":    return nickHtml(r.nick);
    case "os":      return '<span style="font-size:12px">'+esc(r.os||"-")+"</span>";
    case "browser": return '<span style="font-size:12px">'+esc(r.browser||"-")+"</span>";
    case "dev":     return '<span style="font-size:12px" title="'+esc(r.dev||"")+'">'
                     +esc(r.dev||"-")+"</span>";
  }
  return "";
}
function _todayStr(){
  const t=new Date();
  return t.getFullYear()+"-"+String(t.getMonth()+1).padStart(2,"0")+"-"+String(t.getDate()).padStart(2,"0");
}
function fillStatDays(){
  const sel=el("statday");
  if(!sel)return;
  const today=_todayStr();
  sel.innerHTML='<option value="">全部日期</option><option value="'+today+'">今天（'+today+'）</option>';
}
function loadStats(){
  const day=el("statday")?el("statday").value:"";
  api("/api/stats?day="+encodeURIComponent(day||"")).then(j=>{
    if(!j||j.ok===false){el("statsum").textContent="加载失败";return;}
    const sum=j.summary||{hands:0,fan:0,users:0};
    /* ★ v2.9.9：汇总行带上全局番种榜（「无番和×3、碰碰和×1」） */
    el("statsum").textContent="共 "+sum.hands+" 手 / "+sum.fan+" 番 / "+sum.users+" 人"
      +(sum.fans_txt?"　番种："+sum.fans_txt:"");
    const tb=el("statbody"); tb.innerHTML="";
    closeDetail();                 /* 换日期 / 刷新 → 明细区收起，避免停在旧数据上 */
    const cur=statCols();          /* ★ v2.9.7：只画「设置」里勾上的那几列 */
    (j.users||[]).forEach(u=>{
      const tr=document.createElement("tr");
      tr.setAttribute("data-uk",u.user_key||"");   /* ★ v2.9.9：点这一行看明细 */
      tr.innerHTML=cur.map(k=>"<td>"+statCell(k,u)+"</td>").join("");
      tb.appendChild(tr);
    });
    if(!(j.users||[]).length)
      tb.innerHTML='<tr><td colspan="'+Math.max(cur.length,1)+
        '" style="text-align:center;color:#999">暂无数据</td></tr>';
  }).catch(e=>{el("statsum").textContent="加载失败："+e.message;});
}
function seedLive(){
  fillStatDays();
  api("/api/stats?day="+encodeURIComponent(_todayStr())).then(j=>{
    liveTotal=0;liveCount=0;
    (j&&j.users||[]).forEach(u=>{if(u.uuid===MY_UUID){liveTotal+=u.total_fan||0;liveCount+=u.cnt||0;}});
    updateLive();
  }).catch(()=>{updateLive();});
}

/* ---------- ★ v2.9.40 的「复选框搬进模式行」已在 v2.9.50 废止 ----------
   v2.9.40 为了省横屏的一行高度，用 JS 把 #opts 搬进 .modrow、把 #row_swind 搬进
   #row_rwind。省下高度是真的，代价是**DOM 变成嵌套**：粉块整条裹住绿块、黄块整条
   裹住紫块，外层底色必然盖到内层，四色看起来只剩两种。
   用户 m06603 要求「前面的背景色不覆盖到后面，相当于两行两列」，因此 v2.9.50 把
   四块改成 .blkgrid 的直接子项（同一层级），位置由网格负责，不再需要 JS 搬家。
   同时删除了两处旧实现：横屏媒体查询常量，以及那个负责搬家的函数（本文件内已无
   任何「把一块搬进另一块」的代码）。 */

/* ---------- ★ v2.9.41：紧凑合并（横竖屏都生效） ---------- */
/* 用户 m03251 的要求：
   ① 风位放在北风圈右边 ② 和张放在立牌右边 ③ 最上面的标题栏隐藏
   ① ② 的做法是「把整行搬进去」而不是「把按钮塞进另一个容器」——
   这样 #rwind / #swind / #m_hand / #m_win 的 id 全都不变，
   render() 里那些 getElementById 与 innerHTML 重建一行都不用动。
   ③ 顶栏里有「布局 / 按键」两个下拉 + 连接状态，先搬进底栏 #fbar_sel 再藏，
   否则用户就再也点不到布局和按键了。 */
let V41_DONE=false;
function applyV41Layout(){
  if(V41_DONE)return;
  V41_DONE=true;
  /* ① 风位**不再**并进风圈行（★ v2.9.50）：那样做会让黄色块裹住紫色块，
        外层底色盖掉内层 —— 用户要的是两行两列、互不覆盖。
        现在风圈/风位各自是 .blkgrid 里的一格，位置由网格排，不需要搬。 */
  /* ② 和张并进立牌行 */
  const rh=el("row_hand"), rn=el("row_win");
  if(rh&&rn&&rn.parentNode!==rh){
    rh.appendChild(rn);
    rh.classList.add("merged");
  }
  /* ③ 顶栏：先搬出入功能控件，再整条藏掉 */
  const bar=el("topbar"), slot=el("fbar_sel");
  if(bar&&slot){
    /* 「布局 / 按键」两个下拉 + 连接状态，全搬到底栏 */
    const keep=[...bar.querySelectorAll(".selwrap"), bar.querySelector(".st")];
    keep.forEach(n=>{ if(n) slot.appendChild(n); });
    bar.style.display="none";
    document.body.classList.add("v41-nobar");
  }
}

/* ---------- ★ v2.9.42：底栏收放 ----------
   为什么要有：横屏时底栏常年钉在屏幕底部，占掉一条；想多看几行牌时它碍事，
   但「布局 / 按键」两个下拉和设置/统计入口又都在里面，所以做成「能收能放」。
   记住选择：存 localStorage（mj_fbar，"0"=收起），刷新后还是上次那样。
   ★ 收起时必须让 #fbar_show 那把小把手露出来 —— 否则底栏一藏，两个下拉就再也拿不回来了。
-------------------------------------------------------------------------- */
const FBAR_KEY="mj_fbar";
function fbarApply(hidden){
  const show=el("fbar_show");
  if(hidden){
    document.body.classList.add("v42-fbar-hidden");
    if(show) show.style.display="";
  }else{
    document.body.classList.remove("v42-fbar-hidden");
    if(show) show.style.display="none";
  }
}
function hideFbar(){
  FULL_FELLBACK = false;   /* 用户自己收的，不是全屏降级带来的 */
  fbarApply(true);
  try{localStorage.setItem(FBAR_KEY,"0");}catch(e){}
}
function showFbar(){
  fbarApply(false);
  try{localStorage.setItem(FBAR_KEY,"1");}catch(e){}
}
function loadFbar(){
  let v="1";
  try{v=localStorage.getItem(FBAR_KEY)||"1";}catch(e){v="1";}
  fbarApply(v==="0");
}

/* ★ v2.9.48：全屏。为什么要三个分支：
   ① 标准 API就是 requestFullscreen/exitFullscreen；
   ② iOS Safari（包括微信内置浏览器）只有 webkit 前缀版，且 iPhone 上压根不支持
     元素全屏（只能全屏 video）；
   ③ 不支持时不能报错也不能没反应 —— 退化为「隐藏底栏 + 顶栏（横屏本来已隐）」，
     至少让用户看到屏幕真的多了点地方。实测 iPhone 微信内就走这条。 */
function fullSupported(){
  var de = document.documentElement;
  return !!(de.requestFullscreen || de.webkitRequestFullscreen ||
            de.mozRequestFullScreen || de.msRequestFullscreen);
}
function isFull(){
  return !!(document.fullscreenElement || document.webkitFullscreenElement ||
            document.mozFullScreenElement || document.msFullscreenElement);
}
/* ★ 降级标志：只有「全屏被拒后自动收底栏」这种情况，下次点全屏才改为「把底栏还回来」。
   否则用户自己用 🔻 收起了底栏、再点全屏，就不该被强制展开。 */
var FULL_FELLBACK = false;
function toggleFull(){
  if(FULL_FELLBACK && document.body.classList.contains("v42-fbar-hidden")){
    showFbar(); FULL_FELLBACK = false; return;
  }
  FULL_FELLBACK = false;
  if(!fullSupported()){
    /* 不支持全屏的浏览器：底栏反正能收起，直接帮用户收了，并且不再弹窗 */
    if(document.body.classList.contains("v42-fbar-hidden")){ showFbar(); }
    else { hideFbar(); }
    return;
  }
  if(isFull()){
    var ex = document.exitFullscreen || document.webkitExitFullscreen ||
             document.mozCancelFullScreen || document.msExitFullscreen;
    if(ex){ try{ var pe = ex.call(document); if(pe && pe.catch){ pe.catch(function(){}); } }catch(e){} }
  }else{
    var rq = document.documentElement.requestFullscreen ||
             document.documentElement.webkitRequestFullscreen ||
             document.documentElement.mozRequestFullScreen ||
             document.documentElement.msRequestFullscreen;
    if(rq){
      try{
        var pr = rq.call(document.documentElement);
        /* ★ 必须接住 promise 拒绝：requestFullscreen 在非用户手势、权限策略不允许、
           iOS 不支持元素全屏时会 reject。只用 try{}catch{} 是接不住的（异步），
           会在控制台冒 Uncaught (in promise)，用户看到就是「点了没反应」。
           失败时降级帮用户收起底栏 —— 至少屏幕真的多了点地方。 */
        if(pr && pr.catch){
          /* ★ 顺序很重要：hideFbar() 里会清 FULL_FELLBACK（那是给「用户自己点收起」用的），
             所以必须先调它、再把标志置回 true。 */
          pr.catch(function(){ if(!document.body.classList.contains("v42-fbar-hidden")){ hideFbar(); FULL_FELLBACK = true; } });
        }
      }catch(e){
        if(!document.body.classList.contains("v42-fbar-hidden")){ hideFbar(); FULL_FELLBACK = true; }
      }
    }
  }
}
function syncFullBtn(){
  var b = el("btn_full");
  if(!b){ return; }
  /* 全屏中给一个高亮色，告诉用户再点一次就退出 */
  b.textContent = isFull() ? "✕" : "⛶";
  b.title = isFull() ? "退出全屏" : "全屏（再点一次退出）";
  b.style.background = isFull() ? "#2f7ff0" : "";
  b.style.color = isFull() ? "#fff" : "";
}
["fullscreenchange","webkitfullscreenchange","mozfullscreenchange","MSFullscreenChange"]
  .forEach(function(ev){
    document.addEventListener(ev, function(){ syncFullBtn(); }, false);
  });

/* ---------- 四区块列数自适应（★ v2.9.53）----------
   用户要求：这四块里的按键**永不换行**（m07910）；两行两列实在放不下时，
   允许整体退成四行一列（m07934）。

   为什么要用 JS 量、不用媒体查询：
   按钮宽度 = 字号 + 左右内边距，而这两样都受顶栏「布局 / 按键」两档设置控制，
   一共 7 × 6 = 42 种组合。写死一个 px 断点，换个档位就判错（宽屏被判成窄、
   或者判成两列后按钮溢出）。所以这里直接量真实需求宽度。

   判据：两列所需宽 = max(第一行两块) + max(第二行两块) + 列间距。
   四块的顺序固定是 模式 / 开关 / 风圈 / 风位，所以「第一行」是 模式+开关、
   「第二行」是 风圈+风位 —— 与 grid 的行优先落格顺序一致。
   量的是 scrollWidth（内容真实宽）而不是 clientWidth（会被 flex 压缩影响）。 */

function blkNeedWidth(box){
  /* 一块「不换行」的真实宽度：max(各行内容宽) + 左右 padding + 边框。
     ★ v2.9.63：按钮改成 flex:1 均分后，直接量得到的永远是「当前列宽 ÷ 按钮数」，
       量什么都是「放得下」。所以先加 .measuring 让按钮回到内容宽（CSS 里有对应
       规则），量完立刻撤掉。
     ★ .mod 是 display:contents（没有盒子、量出来是 0×0），所以必须用
       querySelectorAll 穿透它取按钮，否则 5 个模式键会整组漏掉，
       模式块的「需要宽度」被严重低估。 */
  if(!box) return 0;
  box.classList.add("measuring");
  let need = 0;
  box.querySelectorAll(".btns, .modrow").forEach(function(r){
    const gap = parseFloat(getComputedStyle(r).columnGap) || 0;
    const btns = r.querySelectorAll("button");     /* 含 .mod 里的（display:contents） */
    /* ★ v2.9.63 关键修正：布局是 grid「列数=按钮数、每列 1fr」，即同一行内严格等宽。
       所以真正需要的宽度是「**最宽的那个按钮**的宽度 × 按钮数 + 间距」，
       不是「各按钮宽度之和」。
       用「和」会在按钮宽窄不一时低估：360px 屏开关块四个键内容宽 53/68/68/83，
       和 = 285（判「放得下」），可等分后每键只有 72px，
       最宽的「☐ 海底捞月」需 83px → 溢出去被裁掉。
       换成「最宽 × 个数」= 83 × 4 + 间距 = 345，如实判为放不下，
       才会往 tight / ultra 那几档收紧。 */
    let maxW = 0;
    btns.forEach(function(b){ const w = b.getBoundingClientRect().width; if(w > maxW) maxW = w; });
    const w = maxW * btns.length + gap * Math.max(0, btns.length - 1);
    if(w > need) need = w;
  });
  const bcs = getComputedStyle(box);
  need += (parseFloat(bcs.paddingLeft) || 0) + (parseFloat(bcs.paddingRight) || 0);
  need += (parseFloat(bcs.borderLeftWidth) || 0) + (parseFloat(bcs.borderRightWidth) || 0);
  box.classList.remove("measuring");
  return Math.ceil(need);
}

let blkColsTimer = null;
function syncBlockCols(){
  const g = document.querySelector(".blkgrid");
  if(!g) return;
  const boxes = [];
  for(const c of g.children){ if(c.classList && c.classList.contains("blk")) boxes.push(c); }
  if(boxes.length !== 4) return;         /* 结构不对就什么都不做，保持现状最安全 */
  /* 先按「两列」量（清掉 onecol / tight / tight2，否则量到的是被撑满的一列、或收紧后的宽度） */
  g.classList.remove("onecol");
  g.classList.remove("tight");
  g.classList.remove("tight2");
  g.classList.remove("tight3");
  g.classList.remove("ultra");
  const w = boxes.map(blkNeedWidth);
  const gcs = getComputedStyle(g);
  const gap = parseFloat(gcs.columnGap) || 0;
  const need2 = Math.max(w[0], w[2]) + Math.max(w[1], w[3]) + gap;
  const avail = g.clientWidth;
  /* 留 1px 容差：亚像素舍入会让「刚好相等」时出横向滚动条 */
  const one = need2 > avail + 1;
  let need = need2, tight = 0;
  if(one){
    g.classList.add("onecol");
    /* 一列时四块各自铺满整行，逐块量：任何一块放不下就再收紧一档 */
    need = Math.max.apply(null, boxes.map(blkNeedWidth));
    if(need > avail + 1){
      g.classList.add("tight");
      tight = 1;
      need = Math.max.apply(null, boxes.map(blkNeedWidth));
      if(need > avail + 1){
        g.classList.add("tight2");
        tight = 2;
        need = Math.max.apply(null, boxes.map(blkNeedWidth));
        /* ★ v2.9.63：留白收到 2px 还差一点点时，先补一档「留白 1px + 间距 1px」
           （390px 屏就差 11px，掉到收字号太亏，肉眼看不出这档差别）。 */
        if(need > avail + 1){
          g.classList.add("tight3");
          tight = 3;
          need = Math.max.apply(null, boxes.map(blkNeedWidth));
          /* ★ v2.9.63：留白全收完仍放不下，才是「文字本身放不下」，
             这时才收字号（320px 老机型会走到这里）。
             再放不下就真的物理放不下了，交给 overflow-x 兜底。 */
          if(need > avail + 1){
            g.classList.add("ultra");
            tight = 4;
            need = Math.max.apply(null, boxes.map(blkNeedWidth));
          }
        }
      }
    }
  }
  g.title = (one ? "四行一列" : "两行两列") + "（需要 " + need + "px，可用 "
          + Math.round(avail) + "px" + (tight ? "，已收紧留白" : "") + "）";
  g.dataset.blkNeed = String(need);
  g.dataset.blkCols = one ? "1" : "2";
  g.dataset.blkTight = String(tight);
  /* 收到最紧仍放不下：说明这块屏连 4 个按钮的单行都排不开，
     保留 overflow-x:auto 兜底（绝不折行、绝不裁掉按钮） */
  g.dataset.blkOverflow = need > avail + 1 ? "1" : "0";
}
function syncBlockColsLater(){
  clearTimeout(blkColsTimer);
  blkColsTimer = setTimeout(syncBlockCols, 80);
}
window.addEventListener("resize", syncBlockColsLater);
window.addEventListener("orientationchange", syncBlockColsLater);

/* ---------- 四区块配色（★ v2.9.49）----------
   服务端把四色算好（已做过深浅判断），这里只负责写进 CSS 变量。
   单独拉一次配置而不塞进 /api/score 的返回里，是因为配色是「页面级」的、
   跟算不算番无关；顺带做 localStorage 缓存，第二次打开不闪。
   ★ 缓存只用来「首屏先按上次的颜色画」，最终仍以服务端返回为准。
   ★ 注意：本段是 CSS 式块注释，正文里不能出现能闭合自身的两个字符。 */
const BLK_KEY="mj_blocks";
function applyBlocks(cfg){
  if(!cfg||!cfg.colors||cfg.colors.length!==4)return;
  const root=document.documentElement;
  const keys=["mode","opts","rwind","swind"];
  for(let i=0;i<4;i++){
    root.style.setProperty("--blk-"+keys[i], cfg.colors[i]);
    const box=document.querySelector(".blk-"+keys[i]);
    if(box){
      if(cfg.dark&&cfg.dark[i]) box.classList.add("dark");
      else box.classList.remove("dark");
    }
  }
  /* ★ v2.9.50：#opts 不再被搬进模式行，它自己的容器 .blk-opts 就是它的格子，
     深浅 class 直接加在 .blk-opts 上（上面那个循环已经做了），不用再补一遍。 */
}
function saveBlocks(cfg){
  try{ localStorage.setItem(BLK_KEY, JSON.stringify(cfg)); }catch(e){}
}
function loadBlocksCache(){
  try{
    const v=localStorage.getItem(BLK_KEY);
    if(v) applyBlocks(JSON.parse(v));
  }catch(e){}
}
async function refreshBlocks(){
  try{
    const r=await fetch("/api/client_cfg",{cache:"no-store"});
    const j=await r.json();
    if(j&&j.ok&&j.blocks){
      applyBlocks(j.blocks);
      saveBlocks(j.blocks);
    }
  }catch(e){}
}

/* ---------- 启动 ---------- */
(async function(){
  loadToken();
  MY_UUID=clientUUID();
  loadNick();probeModel();             /* ★ v2.9.12 恢复昵称 + 试着问出设备型号 */
  setLayout(loadLayout(),false);       /* ★ v2.7.8 恢复上次选的布局档位（默认「经典」）；内部会填下拉框 */
  applyBtnSize(loadBtnSize(),false);   /* ★ v2.7.6 恢复上次的按键大小（默认「最小」＝老样子）；内部会填下拉框 */
  loadSpeak();markSpeak();             /* ★ v2.9.0 恢复「读番」开关（默认关） */
  purgeColOverride();                 /* ★ v2.9.21 清掉老版本的本机列覆盖 */
  buildStatHead();                     /* ★ v2.9.29 列勾选框已撤，只按当前生效列生成表头 */
  /* ★ v2.9.9：统计表用**事件委托**接点击（行是后画的，不能逐个绑） */
  {const sb=el("statbody"); if(sb&&sb.addEventListener)sb.addEventListener("click",statRowClick);}
  updateJumpBtns();                    /* ★ v2.7.9 底部跳转按钮：没得滚就置灰 */
  applyV41Layout();                    /* ★ v2.9.41 风位/和张并进上一行 + 隐藏顶栏 */
  loadFbar();                          /* ★ v2.9.42 恢复上次的底栏收放状态 */
  syncFullBtn();                       /* ★ v2.9.48 全屏按钮文案跟状态走 */
  loadBlocksCache();                   /* ★ v2.9.49 先按上次的区块配色画一版 */
  refreshBlocks();                     /* ★ v2.9.49 再向服务端确认，返回后覆盖 */
  try{
    const h=await api("/api/health");
    el("st").textContent="已连接";
  }catch(e){el("st").textContent="未连接";}
  render();
  syncBlockCols();                /* ★ v2.9.53 render() 建完按钮才量得到真实宽度 */
  seedLive();
  autoSize();
  syncBlockColsLater();           /* ★ v2.9.53 autoSize() 可能改了变量，停一拍再量一次 */
  document.addEventListener("keydown",e=>{
    /* ★ v2.9.4：Esc 先把「设置 / 口令」弹窗关掉，再取消待选吃 */
    if(e.key==="Escape"){hideSet();hideDlg();S.pending=[]&&render();}
  });
})();
</script></body></html>"""

DEBUG_HTML = r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>__APP__ · 接口自测</title>
<style>
 body{font-family:system-ui,"Microsoft YaHei";margin:24px;max-width:960px}
 textarea{width:100%;height:190px;font-family:Consolas,monospace;font-size:13px}
 button{padding:6px 14px;font-size:14px;margin:6px 8px 6px 0}
 pre{background:#f5f7fa;border:1px solid #dde3ec;padding:10px;overflow:auto}
 code{background:#eef2f7;padding:1px 4px;border-radius:3px}
</style>
<h2>__APP__ · 接口自测</h2>
<p>Web 客户端在 <a href="/">/</a>；接口说明见 <a href="/api/help">/api/help</a></p>
<p>端点：<code>/api/health</code> <code>/api/version</code> <code>/api/tiles</code>
<code>/api/fan_table</code> <code>/api/score</code> <code>/api/waits</code>
<code>/api/readout</code> <code>/audio/&lt;文件名&gt;</code>
<code>/audio/&lt;语音包&gt;/&lt;文件名&gt;</code></p>
<textarea id="req">{
  "melds": [{"kind":"chi","tiles":["W1","W2","W3"]}],
  "concealed": ["W4","W5","W6","T2","T3","T4","B5","B6","B7","B9","B9"],
  "win": "W6",
  "options": {"tsumo": true, "round_wind": "东", "seat_wind": "南", "flowers": 2}
}</textarea><br>
<button onclick="call('/api/score')">算番 /api/score</button>
<button onclick="call('/api/waits')">听牌 /api/waits</button>
<button onclick="load('/api/readout?total=123')">读番 /api/readout?total=123</button>
<button onclick="load('/api/readout?total=123&set=女声')">读番（换语音包 /api/readout?total=123&amp;set=女声）</button>
<button onclick="load('/api/tiles')">牌张表</button>
<button onclick="load('/api/fan_table')">番种表</button>
<button onclick="load('/api/version')">版本</button>
<pre id="out">（结果）</pre>
<script>
let TK=new URLSearchParams(location.search).get('token')||'';
function hd(){return TK?{'Content-Type':'application/json','X-Api-Token':TK}
                    :{'Content-Type':'application/json'};}
async function call(path){
  const out=document.getElementById('out');
  try{
    const r=await fetch(path,{method:'POST',headers:hd(),
                              body:document.getElementById('req').value});
    out.textContent=JSON.stringify(await r.json(),null,2);
  }catch(e){out.textContent='请求失败: '+e;}
}
async function load(path){
  const out=document.getElementById('out');
  try{const r=await fetch(path,{headers:hd()});
      out.textContent=JSON.stringify(await r.json(),null,2);}
  catch(e){out.textContent='请求失败: '+e;}
}
</script></html>"""

MANIFEST = {
    "name": WEB_TITLE,
    "short_name": "算番客户端",
    "start_url": "./",
    "display": "standalone",
    "background_color": "#f4f6fa",
    "theme_color": "#2f7ff0",
    "icons": [{"src": "/tiles/J1.png", "sizes": "44x60", "type": "image/png"}],
}


def render_web_client(app_name: str = APP_NAME, show=(), speak_default: bool = True,
                      voice_set=None, voice_sets=None, stats_cols=None,
                      detail_cols=None, flower_palette=None) -> str:
    """生成 Web 客户端页面（★ v2.7.5；★ v2.9.1 加 `speak_default`；★ v2.9.3 加语音包）

    四件事：① 填应用名；② 决定模式行里「接口自测页 / 换口令」两个按钮**显示还是隐藏**（见 WEB_SHOW_ITEMS）；
    ③ ★ v2.9.1 把「默认开启自动读番」写进页面（`SPEAK_DEFAULT`），页面据此决定「🔊 读番」默认开不开；
    ④ ★ v2.9.61 语音包与字间气口**全由服务器端决定**，页面不再有「语音：」下拉；
    页面读番时调 `/voice.wav` 拿服务器拼好的整段音频，各设备听感完全一致。
    ⑤ ★ v2.9.7 把**统计面板可用列**与**服务器端默认显示哪几列**写进页面
    （`STATS_COL_DEF` / `STATS_COL_DEFAULT`），手机在本页「设置」里改过就以那台设备为准。
    """
    on = set(show or ())
    html = WEB_CLIENT.replace("__APP__", app_name)
    # ★ v2.9.7：Web 客户端标题固定叫「国标算番器客户端」（浏览器标签与页头都用它）
    html = html.replace("__APP_TITLE__", WEB_TITLE)
    html = html.replace("__SHOW_DEBUG__", "" if "debug" in on else "display:none")
    html = html.replace("__SHOW_TOKEN__", "" if "token" in on else "display:none")
    html = html.replace("__SPEAK_DEFAULT__", "true" if speak_default else "false")
    # ★ v2.9.18：牌池彩色角标（立牌/暗杠/明杠/碰/吃/胡牌）的颜色与顺序 —— 与桌面版同源
    #   ensure_ascii=True 让中文变成 \uXXXX 转义，塞进 <script> 里最安全（不会碰到引号/编码问题）
    html = html.replace("__BADGE_ORDER__", json.dumps(list(BADGE_ORDER), ensure_ascii=True))
    html = html.replace("__BADGE_COLORS__", json.dumps(dict(BADGE_COLORS), ensure_ascii=True))
    html = html.replace("__BADGE_TEXTS__", json.dumps(dict(BADGE_TEXTS), ensure_ascii=True))
    html = html.replace("__BADGE_DARK_TEXT__", json.dumps(list(BADGE_DARK_TEXT), ensure_ascii=True))
    # ★ v2.9.54：花牌角标的 8 种颜色（唯一真源在 mahjong_core，桌面版直接 import）
    # （花牌角标配色在函数末尾统一处理，见 flower_palette 参数）
    # ★ v2.9.61：语音包不再由页面选（下拉已撤），所以这里不再注入 VOICE_SETS/VOICE_SET；
    #   页面只调 /voice.wav 拿服务器拼好的整句，跟着电脑端设置走。
    # ★ v2.9.7：统计列（全部可选项 + 服务器端默认显示的那几列）
    html = html.replace("__STATS_COL_DEF__", json.dumps(
        [{"k": k, "n": n} for k, n in STATS_COL_ITEMS], ensure_ascii=True))
    html = html.replace("__STATS_COL_DEFAULT__", json.dumps(
        list(stats_cols_normalize(stats_cols, STATS_COLS_WEB_DEFAULT)),
        ensure_ascii=True))
    # ★ v2.9.10：明细列（全部可选项 + 服务器端默认显示的那几列）
    html = html.replace("__DETAIL_COL_DEF__", json.dumps(
        [{"k": k, "n": n} for k, n in DETAIL_COL_ITEMS], ensure_ascii=True))
    html = html.replace("__DETAIL_COL_DEFAULT__", json.dumps(
        list(detail_cols_normalize(detail_cols, DETAIL_COLS_WEB_DEFAULT)),
        ensure_ascii=True))
    # ★ v2.9.55：花牌角标配色方案 —— 8 个底色 + 文字色由 mahjong_core 算好再注入，
    #   页面只管用（换方案只改 mahjong_core，页面不用跟着改）
    _fb_pid = flower_badge_palette_of(flower_palette)
    html = html.replace("__FLOWER_BADGE_COLORS__", json.dumps(
        dict(flower_badge_colors(_fb_pid)), ensure_ascii=True))
    html = html.replace("__FLOWER_BADGE_TEXT__", json.dumps(
        flower_badge_text(_fb_pid), ensure_ascii=True))
    return html


def _tile_image_bytes(name: str) -> Optional[bytes]:
    """把《麻将图》里的牌面图读出来给 Web 客户端用（只允许白名单文件名）"""
    if not TILE_FILE_RE.match(name):
        return None
    for d in ("麻将图", "tiles"):
        p = os.path.join(HERE, d, name)
        if os.path.exists(p):
            try:
                with open(p, "rb") as fp:
                    return fp.read()
            except OSError:
                return None
    return None


def _voice_file_bytes(name: str, voice_dir: Optional[str]) -> Optional[bytes]:
    """把指定语音包里的读番音频读出来给 Web 客户端播（白名单文件名，防目录穿越）

    ★ v2.9.13：整句语音包会把录音按数字段分目录放（`女声\\100-199\\123.mp3`），
    只在包根目录找会 404 —— 根目录没有就再看它下面一层（和 `_pack_clip_count()` 同一口径）。
    """
    if not voice_dir or not voice_name_ok(name):
        return None
    p = os.path.join(voice_dir, name)
    if not os.path.exists(p):                       # 根目录没有 → 往下看一层
        try:
            for sub in sorted(os.listdir(voice_dir)):
                cand = os.path.join(voice_dir, sub, name)
                if os.path.isdir(os.path.join(voice_dir, sub)) and os.path.exists(cand):
                    p = cand
                    break
        except OSError:
            return None
    if not os.path.exists(p):
        return None
    try:
        with open(p, "rb") as fp:
            return fp.read()
    except OSError:
        return None


def _voice_mime(name: str) -> str:
    return "audio/wav" if name.lower().endswith(".wav") else "audio/mpeg"


# ★ v2.7.4：客户端（手机/平板浏览器）「提前断开」时会抛这几个异常 —— 属于正常现象，
#   不当错误处理（见下方 Handler.handle_one_request / QuietHTTPServer.handle_error）
CLIENT_GONE_ERRORS = (ConnectionResetError, ConnectionAbortedError,
                      BrokenPipeError, TimeoutError)


class Handler(BaseHTTPRequestHandler):
    server_version = "MahjongApi/1.0"
    protocol_version = "HTTP/1.1"
    engine: Engine = None          # 由 ApiServer 注入
    token: str = ""
    anon: tuple = ()               # ★ v2.5.0 免口令分组（见 ANON_GROUPS）
    show: tuple = ()               # ★ v2.7.5 Web 页面上要显示的可选按钮（见 WEB_SHOW_ITEMS）
    speak_default: bool = True     # ★ v2.9.1 Web 页面「🔊 读番」默认开不开（桌面端设置）
    voice_set: str = ""            # ★ v2.9.3 Web 页面「语音：」下拉的默认选项（桌面端设置）

    # ---- 基础
    def log_message(self, fmt, *args):        # noqa: A003
        if getattr(self.server, "verbose", False):
            sys.stderr.write("[api] %s - %s\n" % (self.address_string(), fmt % args))

    # ★ v2.7.4：手机 / 平板浏览器随时会「提前断开」—— 刷新页面、切到后台、关掉标签页，
    #   都会让 TCP 连接直接被切掉（RST）。标准库此时会在 rfile.readline() 里抛
    #   ConnectionResetError，并在控制台打一整屏 traceback：
    #       Exception occurred during processing of request from ('192.168.x.x', 52542)
    #   那是**噪声，不是程序出错**（不影响服务、不影响算番）；这里直接忽略。
    def handle_one_request(self) -> None:      # noqa: N802
        try:
            super().handle_one_request()
        except CLIENT_GONE_ERRORS:
            self.close_connection = True

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Api-Token")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send(self, obj, status: int = 200, ctype: str = "application/json; charset=utf-8",
              no_store: bool = False):
        if isinstance(obj, (dict, list)):
            body = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        else:
            body = str(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        if no_store:
            # ★ v2.9.6：HTML 页面一律不缓存。否则程序已经升级到新版本，手机浏览器还拿着
            #   昨天那份旧页面——新加的按钮（比如「统计」）就永远显示不出来，
            #   看起来像「功能没实现」，实际只是页面没更新。
            self.send_header("Cache-Control", "no-store, max-age=0")
        self._cors()
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:                     # noqa: BLE001
            pass

    def _fail(self, message: str, status: int = 400) -> None:
        self._send({"ok": False, "error": message}, status)

    def _anon_ok(self) -> bool:
        """当前请求路径是不是在所勾的「免口令」范围里（口令为空时本就不校验，不用它）"""
        groups = self.anon or ()
        if not groups:
            return False
        path = urlparse(self.path).path.rstrip("/") or "/"
        for g in groups:
            for pref in ANON_GROUPS.get(g, ()):
                if pref.endswith("*"):            # 前缀项（如 /tiles/*）
                    if path.startswith(pref[:-1]):
                        return True
                elif path == pref:                 # 精确项（"/"、"/debug"、"/api/score"…）
                    return True
        return False

    def _check_token(self) -> bool:
        if not self.token:
            return True
        if self._anon_ok():          # ★ 勾了「免口令」的那几类直接放行
            return True
        got = self.headers.get("X-Api-Token") or ""
        if not got:
            q = parse_qs(urlparse(self.path).query)
            got = (q.get("token") or [""])[0]
        if got != self.token:
            self._fail("缺少或错误的 X-Api-Token", 401)
            return False
        return True

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as exc:              # noqa: BLE001
            raise ApiError("请求体不是合法 JSON：%s" % exc)
        if not isinstance(data, dict):
            raise ApiError("请求体必须是 JSON 对象")
        return data

    # ---- 统计（★ v2.9.6）
    def _record_score(self, out: dict, body: dict) -> None:
        """把一次算番结果落库。失败仅记日志，绝不抛异常影响算番主流程。"""
        stats = getattr(self, "stats", None)
        if stats is None or not isinstance(out, dict):
            return
        try:
            uuid = (str(body.get("uuid") or "").strip()
                    or (self.headers.get("X-Client-UUID") or "").strip())
            ip = self.client_address[0] if self.client_address else ""
            ua = self.headers.get("User-Agent") or ""
            uk = user_key_from(uuid, ip, ua)
            ts_ms = int(time.time() * 1000)
            total = int(out.get("total") or 0)
            base = int(out.get("base") or 0)
            reach = 1 if out.get("reach_standard") else 0
            fans_n = len(out.get("fans") or [])
            # 去重签名：同一手牌（UUID + 牌 + 和张）2 秒内重复请求不重复记
            sig = hand_sig(uuid,
                           json.dumps(body.get("concealed"), ensure_ascii=False),
                           json.dumps(body.get("melds"), ensure_ascii=False),
                           body.get("win") or "")
            # ★ v2.9.12：客户端上报的昵称 / 设备型号
            #   型号：navigator.userAgentData.getHighEntropyValues(['model']) 拿到的，
            #   比 UA 解析准（UA 在安卓 16+ 被削减成 "K"）。局域网明文 http 多半拿不到，
            #   拿不到就是空串，退回 UA 解析，不影响别的。
            nick = str(body.get("nick") or "").strip()[:24]
            model = str(body.get("model") or "").strip()[:40]
            if nick:
                # 走一遍冲突处理：同名同 IP 过户、异 IP 加 #N，拿回真正生效的名字
                nick = stats.set_nick(uk, ip, nick)
            stats.record(ts_ms=ts_ms, user_key=uk, uuid=uuid, client_type="web",
                         ip=ip, ua=ua, total_fan=total, base=base,
                         reach=reach, fans_n=fans_n, sig=sig,
                         # ★ v2.9.9：番种名落库（明细里能看到这一手算了哪些番）
                         fans=fans_text(out.get("fans")),
                         # ★ v2.9.12
                         model=model, nick=nick)
        except Exception as exc:             # noqa: BLE001
            try:
                sys.stderr.write("[stats] 记录算番失败：%r\n" % (exc,))
            except Exception:
                pass

    def _stats_json(self) -> dict:
        """GET /api/stats 的返回（★ v2.9.6）：按天聚合的全部用户统计。

        ?day=YYYY-MM-DD 限定某天；不带 day 则统计全部日期（按用户跨天合计）。
        """
        stats = getattr(self, "stats", None)
        if stats is None:
            return {"ok": False, "error": "统计库不可用"}
        q = parse_qs(urlparse(self.path).query)
        day = (q.get("day") or [""])[0].strip() or None
        return {"ok": True, "day": day,
                "summary": stats.total_summary(day),
                "users": stats.aggregate(day)}

    # ---------------------------------------------------------------- 大屏看板
    def _wall_html(self) -> str:
        """GET /wall（★ v2.9.35）：大屏看板的网页版

        给电视盒子（当贝 B1/B3/H5 等）自带浏览器打开用 —— 比投屏省事得多：
        Miracast 全在网卡驱动/OS 层，应用层没有 API，程序里根本加不了。
        """
        try:
            from mahjong_wall_web import render_wall_page
        except Exception as exc:          # noqa: BLE001
            return ("<!DOCTYPE html><meta charset='utf-8'>"
                    "<body style='background:#000;color:#f88;font:16px sans-serif;"
                    "padding:24px'>看板页面模块导入失败：%r<br><br>"
                    "请确认 mahjong_wall_web.py 与 mahjong_wall_core.py 在同一目录。</body>"
                    % (exc,))
        return render_wall_page(APP_NAME)

    def _client_cfg_json(self) -> Dict:
        """网页客户端要的页面级配置（★ v2.9.49）

        目前只有四区块配色。**故意做得这么小** —— 这个接口匿名可读，
        多塞一个字段就多一分泄漏面。以后要加新的「页面级」配置再往里扩，
        但凡是涉及口令/统计/局域网的一律不要放这里。
        """
        try:
            from mahjong_web_blocks import block_theme
        except Exception:            # noqa: BLE001
            # 配色模块缺失也不该让手机白屏 —— 退回内置马卡龙常量
            return {"ok": True, "blocks": {
                "id": "macaron",
                "colors": ["#EBBCD0", "#BCEBD0", "#EBE2BC", "#D0BCEB"],
                "dark": [False, False, False, False],
                "text": ["#333333"] * 4,
                "chip": ["#FFFFFF"] * 4,
            }}
        pid = ""
        try:
            # ★ 取配置的方式与 _wall_json 完全一致：handler 上可能没有这份配置，
            #   要回查所属 ApiServer；照抄它能保证「桌面端改完配色，网页刷新即生效」。
            cfg = getattr(self, "wall_cfg", None)
            if cfg is None:
                owner = getattr(self, "wall_owner", None)
                cfg = getattr(owner, "wall_cfg", None)
            pid = str((cfg or {}).get("web_block_palette") or "")
        except Exception:            # noqa: BLE001
            pid = ""
        th = block_theme(pid)
        return {"ok": True, "blocks": {
            "id": th["id"],
            "colors": list(th["colors"]),
            "dark": list(th["dark"]),
            "text": list(th["text"]),
            "chip": list(th["chip"]),
        }}

    def _wall_json(self) -> dict:
        """GET /api/wall?day=YYYY-MM-DD（★ v2.9.35）：看板要画的全部数据

        口径与桌面版「📺 大屏看板」逐字一致 —— 都走 `mahjong_wall_web.build_payload`
        → `mahjong_wall_core`，不在服务端另写一套聚合逻辑。
        """
        try:
            from mahjong_wall_web import render_wall_payload
        except Exception as exc:          # noqa: BLE001
            return {"ok": False, "msg": "看板模块导入失败：%r" % (exc,)}
        q = parse_qs(urlparse(self.path).query)
        day = (q.get("day") or [""])[0].strip()
        if not day:
            day = time.strftime("%Y-%m-%d")     # 大屏默认看「今天」，不是全部日期
        cfg = getattr(self, "wall_cfg", None)
        if cfg is None:
            # ★ v2.9.35：handler 上不复制配置，实时回查所属 ApiServer ——
            #   桌面端改配色后网页立刻生效，不必重启服务（实测踩过这个坑）
            owner = getattr(self, "wall_owner", None)
            cfg = getattr(owner, "wall_cfg", None)
        return render_wall_payload(getattr(self, "stats", None), day,
                                   dict(cfg or {}), APP_NAME)


    def _stats_detail_json(self) -> dict:
        """GET /api/stats_detail?user_key=…&day=…（★ v2.9.9）：某个用户的逐手牌明细

        不带 day = 全部日期。返回 `rows`（时间倒序）+ 该用户的番种榜 `fans`。
        user_key 是必填；拿不到就给 ok:false（前端弹提示，不要静默空表）。
        """
        stats = getattr(self, "stats", None)
        if stats is None:
            return {"ok": False, "error": "统计库不可用"}
        q = parse_qs(urlparse(self.path).query)
        uk = (q.get("user_key") or [""])[0].strip()
        day = (q.get("day") or [""])[0].strip() or None
        if not uk:
            return {"ok": False, "error": "缺少 user_key"}
        try:
            rows = stats.detail_rows(uk, day)
            fans = [{"name": n, "cnt": c} for n, c in stats.fans_top(day, uk)]
        except Exception as exc:       # noqa: BLE001
            return {"ok": False, "error": "读取明细失败：%r" % (exc,)}
        return {"ok": True, "user_key": uk, "day": day, "rows": rows,
                "fans": fans}

    def _set_nick_json(self, body: Optional[dict] = None) -> dict:
        """POST /api/set_nick（★ v2.9.12）：客户端上报「我叫什么」

        请求体 {uuid, nick}；空 nick = 取消昵称。
        返回 **实际生效**的名字 `nick` —— 可能带 #2/#3 后缀（撞名且不同 IP 时），
        前端要把它回写进 localStorage，否则用户看到的和实际显示的不一样。

        ★ body 由 do_POST 传进来：请求体只能读一次，这里再 `self._json_body()`
          会读不到东西（do_POST 已经读过了）。
        """
        stats = getattr(self, "stats", None)
        if stats is None:
            return {"ok": False, "error": "统计库不可用"}
        if body is None:
            try:
                body = self._json_body()
            except ApiError as exc:
                return {"ok": False, "error": str(exc)}
        uuid = (str(body.get("uuid") or "").strip()
                or (self.headers.get("X-Client-UUID") or "").strip())
        ip = self.client_address[0] if self.client_address else ""
        ua = self.headers.get("User-Agent") or ""
        uk = user_key_from(uuid, ip, ua)
        raw = str(body.get("nick") or "").strip()[:24]
        try:
            nick = stats.set_nick(uk, ip, raw)
        except Exception as exc:              # noqa: BLE001
            sys.stderr.write("[stats] 设置昵称失败：%r\n" % (exc,))
            return {"ok": False, "error": "设置昵称失败"}
        return {"ok": True, "user_key": uk, "nick": nick}

    def _query_readout(self) -> dict:
        """读番的 GET 查询串 → 与 POST 相同的结构（/api/readout?total=123&speak=1&set=女声）"""
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        body: dict = {}
        for key in ("total", "n"):
            if key in q:
                body["total"] = q[key]
                break
        for key in ("prefix", "speak"):
            if key in q:
                body[key] = str(q[key]).lower() in ("1", "true", "yes", "on")
        for key in ("set", "voice_set", "pack"):        # ★ v2.9.3 选语音包
            if key in q:
                body["set"] = q[key]
                break
        return body

    def _query_body(self) -> dict:
        """把 GET 查询串转成与 POST 相同的结构"""
        q = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
        body: dict = {}
        if "melds" in q:
            try:
                body["melds"] = json.loads(q["melds"])
            except Exception:                 # noqa: BLE001
                raise ApiError("melds 参数应为 JSON 数组字符串")
        for key in ("concealed", "counts", "hand"):
            if key in q:
                try:
                    val = json.loads(q[key])
                except Exception:             # noqa: BLE001
                    val = [c for c in q[key].split(",") if c]
                body["concealed" if key != "counts" else "counts"] = val
                break
        if "counts" in body:
            body["concealed"] = body.pop("counts")
        if "win" in q:
            body["win"] = q["win"]
        opts = {}
        for key in ("tsumo", "last_tile", "rob_kong", "kong_bloom",
                    "last_draw", "last_discard"):
            if key in q:
                opts[key] = str(q[key]).lower() in ("1", "true", "yes", "on")
        for key in ("round_wind", "seat_wind"):
            if key in q:
                opts[key] = q[key]
        if "flowers" in q:
            opts["flowers"] = q["flowers"]
        if opts:
            body["options"] = opts
        return body

    # ---- 方法
    def do_OPTIONS(self):                     # noqa: N802
        self.send_response(204)
        self.send_header("Content-Length", "0")
        self._cors()
        self.end_headers()

    def do_GET(self):                         # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        # ★ v2.5.0：静态资源也走一次口令检查（它们默认在免口令白名单里；
        #   若用户在「免口令访问设置」里把 Web 客户端/自测页关了，则会要口令 ——
        #   这时用 http://ip:端口/?token=口令 打开页面即可）
        if not self._check_token():
            return
        # ---- 静态资源
        if path in ("/", "/web", "/index.html"):
            return self._send(render_web_client(APP_NAME, getattr(self, "show", ()),
                                                bool(getattr(self, "speak_default", True)),
                                                # ★ v2.9.7：统计面板默认显示哪几列
                                                stats_cols=getattr(
                                                    self, "stats_cols", None),
                                                # ★ v2.9.10：明细面板默认显示哪几列
                                                detail_cols=getattr(
                                                    self, "detail_cols", None),
                                                # ★ v2.9.55：花牌角标配色方案
                                                flower_palette=getattr(
                                                    self, "flower_badge_palette", None)),
                              ctype="text/html; charset=utf-8", no_store=True)
        if path == "/debug":
            return self._send(DEBUG_HTML.replace("__APP__", APP_NAME),
                              ctype="text/html; charset=utf-8", no_store=True)
        # ★ v2.9.35：大屏看板网页版（给电视盒子/手机浏览器打开，不用投屏）
        if path == "/wall":
            return self._send(self._wall_html(),
                              ctype="text/html; charset=utf-8", no_store=True)
        if path == "/manifest.webmanifest":
            return self._send(MANIFEST,
                              ctype="application/manifest+json; charset=utf-8")
        if path in ("/favicon.ico", "/apple-touch-icon.png"):
            data = _tile_image_bytes("J1.png")   # 用「中」当图标
            if data is None:
                return self._fail("没有可用的图标", 404)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self._cors()
            self.end_headers()
            try:
                self.wfile.write(data)
            except Exception:                 # noqa: BLE001
                pass
            return
        if path.startswith("/tiles/"):
            name = path.split("/")[-1]
            data = _tile_image_bytes(name)
            if data is None:
                return self._fail("找不到牌面图：%s" % name, 404)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self._cors()
            self.end_headers()
            try:
                self.wfile.write(data)
            except Exception:                 # noqa: BLE001
                pass
            return
        # ★ v2.9.61：整句拼好的 WAV（气口由服务器端统一控制，Web 端一次取走）
        #   放在 /audio/ 之前判断，免得被那条通用规则吃掉
        if path == "/voice.wav":
            qs = {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}
            raw = qs.get("total", qs.get("n"))
            try:
                total = int(str(raw or "").strip())
            except Exception:                     # noqa: BLE001
                return self._fail("缺少或非法的 total（要念的番数），例：/voice.wav?total=106", 400)
            prefix = qs.get("prefix")
            with_prefix = True if prefix is None else \
                str(prefix).lower() not in ("0", "false", "no", "off")
            data = self.engine.readout_wav(total, with_prefix)
            if data is None:
                return self._fail("拼不出整句音频（缺 ffmpeg / 缓存没预热好 / 缺读音），"
                                  "请回退到 /api/readout 逐段取", 503)
            self.send_response(200)
            self.send_header("Content-Type", "audio/wav")
            self.send_header("Content-Length", str(len(data)))
            # 番数 + 气口一起进缓存键：改气口后浏览器不会拿到旧的那段
            self.send_header("Cache-Control", "no-cache")
            self._cors()
            self.end_headers()
            try:
                self.wfile.write(data)
            except Exception:                 # noqa: BLE001
                pass
            return
        # ★ v2.9.0：读番音频（和牌面图一样按白名单放行，手机端直接播）
        # ★ v2.9.3：支持 `/audio/<语音包>/<文件>`（页面选了哪套就取哪套）；不带包名就用服务器的当前套
        if path.startswith("/audio/"):
            rest = path[len("/audio/"):]
            head, _, tail = rest.rpartition("/")
            pack, name = (head, tail) if head else ("", tail)
            pack, name = unquote(pack), unquote(name)
            data = _voice_file_bytes(name, self.engine.voice_dir(pack or None))
            if data is None:                      # 有些客户端直接把中文按原字节发过来
                raw = unquote(head.encode("latin-1", "ignore").decode("utf-8", "ignore"))
                name = unquote(tail.encode("latin-1", "ignore").decode("utf-8", "ignore"))
                data = _voice_file_bytes(name, self.engine.voice_dir(raw or None))
            if data is None:
                return self._fail("找不到读番音频：%s（见 /api/help）" % name, 404)
            self.send_response(200)
            self.send_header("Content-Type", _voice_mime(name))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self._cors()
            self.end_headers()
            try:
                self.wfile.write(data)
            except Exception:                 # noqa: BLE001
                pass
            return
        try:
            if path == "/api/help":
                return self._send(HELP_TEXT, ctype="text/plain; charset=utf-8")
            if path == "/api/health":
                return self._send({"ok": True, "server": API_NAME})
            if path == "/api/version":
                return self._send(self.engine.version())
            if path == "/api/tiles":
                return self._send({"ok": True, "tiles": self.engine.tiles_table()})
            if path == "/api/fan_table":
                return self._send({"ok": True, "table": self.engine.fan_table()})
            if path == "/api/score":
                body = self._query_body()
                out = self.engine.score(body)
                self._record_score(out, body)
                return self._send(out)
            if path == "/api/stats":
                return self._send(self._stats_json())
            if path == "/api/wall":              # ★ v2.9.35 大屏看板数据
                return self._send(self._wall_json())
            if path == "/api/client_cfg":        # ★ v2.9.49 网页四区块配色
                return self._send(self._client_cfg_json())
            if path == "/api/stats_detail":      # ★ v2.9.9 逐手牌明细
                return self._send(self._stats_detail_json())
            if path in ("/api/waits", "/api/wins", "/api/waits_all"):
                return self._send(self.engine.waits(self._query_body(),
                                                    only_reach=path != "/api/waits_all"))
            if path == "/api/readout":             # ★ v2.9.0 读番（GET 简写形式）
                return self._send(self.engine.readout_request(self._query_readout()))
            self._fail("未知接口：%s（见 /api/help）" % path, 404)
        except ApiError as exc:
            self._fail(exc.message, exc.status)
        except Exception as exc:               # noqa: BLE001
            self._fail("内部错误：%r" % (exc,), 500)

    def do_POST(self):                        # noqa: N802
        path = urlparse(self.path).path.rstrip("/") or "/"
        if not self._check_token():
            return
        try:
            body = self._body()
            if path == "/api/score":
                out = self.engine.score(body)
                self._record_score(out, body)
                return self._send(out)
            if path in ("/api/waits", "/api/wins", "/api/waits_all"):
                return self._send(self.engine.waits(body,
                                                    only_reach=path != "/api/waits_all"))
            if path == "/api/readout":             # ★ v2.9.0 读番
                return self._send(self.engine.readout_request(body))
            if path == "/api/set_nick":            # ★ v2.9.12 上报昵称
                return self._send(self._set_nick_json(body))
            if path in ("/api/health", "/api/version"):
                return self.do_GET()
            self._fail("未知接口：%s（见 /api/help）" % path, 404)
        except ApiError as exc:
            self._fail(exc.message, exc.status)
        except Exception as exc:               # noqa: BLE001
            self._fail("内部错误：%r" % (exc,), 500)


class QuietHTTPServer(ThreadingHTTPServer):
    """★ v2.7.4：把「客户端提前断开」类异常的 traceback 静音

    `socketserver` 默认的 `handle_error()` 会把**任何**异常连 traceback 一起打到控制台，
    而手机上最常见的就是刷新/关闭页面导致的 ConnectionResetError（一大屏
    「Exception occurred during processing of request from ('192.168.x.x', 52542)」）。
    那类异常对服务毫无影响，属于噪声；**其余异常照旧完整打印**（不掩盖真问题）。
    开了 verbose 时会打一行简短提示，便于排查「连接数异常」这类情况。
    """

    def handle_error(self, request, client_address) -> None:     # noqa: ARG002
        exc = sys.exc_info()[1]
        if isinstance(exc, CLIENT_GONE_ERRORS):
            if getattr(self, "verbose", False):
                ip = client_address[0] if client_address else "?"
                sys.stderr.write("[api] %s 提前断开连接（正常现象，已忽略）\n" % ip)
            return
        super().handle_error(request, client_address)


class ApiServer:
    """本地 API 服务（可在主程序里内嵌启动，也可单独运行）"""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT,
                 token: str = "", rules_path: Optional[str] = None,
                 verbose: bool = False, anon=None, show=None,
                 base_dir: Optional[str] = None, speak_default: bool = True,
                 voice_set: Optional[str] = None,
                 voice_gap: Optional[int] = None,
                 stats: Optional["StatsDB"] = None, stats_cols=None,
                 detail_cols=None, wall_cfg=None, flower_badge_palette=None):
        self.host = host
        self.port = int(port)
        self.token = token or ""
        # ★ v2.5.0 免口令分组：anon=None 表示「用默认」（web+debug，与旧版行为一致）；
        #   anon=() 才是「全部要口令」。
        self.anon = tuple(ANON_DEFAULT if anon is None else anon)
        # ★ v2.7.5：Web 页面上要显示的可选按钮（接口自测页 / 换口令），默认都不显示
        self.show = tuple(WEB_SHOW_DEFAULT if show is None else show)
        self.verbose = verbose
        # ★ v2.9.0：base_dir＝算番器所在目录（读番找《数字》音频、规则表用）；None＝本文件所在目录
        self.base_dir = base_dir or HERE
        # ★ v2.9.1：Web 页面「🔊 读番」默认状态（桌面端「设置 → 通用 → 默认开启自动读番」传进来）
        self.speak_default = bool(speak_default)
        # ★ v2.9.3：服务器端默认用哪一套录音（桌面端「设置 → 通用 → 语音包」传进来；
        #   空＝用默认包；页面上的「语音：」下拉初始值也用它）
        self.voice_set = str(voice_set or "")
        # ★ v2.9.61：字与字之间的气口（桌面端「设置 → 通用 → 字间气口」传进来；
        #   Web 端跟着服务器走，手机不需要自己设置，也设不了）
        self.voice_gap = _gap_of(voice_gap)
        # ★ v2.9.7：Web 统计弹窗默认显示哪几列（桌面端「设置 → 通用 → 统计显示列」传进来；
        #   手机自己在本页「设置」里改过就以那台设备为准，存在 localStorage）
        self.stats_cols = stats_cols_normalize(stats_cols, STATS_COLS_WEB_DEFAULT)
        # ★ v2.9.10：Web 明细面板默认显示哪几列（桌面端「设置 → 通用 → 明细显示列」传进来）
        self.detail_cols = detail_cols_normalize(detail_cols,
                                                 DETAIL_COLS_WEB_DEFAULT)
        # ★ v2.9.55：花牌角标配色方案（桌面端「设置 → 读番 → 花牌角标配色」传进来；
        #   改一次所有设备统一生效，手机不需要自己设置）
        self.flower_badge_palette = flower_badge_palette_of(flower_badge_palette)
        self.engine = Engine(rules_path, base_dir=self.base_dir,
                             speak_default=self.speak_default, voice_set=self.voice_set,
                             voice_gap=self.voice_gap)
        # ★ v2.9.6：算番统计库（SQLite / WAL）。
        #   优先用调用方传进来的实例（桌面端与 Web 端共用同一份文件）；
        #   没传则在 base_dir 下新建。落库失败绝不能影响 API 主流程，所以这里兜底。
        try:
            if stats is None:
                stats = StatsDB(os.path.join(self.base_dir, "mahjong_stats.db"))
            self.stats = stats
        except Exception as exc:      # noqa: BLE001
            sys.stderr.write("[stats] 统计库初始化失败（不影响算番）：%r\n" % (exc,))
            self.stats = None
        self._httpd: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None
        self._handler_cls = None        # ★ v2.9.62：见 set_voice_set
        # ★ v2.9.35：大屏看板网页版的配置快照（配色/分档/描边/最近几手/上墙 IP）。
        #   桌面端改设置后重新传一份进来即可；Web 端只读，不回写。
        self.wall_cfg = dict(wall_cfg or {})

    # ---- 运行期改设置（★ v2.9.62）
    def set_voice_gap(self, gap) -> int:
        """改字与字之间的气口（毫秒），立刻对 `/voice.wav` 生效

        ★ 为什么必须专门开一个方法：`ApiServer.voice_gap` 只是启动参数的副本，
          真正拼音频的是 `Engine.voice_gap`。只改前者不改后者的话，桌面端把气口
          从 180 改成 0，手机端 `/voice.wav` 仍然吐 130796 字节（180ms 那版）——
          表现就是「Web 的气口跟电脑端设置的不一样」。
          （换语音包走 _set_voice_set 会重启服务，所以那条路一直是对的，只有气口漏了。）

        返回夹取后的实际值。服务没在跑也能调（下次启动照用新值）。
        """
        v = _gap_of(gap)
        self.voice_gap = v
        eng = getattr(self, "engine", None)
        if eng is not None:
            eng.voice_gap = v
        # /voice.wav 每次请求现拼，不需要重启服务
        return v

    def set_voice_set(self, name) -> str:
        """换语音包并立刻对 `/voice.wav` 与 `/api/readout` 生效（★ v2.9.62）

        换包会改变 `/audio/` 的默认目录，所以这里同时刷新 Engine 与 Handler 上
        那份 `voice_set` 快照（Handler 是 start() 时拷的类属性，改类属性即可）。
        """
        raw = str(name or "")
        self.voice_set = raw
        eng = getattr(self, "engine", None)
        if eng is not None:
            eng.voice_set = raw
        try:
            cls = getattr(self, "_handler_cls", None)
            if cls is not None:
                cls.voice_set = voice_set_of(resolve_voice_dir(raw, self.base_dir))
        except Exception:       # noqa: BLE001  只是页面下拉默认值，失败无妨
            pass
        return raw

    # ---- 生命周期
    @property
    def running(self) -> bool:
        return self._httpd is not None

    @property
    def port_actual(self) -> int:
        if self._httpd is None:
            return self.port
        try:
            return int(self._httpd.server_address[1])
        except Exception:                     # noqa: BLE001
            return self.port

    @property
    def url(self) -> str:
        host = "127.0.0.1" if self.host in ("0.0.0.0", "::") else self.host
        return "http://%s:%d" % (host, self.port_actual)

    def start(self) -> str:
        if self._httpd is not None:
            return self.url
        handler = type("_Handler", (Handler,),
                       {"engine": self.engine, "token": self.token,
                        "anon": self.anon, "show": self.show,
                        "speak_default": self.speak_default,
                        "stats": self.stats,
                        # ★ v2.9.35：大屏看板的配置**不复制**，改成实时回查所属服务实例 ——
                        #   否则桌面端改了配色，网页得等重启服务才生效（实测踩过）。
                        "wall_owner": self,
                        # ★ v2.9.3：页面「语音：」下拉的默认项（解析后的真实包名）
                        "voice_set": voice_set_of(
                            resolve_voice_dir(self.voice_set, self.base_dir))})
        self._handler_cls = handler          # ★ v2.9.62：运行期改设置时要刷它的类属性
        try:
            self._httpd = QuietHTTPServer((self.host, self.port), handler)
        except OSError as exc:
            raise ApiError("端口 %d 无法监听（%s）" % (self.port, exc))
        self._httpd.daemon_threads = True
        self._httpd.verbose = self.verbose
        self._thread = threading.Thread(target=self._httpd.serve_forever,
                                        name="mahjong-api", daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        httpd, self._httpd = self._httpd, None
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:                 # noqa: BLE001
                pass
            try:
                httpd.server_close()
            except Exception:                 # noqa: BLE001
                pass
        self._thread = None


def lan_ip() -> str:
    """尽力猜出局域网 IP（仅供提示用）"""
    import socket
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:                         # noqa: BLE001
        return "127.0.0.1"


def main(argv=None) -> int:
    # ★ v2.9.1：`--help` / 横幅里若有 GBK 编不出的字符（emoji 等），
    #   argparse 的 print_help 会直接抛 UnicodeEncodeError 把 `--help` 弄崩
    #   （真踩过：help 文案里一个 🔊 就让 `python mahjong_api.py --help` 报错）。
    #   这里尽量把 stdout 改成 UTF-8，和 mahjong_core.cli_main 一个做法；改不了就算了。
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                         # noqa: BLE001
        pass
    ap = argparse.ArgumentParser(description="%s · 本地 HTTP API" % APP_NAME)
    ap.add_argument("--host", default=DEFAULT_HOST,
                    help="监听地址，默认 %s（仅本机）；局域网请用 0.0.0.0" % DEFAULT_HOST)
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="端口，默认 %d" % DEFAULT_PORT)
    ap.add_argument("--token", default="", help="可选口令：请求头 X-Api-Token 或 ?token=")
    ap.add_argument("--anon", default=None,
                    help="免口令分组（逗号分隔）：web,debug,info,score,waits；"
                         "none = 全部要口令；默认 " + ",".join(ANON_DEFAULT))
    ap.add_argument("--show", default=None,
                    help="Web 页面上要显示的按钮（逗号分隔）：debug（接口自测页）、"
                         "token（换口令）；默认**两个都不显示**")
    ap.add_argument("--dir", default=None, metavar="目录",
                    help="算番器所在目录（找《%s》读番音频、规则表）；"
                         "默认＝本文件所在目录" % VOICE_DIR_NAME)
    ap.add_argument("--speak-default", default="1", choices=("0", "1"), dest="speak_default",
                    help="Web 页面上「读番」按钮默认开不开：1（默认）/ 0；"
                         "页面自己点过就以页面上的选择为准")
    ap.add_argument("--voice-set", "--set", default=None, metavar="语音包", dest="voice_set",
                    help="读番用《%s》下哪一套录音（目录名）；默认「%s」。可选：%s"
                         % (VOICE_DIR_NAME, VOICE_SET_DEFAULT,
                            "、".join(voice_set_label(n) for n in voice_set_names())
                            or "（没找到任何语音包）"))
    ap.add_argument("--voice-gap", "--gap", default=None, metavar="毫秒", dest="voice_gap",
                    help="字与字之间的气口（毫秒，%d~%d；0＝无气口，默认 %d）"
                         % (VOICE_GAP_MIN, VOICE_GAP_MAX, VOICE_GAP_DEFAULT))
    ap.add_argument("--verbose", action="store_true", help="打印访问日志")
    args = ap.parse_args(argv)
    if args.anon is None:
        anon = list(ANON_DEFAULT)
    elif str(args.anon).strip().lower() in ("", "none", "-"):
        anon = []
    else:
        anon = [k.strip() for k in str(args.anon).split(",") if k.strip()]
    if args.show is None:
        show = list(WEB_SHOW_DEFAULT)          # 默认：接口自测页 / 换口令 都不显示
    else:
        show = [k.strip() for k in str(args.show).split(",") if k.strip()]

    srv = ApiServer(args.host, args.port, args.token, verbose=args.verbose,
                    anon=anon, show=show, base_dir=args.dir,
                    speak_default=str(args.speak_default) != "0",
                    voice_set=args.voice_set, voice_gap=args.voice_gap)
    try:
        url = srv.start()
    except ApiError as exc:
        print("启动失败：%s" % exc.message)
        return 1
    print("%s · Web 版 / 本地 API 已启动" % APP_NAME)
    print("  Web 本机 : %s        （手机/电脑浏览器打开就能算番）" % url)
    if args.host == "0.0.0.0":
        tip = "http://%s:%d/" % (lan_ip(), srv.port_actual)
        if args.token:
            tip += "?token=" + args.token
        print("  手机/平板: %s   （同一 WiFi 直接打开）" % tip)
    if args.token:
        print("  口令      : %s（请求头 X-Api-Token: %s）" % (args.token, args.token))
        print("  免口令    : %s（改 --anon 可调）"
              % ("、".join(anon) if anon else "无（全部要口令）"))
    print("  页面按钮  : %s（--show debug,token 可显示接口自测页 / 换口令）"
          % ("、".join(show) if show else "都不显示（默认）"))
    vdir = srv.engine.voice_dir()
    print("  读番音频  : /api/readout?total=123 → %s（%s）"
          % (vdir or "没找到《%s》目录（用 --dir 指到程序目录）" % VOICE_DIR_NAME,
             "本机可出声" if VoicePlayer.available() else "本机不能出声（非 Windows）"))
    packs = voice_sets(args.dir)
    print("  语音包    : 当前「%s」（%d 段）；可选：%s（--voice-set 名字 可换，"
          "页面上的「语音：」下拉也能换）"
          % (voice_set_label(voice_set_of(vdir)), count_voice_clips(args.dir, args.voice_set),
             "、".join("%s(%d 段)" % (voice_set_label(str(s["name"])), s["clips"])
                       for s in packs) or "（没找到任何语音包）"))
    print("  自动读番  : 页面默认 %s（--speak-default 0 可关；页面自己点过就听页面的）"
          % ("开启" if srv.speak_default else "关闭"))
    print("  JSON 接口: %s/api/help     接口自测页: %s/debug     按 Ctrl+C 结束"
          % (url, url))
    try:
        while True:
            srv._thread.join(0.5)             # noqa: SLF001
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        srv.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

# -*- coding: utf-8 -*-
"""网页版「四区块配色」纯函数库（v2.9.49 新增）

**为什么单独一个模块**

网页版有四组按钮（模式 / 开关 / 风圈 / 风位），v2.9.49 起要让每块有自己的
底色，用来在视觉上把它们区分开。这套「区块底色」和看板那 241 套「牌色」
是两件事：

  - 牌色需要**同色相的深浅分档**，用来表达「谁的番数高」（名次渐层）
  - 区块色需要**四个能一眼分开的色相**，用来表达「这是四组不同的东西」

拿牌色直接取前 4 档当区块色会翻车 —— 实测「马卡龙」前 4 档最小 ΔE 只有
6.6、「暗黑」6.2、「莫兰迪」6.3，铺上去就是四块一模一样的颜色。所以这里
另建一套专门的区块色卡（12 套，每套四色都经过 ΔE ≥ 12 校验）。

**本模块只做纯计算，不 import PySide6、不碰文件、不碰网络**，
所以能被网页端（mahjong_api）、桌面设置页（mahjong_wall_config）共用，
也能被回归脚本直接断言。

对外接口：
    BLOCK_PALETTES      12 套色卡 {id: (名称, (c1,c2,c3,c4), 说明)}
    BLOCK_PALETTE_IDS   按显示顺序排好的 id 元组
    DEFAULT_BLOCK_PALETTE   默认配色 id（"macaron"）
    block_colors(pid)       取四色，找不到退回默认
    is_dark(hex)            单个颜色是否偏暗
    block_theme(pid)        算出一整套（含每块该用深字还是浅字）
    block_options()         给设置页下拉用的 [(id, 显示名), ...]
"""

from typing import Dict, List, Tuple

# 复用项目里已有的颜色工具（纯计算，无 Qt 依赖）
from mahjong_color_quality import hex_to_rgb

__all__ = [
    "BLOCK_PALETTES",
    "BLOCK_PALETTE_IDS",
    "DEFAULT_BLOCK_PALETTE",
    "BLOCK_KEYS",
    "BLOCK_LABELS",
    "block_colors",
    "block_options",
    "block_theme",
    "contrast_ratio",
    "is_dark",
    "luminance",
    "palette_note",
]

# ---------------------------------------------------------------------------
# 四块的身份（顺序即视觉顺序，与网页 DOM 一致）
# ---------------------------------------------------------------------------
# 每一块对应网页里的哪一组按钮。键名不要随意改：网页端用
# `--blk-<key>` 这套 CSS 变量名，改了要两边一起改。
BLOCK_KEYS: Tuple[str, ...] = ("mode", "opts", "rwind", "swind")

BLOCK_LABELS: Dict[str, str] = {
    "mode": "模式按钮（重置 / 立牌 / 吃 / 碰 / 明杠 / 暗杠）",
    "opts": "开关选项（自摸 / 和绝张 / 抢杠和 / 海底捞月）",
    "rwind": "风圈（东风圈 / 南风圈 / 西风圈 / 北风圈）",
    "swind": "风位（东风位 / 南风位 / 西风位 / 北风位）",
}


# ---------------------------------------------------------------------------
# 色卡表
# ---------------------------------------------------------------------------
# 生成方式：每套给定 4~5 个目标色相 + 统一的饱和度/明度，用「组合遍历挑
# 最小 ΔE 最大那一组」算出来，再逐个手调到观感协调。所以这些值不是随手写
# 的，是有据可依的；改任何一个都要重跑 _scaffold/_v49_block_color_check.py。
#
# (显示名, (色1, 色2, 色3, 色4), 说明)
BLOCK_PALETTES: Dict[str, Tuple[str, Tuple[str, str, str, str], str]] = {
    # ---- 柔色系（浅底深字，最像「马卡龙」的观感）----
    "macaron": (
        "马卡龙", ("#EBBCD0", "#BCEBD0", "#EBE2BC", "#D0BCEB"),
        "默认。粉 / 薄荷 / 鹅黄 / 浅紫，四色相柔色，最小 ΔE 17.7",
    ),
    "morandi": (
        "莫兰迪", ("#CBBAAE", "#AECBBD", "#AEB5CB", "#CBAECB"),
        "低饱和灰调，安静不抢眼，最小 ΔE 13.6",
    ),
    "dopamine": (
        "多巴胺", ("#E48BA1", "#E4CE8B", "#8BE4C6", "#B08BE4"),
        "高饱和活泼，四色拉得最开（ΔE 43.4）",
    ),
    "cream": (
        "奶油", ("#EEE6CD", "#CDEECD", "#CDE1EE", "#EECDDE"),
        "米黄 / 浅绿 / 浅蓝 / 浅粉，最柔和的一套，ΔE 15.5",
    ),
    "matcha": (
        "抹茶", ("#D2E4C8", "#C8E4DF", "#E4D9C8", "#DBC8E4"),
        "绿意为主，配一点点灰紫，ΔE 12.2",
    ),
    "sakura": (
        "樱花", ("#EAC8D3", "#EAD3C8", "#C8EAE4", "#DCC8EA"),
        "粉调为主，ΔE 12.3",
    ),
    "earth": (
        "大地", ("#DDCFBB", "#A8C89D", "#BB9D8B", "#D0B3C7"),
        "土黄 / 苔绿 / 陶土 / 灰紫，靠明度差区分（色相接近，ΔE 18.2）",
    ),
    "seasalt": (
        "海盐", ("#BED8E4", "#BEE4DB", "#BEC1E4", "#D8E4BE"),
        "清爽的蓝绿紫黄，ΔE 12.4",
    ),
    "aurora": (
        "极光", ("#B3E6D4", "#B3D0E6", "#C8B3E6", "#E6C8B3"),
        "青 / 蓝 / 紫 / 橙，清透，ΔE 23.7",
    ),
    "dusk": (
        "黄昏", ("#E8C7B0", "#E8B0BE", "#D1B0E8", "#B0C7E8"),
        "暖橙 / 玫红 / 淡紫 / 蓝，ΔE 21.4",
    ),
    # ---- 深色系（深底浅字，给喜欢暗色的人）----
    "deepsea": (
        "深海", ("#3B739B", "#2D7A7A", "#3B3B9B", "#9B633B"),
        "深蓝 / 深青 / 靛 / 棕，深色系，自动切白字，ΔE 26.6",
    ),
    "midnight": (
        "暗夜", ("#405377", "#654077", "#407777", "#775340"),
        "最深的一套，配深色主题很好，ΔE 23.9",
    ),
}

# 显示顺序：柔色系在前（默认偏好），深色系在后
BLOCK_PALETTE_IDS: Tuple[str, ...] = (
    "macaron", "morandi", "dopamine", "cream", "matcha", "sakura",
    "earth", "seasalt", "aurora", "dusk", "deepsea", "midnight",
)

DEFAULT_BLOCK_PALETTE = "macaron"

# 深色判断的阈值：WCAG 相对亮度低于它就认为「偏暗」，该用浅色文字。
#
# 为什么取 0.5：网页版按钮默认是白底 + 深灰字（#333）。区块底色偏暗时，
# 白底按钮会显得刺眼、且深灰字压在白底上还行、压在深底上就看不清边界。
# 0.5 这个位置刚好在「浅粉 0.757」「大地砖红 0.55」之下、「深海 0.267」
# 「暗夜 0.156」之上 —— 前两套保持原样式，后两套切白字半透明底。
# ★ v2.9.49 修订：原来用「亮度 < 0.5 算深色」，实测在高饱和中等亮度色上会判错 ——
#   多巴胺的 #E48BA1（亮度 0.375）会被判成深色配白字，而白字对比度只有 2.47，
#   深灰字反而有 5.12（可读性下限是 4.5）。所以判据改成「谁对比度高用谁」，
#   这个口径对所有颜色都对，不需要再调阈值。
DARK_LUMINANCE_THRESHOLD = 0.5       # 保留常量：文档与旧调用方还引用它


def _norm(hex_color: str) -> str:
    """把 #abc / #AABBCC / 带空格的写法统一成 #AABBCC（大写）。

    非法输入返回空串 —— 让上层走兜底，而不是抛异常把整个页面搞挂。
    """
    if not hex_color or not isinstance(hex_color, str):
        return ""
    s = hex_color.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6:
        return ""
    try:
        int(s, 16)
    except ValueError:
        return ""
    return "#" + s.upper()


def luminance(hex_color: str) -> float:
    """WCAG 相对亮度（0=全黑，1=全白）。与项目里 mahjong_color_quality 的口径一致。"""
    s = _norm(hex_color)
    if not s:
        return 0.0
    r, g, b = hex_to_rgb(s)

    def _ch(v: int) -> float:
        c = v / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * _ch(r) + 0.7152 * _ch(g) + 0.0722 * _ch(b)


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG 对比度（1.0 ~ 21.0）。用来验证「深字压在浅底上」够不够清楚。"""
    a, b = luminance(fg), luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def is_dark(hex_color: str) -> bool:
    """这个颜色该不该配白字（★ v2.9.49 修订判据）。

    不按亮度阈值判，而是直接比「白字对比度」与「深灰字对比度」谁高：
    亮度是直觉近似，在中等亮度的高饱和色上会翻车（#E48BA1 亮度 0.375 看着
    像深色，其实配深灰字才清楚）。比较对比度是把最终效果直接算出来，
    不需要为每套色卡调阈值。
    """
    c = _norm(hex_color)
    if not c:
        return False                     # 空/非法一律按浅色处理（配深字）
    return contrast_ratio("#FFFFFF", c) > contrast_ratio("#333333", c)


# 文字候选色，按「观感优先」排序：#333 是现在的正文色，#FFF 是深底配色。
# 这两个都不到 4.5 时才动用到下面两个更极端的（见 pick_text_color 的说明）。
TEXT_LIGHT_BG = "#333333"
TEXT_DARK_BG = "#FFFFFF"
TEXT_FALLBACK = ("#1F1F1F", "#000000")
TEXT_MIN_CONTRAST = 4.5


def pick_text_color(bg: str) -> str:
    """给某块底色挑一个「一定看得清」的文字色（★ v2.9.49 新增）。

    为什么不能只按深浅二选一：有些颜色（大地的砖红 #A58473、深海的青 #3B9B9B）
    落在中间地带 —— 白字对比度 3.3、#333 对比度 3.8，两头都不够。这时必须
    换成更极端的 #1F1F1F 或纯黑才清楚（实测 4.8 / 6.4）。
    所以顺序是：先比 #333 与 #FFF，够 4.5 就用那个（保住观感）；都不够再从
    #1F1F1F / #000000 里挑对比度高的。最后仍不到 4.5 也照用（不存在更优解）。
    """
    c = _norm(bg)
    if not c:
        return TEXT_LIGHT_BG
    a, b = contrast_ratio(TEXT_LIGHT_BG, c), contrast_ratio(TEXT_DARK_BG, c)
    if a >= TEXT_MIN_CONTRAST or b >= TEXT_MIN_CONTRAST:
        return TEXT_LIGHT_BG if a >= b else TEXT_DARK_BG
    best = max(TEXT_FALLBACK, key=lambda x: contrast_ratio(x, c))
    return best


def block_colors(palette_id: str) -> Tuple[str, str, str, str]:
    """取四色。找不到（或传空）就退回默认马卡龙。

    返回值一定是四个合法 #RRGGBB，绝不返回 None —— 网页端拿它直接拼 CSS
    变量，任何一环返回空都会让整块变透明，比配色不对更糟。
    """
    item = BLOCK_PALETTES.get(palette_id or "")
    if item is None:
        item = BLOCK_PALETTES[DEFAULT_BLOCK_PALETTE]
    colors = item[1]
    # 逐色兜底：万一有人手工改坏了色表里的某一位，只坏那一块而不是整页
    fallback = BLOCK_PALETTES[DEFAULT_BLOCK_PALETTE][1]
    out: List[str] = []
    for i in range(4):
        c = _norm(colors[i]) if i < len(colors) else ""
        out.append(c or fallback[i])
    return (out[0], out[1], out[2], out[3])


def palette_note(palette_id: str) -> str:
    """这套配色的说明（设置页里显示，告诉用户它长什么样）。"""
    item = BLOCK_PALETTES.get(palette_id or "")
    if item is None:
        item = BLOCK_PALETTES[DEFAULT_BLOCK_PALETTE]
    return item[2]


def block_options() -> List[Tuple[str, str]]:
    """给下拉框用的 [(id, 显示名), ...]，顺序即 BLOCK_PALETTE_IDS。"""
    out: List[Tuple[str, str]] = []
    for pid in BLOCK_PALETTE_IDS:
        item = BLOCK_PALETTES.get(pid)
        if item:
            out.append((pid, item[0]))
    return out


def block_theme(palette_id: str) -> dict:
    """算出一整套区块主题，网页端直接拿去用。

    返回：
        {
          "id": "macaron",                    # 实际生效的配色 id（兜底后）
          "colors": ("#EBBCD0", ...),         # 四色，顺序同 BLOCK_KEYS
          "dark":   (False, False, ...),      # 每块是否偏暗
          "text":   ("#333333", ...),         # 每块该用的文字色
          "chip":   ("#FFFFFF", ...),         # 每块里小方框（复选框/单选点）的底色
        }

    设计口径（这几条是为了「换任何配色都不会看不清楚」）：
      浅底 → 文字 #333333、小方框白底（与现在的观感一致）
      深底 → 文字 #FFFFFF、小方框半透明白（纯白会像贴了块膏药）
    """
    pid = palette_id if (palette_id or "") in BLOCK_PALETTES else DEFAULT_BLOCK_PALETTE
    colors = block_colors(pid)
    darks = tuple(is_dark(c) for c in colors)
    # ★ v2.9.49 修订：文字色不再「深底白字 / 浅底 #333」二选一，改成逐色挑
    #   对比度最高且够 4.5 的那个 —— 中间亮度的色（砖红、青）两头都不够，
    #   硬套二选一会出现 3.7 的可读性。
    texts = tuple(pick_text_color(c) for c in colors)
    # 小方框跟文字走：配白字就半透明白，配深字就实心白（否则深框套白字会糊）
    chips = tuple("rgba(255,255,255,.72)" if t == TEXT_DARK_BG else "#FFFFFF" for t in texts)
    return {
        "id": pid,
        "colors": colors,
        "dark": darks,
        "text": texts,
        "chip": chips,
    }

# -*- coding: utf-8 -*-
"""主程序「设置 → ⏱ 计时」页（★ v2.9.58）

为什么单独一个模块
    主程序 Mahjong_Calculator.py 已经 6000 行（项目规矩：单文件不超过 1000 行，
    它是个历史遗留的超大文件）。再往里塞两百行界面代码只会更难维护，
    所以这一页独立成文件，主程序那边只 addTab 一行。

为什么这一页存在
    用户原话（2026-12-05）：
        「上墙设置，计时 哪些可以移到设置里面吗？或者说在设置里面 增加这些，
          否则每次都要打开 大屏看板才能设置，很不友好」
    倒计时原来只能在「大屏看板底栏」上操作。可用户大部分时间待在主窗口，
    为了开一轮计时专门去开看板，确实别扭。所以这里给一份完整入口。

    看板底栏那排 **不删**（用户已确认要保留）—— 坐在看板前面时伸手就能点。

★ 两边怎么共用同一份状态（这是本文件最关键的设计）
    倒计时的**真值**有两处，取决于看板开没开：
      · 看板开着 → 真值在看板窗口内存里（`_cd_base_ms` + monotonic 锚点）。
        cfg 里的 `wall_cd_remain_ms` 只是它每 5 秒刷一次的落盘快照。
      · 看板没开 → cfg 就是唯一真值，这一页自己拿 monotonic 锚点推进。

    所以本页**不自己另算一套**：
      · 看板开着 → 读数问 `dlg.cd_remaining_now()`，操作转给
        `dlg.cd_start()` / `cd_pause()` / `cd_reset()` / `set_cd_minutes()`。
        绝不能按 cfg 算 —— 那会比看板慢最多 5 秒，用户看到两个数对不上。
      · 看板没开 → 走下面的 _local_* 一套，改完调用宿主 `_wall_cfg_changed()`
        落盘；等下次打开看板时，`resume_countdown()` 会按 saved_at 把时间接上。

    两者互斥：设置对话框是模态的，开着它就没法去点看板；而看板开着时
    设置对话框才可能被打开。所以不存在「两套同时跑」的窗口。

为什么用 CD_TICK_MS (=250ms) 刷新
    和看板的节拍一致。倒计时显示精确到秒，250ms 足够让秒变化看起来是准时的；
    归零闪红也靠这个节拍。刷新只改一个 QLabel 的文字，开销可以忽略。
"""
import os
import sys
import time
from typing import Dict, Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QGroupBox, QHBoxLayout, QLabel,
                               QPushButton, QSlider, QVBoxLayout, QWidget)

from mahjong_wall_core import (CD_FONT_SCALE_DEFAULT, CD_FONT_SCALE_MAX,
                               CD_FONT_SCALE_MIN, CD_MINUTES_ITEMS,
                               CD_STATE_DONE, CD_STATE_IDLE, CD_STATE_PAUSED,
                               CD_STATE_RUNNING, CD_TICK_MS, CD_COLOR_DONE,
                               CD_COLOR_RUN, countdown_next, fmt_countdown)

try:
    from mahjong_sound import find_sound_file, play_end_sound_async
    from mahjong_sound import last_result as sound_last
    SOUND_ERROR = ""
except Exception as _exc:           # noqa: BLE001  声音模块缺失不该让设置窗口起不来
    find_sound_file = None          # type: ignore[assignment]
    play_end_sound_async = None     # type: ignore[assignment]
    sound_last = {}
    SOUND_ERROR = repr(_exc)

STATE_NAMES = {
    CD_STATE_IDLE: "待开始",
    CD_STATE_RUNNING: "正在走",
    CD_STATE_PAUSED: "已暂停",
    CD_STATE_DONE: "已归零",
}


class CountdownSettingsPage(QWidget):
    """「⏱ 计时」页 —— 时长 / 开始 / 暂停 / 重置 / 大字读数 / 字号 / 提示音"""

    def __init__(self, win, parent=None):
        super().__init__(parent)
        self.win = win
        self._base_ms = 0           # 仅「看板没开」时用：本次 running 的起点剩余
        self._started_at = 0.0      # 同上：单调时钟锚点
        self._last_played = False   # 归零音的「只响一次」闸门
        self._keep = []             # 持有 QMediaPlayer，防被 GC 掐断声音
        self._building = True
        self._build()
        self._building = False
        self._sync_ui()

        # 250ms 刷新（只改文字，不查库、不重绘看板）
        self._timer = QTimer(self)
        self._timer.setInterval(CD_TICK_MS)
        self._timer.timeout.connect(self._on_tick)
        self._timer.start()

    # ============================================================ 界面
    def _title(self, text: str) -> QLabel:
        lbl = QLabel(text)
        f = lbl.font()
        f.setBold(True)
        lbl.setFont(f)
        lbl.setStyleSheet("color:#2f7ff4;")
        return lbl

    def _note(self, html: str) -> QLabel:
        lbl = QLabel(html)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color:#6b7684;")
        return lbl

    def _build(self) -> None:
        lay = QVBoxLayout(self)
        lay.setSpacing(8)
        lay.addWidget(self._title("倒计时（显示在看板标题「今日战绩」右边，格式 时:分:秒）"))

        # ---- 大字读数：整个设置窗口里最显眼的东西，一眼看到还剩多久
        self.lbl_big = QLabel("00:00:00")
        self.lbl_big.setAlignment(Qt.AlignCenter)
        f = self.lbl_big.font()
        f.setPointSize(34)
        f.setBold(True)
        self.lbl_big.setFont(f)
        self.lbl_big.setMinimumHeight(62)
        lay.addWidget(self.lbl_big)

        self.lbl_state = QLabel("")
        self.lbl_state.setAlignment(Qt.AlignCenter)
        self.lbl_state.setStyleSheet("color:#6b7684;")
        lay.addWidget(self.lbl_state)

        # ---- 操作区
        box_op = QGroupBox("计时操作")
        go = QVBoxLayout(box_op)
        go.setSpacing(8)

        row_dur = QHBoxLayout()
        row_dur.addWidget(QLabel("时长："))
        self.cmb_min = QComboBox()
        self.cmb_min.setToolTip(
            "选「关闭倒计时」就完全不显示；选 1/2/3 小时后再点「开始」。\n"
            "换时长会把计时归位到「待开始」，正在走的那一轮会作废 —— 这是有意的，"
            "免得「3 小时走到一半改成 1 小时」这种半截状态让剩余时间变得没意义。")
        for v, lab in CD_MINUTES_ITEMS:
            self.cmb_min.addItem(lab, v)
        row_dur.addWidget(self.cmb_min, 1)
        go.addLayout(row_dur)

        row_btn = QHBoxLayout()
        row_btn.setSpacing(6)
        self.btn_start = QPushButton("▶ 开始")
        self.btn_start.setToolTip("开始计时；暂停后点它接着走；归零后点它从头再来")
        self.btn_start.clicked.connect(self._on_start)
        row_btn.addWidget(self.btn_start)

        self.btn_pause = QPushButton("⏸ 暂停")
        self.btn_pause.setToolTip("暂停，剩余时间留着，点「开始」接着走")
        self.btn_pause.clicked.connect(self._on_pause)
        row_btn.addWidget(self.btn_pause)

        self.btn_reset = QPushButton("↺ 重置")
        self.btn_reset.setToolTip("回到满格「待开始」（归零后想再来一轮就点它）")
        self.btn_reset.clicked.connect(self._on_reset)
        row_btn.addWidget(self.btn_reset)
        row_btn.addStretch(1)
        go.addLayout(row_btn)

        self.cmb_min.currentIndexChanged.connect(self._on_minutes)
        lay.addWidget(box_op)

        lay.addWidget(self._note(
            "★ 这里改了，桌面大屏看板「立刻」跟着变；反过来在看板底栏上点，"
            "这里也会跟着变 —— 两边是同一份状态，不会各走一套。<br>"
            "看板没打开时也可以照常用这一页开计时，看板一打开就接着走。"))

        # ---- 字号
        box_fs = QGroupBox("倒计时字号")
        gf = QVBoxLayout(box_fs)
        gf.setSpacing(8)
        gf.addWidget(self._note(
            "倒计时和标题「今日战绩」是同一行，这里调它相对标题的大小。"
            "1.00 倍 = 和标题完全一样大（默认）。用的是倍数不是固定字号 —— "
            "窗口放大、换投影分辨率时两者一起缩放，比例不会跑掉。"))

        rf = QHBoxLayout()
        rf.setSpacing(8)
        rf.addWidget(QLabel("小"))
        self.sld_fs = QSlider(Qt.Horizontal)
        self.sld_fs.setRange(int(round(CD_FONT_SCALE_MIN * 100)),
                             int(round(CD_FONT_SCALE_MAX * 100)))
        self.sld_fs.setTickPosition(QSlider.TicksBelow)
        self.sld_fs.setTickInterval(10)
        self.sld_fs.valueChanged.connect(self._on_font_scale)
        rf.addWidget(self.sld_fs, 1)
        rf.addWidget(QLabel("大"))
        gf.addLayout(rf)

        self.lbl_fs = QLabel("")
        self.lbl_fs.setStyleSheet("color:#333;")
        gf.addWidget(self.lbl_fs)

        rf2 = QHBoxLayout()
        rf2.setSpacing(6)
        for text, val, tip in (
                ("和标题一样大（推荐）", 1.0, "默认值，倒计时与「今日战绩」等大"),
                ("小一档（旧观感）", 0.78, "v2.9.37~v2.9.44 的样子，比标题小一档"),
                ("大一档", 1.3, "远距离或投影偏小时用"),
                ("最大", 2.0, "倒计时会是标题两倍大，容易抢眼，慎用")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.clicked.connect(
                lambda _=False, v=val: self.sld_fs.setValue(int(round(v * 100))))
            rf2.addWidget(b)
        rf2.addStretch(1)
        gf.addLayout(rf2)
        lay.addWidget(box_fs)

        # ---- 提示音
        box_snd = QGroupBox("归零提示音")
        gs = QVBoxLayout(box_snd)
        gs.setSpacing(6)
        self.lbl_snd = QLabel("")
        self.lbl_snd.setWordWrap(True)
        gs.addWidget(self.lbl_snd)
        row_snd = QHBoxLayout()
        self.btn_snd = QPushButton("🔊 试听一次")
        self.btn_snd.setToolTip("按归零时的同一条路径播一遍，用来确认真能出声")
        self.btn_snd.clicked.connect(self._test_sound)
        row_snd.addWidget(self.btn_snd)
        btn_where = QPushButton("打开所在文件夹")
        btn_where.setToolTip("在资源管理器里定位提示音文件")
        btn_where.clicked.connect(self._open_sound_dir)
        row_snd.addWidget(btn_where)
        row_snd.addStretch(1)
        gs.addLayout(row_snd)
        lay.addWidget(box_snd)

        lay.addStretch(1)
        self._refresh_snd()

    # ============================================================ 取状态
    def _board(self):
        """看板窗口（还活着 **并且还显示着** 才返回，否则 None）

        两个坑都得防：
          · Qt 的 C++ 对象被销毁后再碰会抛 RuntimeError，所以每次试探，不缓存。
          · 「没抛错」不等于「开着」—— 用户点了关闭只是 hide，对象还活着，
            isVisible() 返回 False 但不抛错。只判前一条的话，看板关掉以后
            这里还会一直把操作转给一个看不见的窗口，设置页自己那套就永远
            不启动（实测：看板关掉后点开始没反应、归零也不触发）。
        """
        dlg = getattr(self.win, "_wall_dlg", None)
        if dlg is None:
            return None
        try:
            if not dlg.isVisible():
                return None
        except RuntimeError:            # 底层对象已销毁
            return None
        return dlg

    def _cfg(self) -> Dict:
        return self.win.wall_cfg if isinstance(self.win.wall_cfg, dict) else {}

    def _commit(self) -> None:
        """把我改过的 cfg 交给宿主：规整 + 立刻落盘 + 顺手推给跑着的 Web 服务"""
        try:
            self.win._wall_cfg_changed(dict(self._cfg()))    # noqa: SLF001
        except Exception:               # noqa: BLE001  落盘失败不该让设置窗口炸掉
            pass

    def _remain_ms(self) -> int:
        """此刻还剩多少毫秒（看板开着就问看板，否则用本页的锚点算）"""
        dlg = self._board()
        if dlg is not None:
            try:
                return int(dlg.cd_remaining_now())
            except Exception:           # noqa: BLE001
                pass
        st = str(self._cfg().get("wall_cd_state") or CD_STATE_IDLE)
        if st == CD_STATE_RUNNING and self._started_at:
            used = int(max(0.0, time.monotonic() - self._started_at) * 1000)
            return max(0, int(self._base_ms) - used)
        return max(0, int(self._cfg().get("wall_cd_remain_ms") or 0))

    # ============================================================ 操作
    def _on_minutes(self, _i: int = -1) -> None:
        if self._building:
            return
        mins = int(self.cmb_min.currentData() or 0)
        dlg = self._board()
        if dlg is not None:
            try:
                dlg.set_cd_minutes(mins)
                self._sync_ui()         # 转给看板后也要刷自己：按钮 enabled 会变
                return
            except Exception:           # noqa: BLE001  看板正在关 → 退回本地处理
                pass
        cfg = self._cfg()
        cfg["wall_cd_minutes"] = mins
        cfg["wall_cd_state"] = CD_STATE_IDLE
        cfg["wall_cd_remain_ms"] = mins * 60 * 1000
        cfg["wall_cd_saved_at"] = 0
        self._base_ms = 0
        self._started_at = 0.0
        self._last_played = False
        self._commit()
        self._sync_ui()

    def _on_start(self) -> None:
        dlg = self._board()
        if dlg is not None:
            try:
                dlg.cd_start()
                self._sync_ui()         # ★ 必须刷：转给看板后本页按钮状态也要跟着变
                return
            except Exception:           # noqa: BLE001
                pass
        cfg = self._cfg()
        r = countdown_next(cfg)
        cfg["wall_cd_state"] = r["state"]
        cfg["wall_cd_remain_ms"] = int(r["remain_ms"])
        cfg["wall_cd_saved_at"] = int(time.time())
        self._last_played = False
        if r["state"] == CD_STATE_RUNNING:
            self._base_ms = int(r["remain_ms"])
            self._started_at = time.monotonic()
        else:
            self._base_ms = 0
            self._started_at = 0.0
        self._commit()
        self._sync_ui()

    def _on_pause(self) -> None:
        dlg = self._board()
        if dlg is not None:
            try:
                dlg.cd_pause()
                self._sync_ui()
                return
            except Exception:           # noqa: BLE001
                pass
        cfg = self._cfg()
        if str(cfg.get("wall_cd_state")) != CD_STATE_RUNNING:
            return
        remain = self._remain_ms()
        cfg["wall_cd_state"] = CD_STATE_PAUSED
        cfg["wall_cd_remain_ms"] = remain
        cfg["wall_cd_saved_at"] = int(time.time())
        self._base_ms = 0
        self._started_at = 0.0
        self._commit()
        self._sync_ui()

    def _on_reset(self) -> None:
        dlg = self._board()
        if dlg is not None:
            try:
                dlg.cd_reset()
                self._sync_ui()
                return
            except Exception:           # noqa: BLE001
                pass
        cfg = self._cfg()
        cfg["wall_cd_state"] = CD_STATE_IDLE
        cfg["wall_cd_remain_ms"] = int(cfg.get("wall_cd_minutes") or 0) * 60 * 1000
        cfg["wall_cd_saved_at"] = 0
        self._base_ms = 0
        self._started_at = 0.0
        self._last_played = False
        self._commit()
        self._sync_ui()

    def _on_font_scale(self, val: int) -> None:
        if self._building:
            return
        scale = max(CD_FONT_SCALE_MIN, min(CD_FONT_SCALE_MAX, val / 100.0))
        dlg = self._board()
        if dlg is not None:
            try:
                dlg.set_cd_font_scale(scale)
                self._refresh_fs_label(scale)
                return
            except Exception:           # noqa: BLE001
                pass
        self._cfg()["wall_cd_font_scale"] = scale
        self._commit()
        self._refresh_fs_label(scale)

    # ============================================================ 刷新
    def _on_tick(self) -> None:
        """250ms 节拍：推进本地计时（看板没开时才有活干）+ 刷新读数"""
        dlg = self._board()
        if dlg is None:
            cfg = self._cfg()
            if str(cfg.get("wall_cd_state")) == CD_STATE_RUNNING and self._started_at:
                remain = self._remain_ms()
                if remain <= 0:
                    cfg["wall_cd_state"] = CD_STATE_DONE
                    cfg["wall_cd_remain_ms"] = 0
                    self._started_at = 0.0
                    self._base_ms = 0
                    self._commit()
                    self._play_end()
                else:
                    cfg["wall_cd_remain_ms"] = remain     # 落盘快照，5 秒才真写一次
                    saved = int(cfg.get("_cd_last_save") or 0)
                    if int(time.time()) - saved >= 5:
                        cfg["_cd_last_save"] = int(time.time())
                        cfg["wall_cd_saved_at"] = int(time.time())
                        self._commit()
        self._sync_ui()

    def _sync_ui(self) -> None:
        """把此刻状态灌到控件上（不触发信号回环）"""
        dlg = self._board()
        if dlg is not None:
            try:
                snap = dlg.cd_snapshot()
            except Exception:           # noqa: BLE001
                snap = None
        else:
            snap = None
        if snap is None:
            cfg = self._cfg()
            snap = {
                "minutes": int(cfg.get("wall_cd_minutes") or 0),
                "state": str(cfg.get("wall_cd_state") or CD_STATE_IDLE),
                "remain_ms": self._remain_ms(),
                "font_scale": float(cfg.get("wall_cd_font_scale",
                                            CD_FONT_SCALE_DEFAULT)),
            }

        mins = int(snap["minutes"])
        st = str(snap["state"])
        remain = int(snap["remain_ms"])
        on = mins > 0

        pos = self.cmb_min.findData(mins)
        if pos >= 0 and pos != self.cmb_min.currentIndex():
            self.cmb_min.blockSignals(True)
            try:
                self.cmb_min.setCurrentIndex(pos)
            finally:
                self.cmb_min.blockSignals(False)

        self.lbl_big.setText(fmt_countdown(remain) if on else "--:--:--")
        if not on:
            self.lbl_big.setStyleSheet("color:#aab3bd;")
            self.lbl_state.setText("关闭中 —— 选一个时长，看板标题「今日战绩」右边才会出现倒计时")
        else:
            color = CD_COLOR_DONE if st == CD_STATE_DONE else CD_COLOR_RUN
            self.lbl_big.setStyleSheet("color:%s;" % color)
            extra = ""
            if st == CD_STATE_RUNNING:
                extra = "，%d 小时那一轮" % (mins // 60)
            self.lbl_state.setText("状态：%s%s" % (STATE_NAMES.get(st, st), extra))

        self.btn_start.setEnabled(on and st in (CD_STATE_IDLE, CD_STATE_PAUSED,
                                                CD_STATE_DONE))
        self.btn_start.setText("▶ 继续" if st == CD_STATE_PAUSED
                               else ("↻ 重来" if st == CD_STATE_DONE else "▶ 开始"))
        self.btn_pause.setEnabled(on and st == CD_STATE_RUNNING)
        self.btn_reset.setEnabled(on and st != CD_STATE_IDLE)

        want = int(round(float(snap["font_scale"]) * 100))
        if want != self.sld_fs.value():
            self.sld_fs.blockSignals(True)
            try:
                self.sld_fs.setValue(want)
            finally:
                self.sld_fs.blockSignals(False)
        self._refresh_fs_label(float(snap["font_scale"]))

    def _refresh_fs_label(self, v: float) -> None:
        if abs(v - 1.0) < 0.005:
            tail = "（和标题一样大）"
        elif v < 1.0:
            tail = "（比标题小）"
        else:
            tail = "（比标题大）"
        self.lbl_fs.setText("当前：%.2f 倍%s" % (v, tail))

    def _refresh_snd(self) -> None:
        if SOUND_ERROR or find_sound_file is None:
            self.lbl_snd.setText("声音模块 mahjong_sound.py 没能加载：%s" % SOUND_ERROR)
            self.lbl_snd.setStyleSheet("color:#c00;")
            self.btn_snd.setEnabled(False)
            return
        try:
            p = find_sound_file()
        except Exception as exc:        # noqa: BLE001
            self.lbl_snd.setText("查不到提示音：%s" % exc)
            self.lbl_snd.setStyleSheet("color:#c00;")
            return
        if not p:
            self.lbl_snd.setText(
                "状态：<b>程序目录里没有 timer_end.mp3 / .wav</b> —— 归零时不会有声音。"
                "放一个进去就有了，不影响倒计时本身。")
            self.lbl_snd.setStyleSheet("color:#a35200;")
            return
        r = sound_last or {}
        try:
            kb = os.path.getsize(p) / 1024.0
        except Exception:               # noqa: BLE001
            kb = 0.0
        if r.get("ok"):
            self.lbl_snd.setText("文件：%s（%.0f KB）<br>上次试听：<b>成功</b>，引擎 %s"
                                 % (os.path.basename(p), kb, r.get("engine") or "?"))
            self.lbl_snd.setStyleSheet("color:#1a7f37;")
        elif r.get("error"):
            self.lbl_snd.setText("文件：%s<br>上次试听：<span style='color:#c00'>"
                                 "<b>失败</b></span> —— %s"
                                 % (os.path.basename(p), r["error"]))
            self.lbl_snd.setStyleSheet("color:#333;")
        else:
            self.lbl_snd.setText("文件：%s（%.0f KB）<br>还没试听过，点「试听一次」确认能出声。"
                                 % (os.path.basename(p), kb))
            self.lbl_snd.setStyleSheet("color:#333;")

    # ============================================================ 提示音
    def _test_sound(self) -> None:
        """走和归零同一条路径播一次；900ms 后回读结果（异步版，别卡界面）"""
        if play_end_sound_async is None:
            return
        self.lbl_snd.setText("正在试听…")
        self.lbl_snd.setStyleSheet("color:#666;")
        try:
            play_end_sound_async(keep=self._keep)
        except Exception as exc:        # noqa: BLE001
            self.lbl_snd.setText("试听出错：%s" % exc)
            self.lbl_snd.setStyleSheet("color:#c00;")
            return
        QTimer.singleShot(900, self._refresh_snd)

    def _play_end(self) -> None:
        """本地模式归零时响一声（只响一次，闸门与看板同语义）"""
        if self._last_played:
            return
        self._last_played = True
        if play_end_sound_async is None:
            return
        try:
            play_end_sound_async(keep=self._keep)
        except Exception:               # noqa: BLE001  放音失败绝不能影响计时
            pass

    def _open_sound_dir(self) -> None:
        p = find_sound_file() if find_sound_file else None
        target = os.path.dirname(p) if p else os.path.dirname(
            os.path.abspath(__file__))
        try:
            import subprocess
            if p and sys.platform.startswith("win"):
                subprocess.Popen(["explorer", "/select,", os.path.normpath(p)])
            elif sys.platform.startswith("win"):
                subprocess.Popen(["explorer", os.path.normpath(target)])
        except Exception:               # noqa: BLE001
            pass

    # ============================================================ 收尾
    def finalize(self) -> None:
        """设置窗口关掉时调用：把「此刻还剩多少」定死落盘

        不做这一步的后果与看板 closeEvent 完全一样 —— 内存里那个 monotonic
        锚点一丢，下次打开就不知道已经走过多久了（会从上次落盘的快照重新算）。
        """
        try:
            self._timer.stop()
        except Exception:               # noqa: BLE001
            pass
        if self._board() is not None:
            return                      # 看板自己会管；这时 cfg 归看板所有
        cfg = self._cfg()
        if str(cfg.get("wall_cd_state")) == CD_STATE_RUNNING:
            cfg["wall_cd_remain_ms"] = self._remain_ms()
            cfg["wall_cd_saved_at"] = int(time.time())
            self._commit()

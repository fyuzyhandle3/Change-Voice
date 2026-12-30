"""Главное окно VoxShift."""
import ctypes
import json
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QFileDialog, QGridLayout, QHBoxLayout,
                               QInputDialog, QLabel, QMenu, QMessageBox, QPushButton, QScrollArea, QSlider,
                               QStackedWidget, QVBoxLayout, QWidget)

from . import engine as eng
from .dsp import SR
from .hotkeys import HOTKEYS, HotkeyThread
from .presets import DEFAULT_PARAMS, PRESETS
from .styles import QSS
from .widgets import (Card, LevelMeter, ParamSlider, PowerButton, PresetCard, Toggle, Waveform, app_icon_pixmap,
                      muted, title_label)

APP_DIR = Path(__file__).resolve().parent.parent
SETTINGS = APP_DIR / "settings.json"
SOUNDS_DIR = APP_DIR / "sounds"
REC_DIR = APP_DIR / "recordings"
NO_DEVICE = "— не выбрано —"
TITLE = "VoxShift — смена голоса"

EFFECTS = [
    ("🤖  Робот", "Металлический звон в голосе",
     [("robot", "Сила", 0, 1, "%"), ("robot_freq", "Частота", 20, 400, "Гц")]),
    ("〰️  Вибрато", "Голос дрожит и плавает",
     [("vibrato", "Глубина", 0, 1, "%"), ("vibrato_rate", "Скорость", 0.5, 12, "Гц")]),
    ("👥  Хорус", "Будто говорят несколько человек", [("chorus", "Сила", 0, 1, "%")]),
    ("🔥  Хрип", "Перегруз и рычание", [("distortion", "Сила", 0, 1, "%")]),
    ("👾  8-бит", "Ретро-цифровой звук", [("bitcrush", "Сила", 0, 1, "%")]),
    ("📻  Рация", "Узкий звук как из динамика", [("radio", "Сила", 0, 1, "%")]),
    ("🎚️  Эквалайзер", "Бас и высокие частоты",
     [("bass", "Бас", -12, 12, "дБ"), ("treble", "Верха", -12, 12, "дБ")]),
    ("🔁  Эхо", "Повторы голоса",
     [("echo", "Громкость", 0, 1, "%"), ("echo_time", "Задержка", 60, 800, "мс"), ("echo_fb", "Повторы", 0, 0.85, "%")]),
    ("🏛️  Реверберация", "Звук большого помещения",
     [("reverb", "Сила", 0, 1, "%"), ("reverb_size", "Размер зала", 0, 1, "%")]),
]

PITCH_CHIPS = [("Бас", -10), ("Ниже", -5), ("Норма", 0), ("Выше", 5), ("Писк", 10)]


def synth_sounds():
    """Встроенные звуки — сгенерированы кодом, файлы не нужны."""
    t = np.arange(int(SR * 1.0)) / SR
    beep = 0.6 * np.sin(2 * np.pi * 1000 * t) * np.minimum(1, np.minimum(t, 1 - t) * 200)
    t2 = np.arange(int(SR * 2.4)) / SR
    f = 700 + 400 * np.sin(2 * np.pi * 1.2 * t2)
    siren = 0.5 * np.sin(2 * np.pi * np.cumsum(f) / SR) * np.minimum(1, (2.4 - t2) * 5)
    t3 = np.arange(int(SR * 1.3)) / SR
    saw = sum(((t3 * fr) % 1.0) * 2 - 1 for fr in (311, 392, 466))
    horn = 0.25 * saw * np.minimum(1, t3 * 40) * np.minimum(1, (1.3 - t3) * 6)
    t4 = np.arange(int(SR * 1.6)) / SR
    drum = 0.7 * np.random.default_rng(1).standard_normal(len(t4)) * (np.sin(2 * np.pi * 14 * t4) > 0) \
        * np.exp(-((t4 % (1 / 14)) * 60)) * np.minimum(1, (1.6 - t4) * 4)
    t5 = np.arange(int(SR * 1.2)) / SR
    u = np.clip((t5 % 0.3) / 0.22, 0, 1)  # 4 писка по 0.22 с с паузами
    f5 = 2800 + 3000 * np.sin(np.pi * u) + 500 * np.sin(2 * np.pi * 35 * t5)
    dolphin = 0.5 * np.sin(2 * np.pi * np.cumsum(f5) / SR) * np.sin(np.pi * u) ** 0.5
    return [("🔇", "Пип (цензура)", beep), ("🐬", "Дельфин (цензура)", dolphin), ("🚨", "Сирена", siren),
            ("📯", "Горн", horn), ("🥁", "Дробь", drum)]


class HotkeyBridge(QObject):
    fired = Signal(int)


def dark_titlebar(widget):
    try:
        hwnd = int(widget.winId())
        dwm = ctypes.windll.dwmapi
        dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(1)), 4)
        dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(ctypes.c_int(0x001A120F)), 4)  # цвет заголовка #0f121a
    except Exception:  # noqa: BLE001 — не Windows 11, не страшно
        pass


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle(TITLE)
        self.setWindowIcon(QIcon(app_icon_pixmap()))
        self.resize(1180, 760)
        self.setMinimumSize(980, 640)

        self.settings = self.load_settings()
        self.engine = eng.AudioEngine()
        self.engine.set_params(self.settings["params"])
        self.engine.set_param("gate_db", self.settings["gate_db"])
        self.engine.in_gain = eng.gain_from_db(self.settings["in_db"])
        self.engine.out_gain = eng.gain_from_db(self.settings["out_db"])
        self.engine.sound_volume = self.settings["sound_volume"]
        self.engine.enabled = self.settings["enabled"]
        self.engine.monitor = self.settings["monitor"]
        self.sound_cache = {}
        self.builtin_sounds = synth_sounds()
        self.current_preset = self.settings["preset"]
        self.rec_started = None
        self.held = {}       # номер звука -> играющий звук
        self.held_keys = {}  # номер звука -> клавиша, которой его запустили
        self.pad_grids = {}
        self.vol_sliders = []
        self.track = None  # текущий трек Soundpad: [данные, позиция, loop]

        self.build()
        self.sync_controls()
        self.restart_audio()

        self.bridge = HotkeyBridge()
        self.bridge.fired.connect(self.on_hotkey)
        self.hotkeys = HotkeyThread(self.bridge.fired.emit)
        self.hotkeys.start()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)

    # ================= настройки =================
    def load_settings(self):
        s = {"input": None, "output": None, "monitor_dev": None, "monitor": False, "gate_db": -80.0,
             "in_db": 0.0, "out_db": 0.0, "sound_volume": 0.8, "params": {}, "preset": "Обычный",
             "user_presets": [], "sounds": [], "soundpad": [], "enabled": True}
        try:
            s.update(json.loads(SETTINGS.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            pass
        return s

    def save_settings(self):
        p = self.engine.params
        self.settings["params"] = {k: p[k] for k in DEFAULT_PARAMS}
        self.settings["enabled"] = self.engine.enabled
        self.settings["monitor"] = self.engine.monitor
        self.settings["preset"] = self.current_preset
        # через временный файл: обрыв посреди записи не сотрёт пресеты и звуки
        tmp = SETTINGS.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SETTINGS)

    # ================= интерфейс =================
    def build(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self.build_sidebar())

        content = QVBoxLayout()
        content.setContentsMargins(28, 22, 28, 22)
        content.setSpacing(18)
        content.addLayout(self.build_header())
        self.pages = QStackedWidget()
        for page in (self.page_voice(), self.page_effects(), self.page_sounds("sounds"), self.page_sounds("soundpad"),
                     self.page_settings()):
            self.pages.addWidget(page)
        content.addWidget(self.pages, 1)
        root.addLayout(content, 1)
        self.nav_buttons[0].setChecked(True)
        self.set_page(0)

    def build_sidebar(self):
        side = QWidget()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        lay = QVBoxLayout(side)
        lay.setContentsMargins(18, 24, 18, 22)
        lay.setSpacing(6)

        logo = QHBoxLayout()
        icon = QLabel()
        icon.setPixmap(app_icon_pixmap(36))
        logo.addWidget(icon)
        name = QLabel("VoxShift")
        name.setObjectName("logo")
        logo.addWidget(name)
        logo.addStretch()
        lay.addLayout(logo)
        lay.addSpacing(24)

        self.nav_buttons = []
        group = QButtonGroup(self)
        for i, text in enumerate(["🎙️   Голос", "🎛️   Эффекты", "🔊   Саундборд", "🎵   Soundpad", "⚙️   Настройки"]):
            b = QPushButton(text)
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, i=i: self.set_page(i))
            group.addButton(b)
            lay.addWidget(b)
            self.nav_buttons.append(b)
        lay.addStretch()

        self.power = PowerButton(self.engine)
        self.power.setChecked(self.engine.enabled)
        self.power.toggled.connect(self.set_enabled)
        lay.addWidget(self.power, 0, Qt.AlignHCenter)
        self.power_label = QLabel()
        self.power_label.setAlignment(Qt.AlignCenter)
        self.power_label.setStyleSheet("font-weight:700; font-size:14px;")
        lay.addWidget(self.power_label)
        hint = muted("Ctrl+Alt+V", 11)
        hint.setAlignment(Qt.AlignCenter)
        lay.addWidget(hint)
        lay.addSpacing(18)

        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setStyleSheet("font-size:11px; color:#8a93a6;")
        lay.addWidget(self.status)
        return side

    def build_header(self):
        h = QHBoxLayout()
        col = QVBoxLayout()
        col.setSpacing(2)
        self.page_title = title_label("", 26)
        self.page_sub = muted("", 13)
        col.addWidget(self.page_title)
        col.addWidget(self.page_sub)
        h.addLayout(col, 1)

        meters = QVBoxLayout()
        meters.setSpacing(0)
        self.meter_in = LevelMeter("МИК")
        self.meter_out = LevelMeter("ВЫХ")
        meters.addWidget(self.meter_in)
        meters.addWidget(self.meter_out)
        h.addLayout(meters)
        h.addSpacing(10)

        self.mute_btn = self.pill("🎤  Микрофон", self.set_muted, "Выключить микрофон (Ctrl+Alt+N)")
        self.mute_btn.setObjectName("pillDanger")
        self.mon_btn = self.pill("🎧  Слышать себя", self.set_monitor, "Слушать изменённый голос в наушниках")
        self.rec_btn = self.pill("⏺  Запись", self.toggle_record, "Записать изменённый голос в WAV")
        for b in (self.mute_btn, self.mon_btn, self.rec_btn):
            h.addWidget(b)
        return h

    def pill(self, text, slot, tip):
        b = QPushButton(text)
        b.setObjectName("pill")
        b.setCheckable(True)
        b.setCursor(Qt.PointingHandCursor)
        b.setToolTip(tip)
        b.toggled.connect(slot)
        return b

    def set_page(self, i):
        titles = [("Голос", "Выберите образ или подвиньте высоту голоса"),
                  ("Эффекты", "Тонкая настройка — смешивайте эффекты как хотите"),
                  ("Саундборд", "Звуки прямо в звонок. Горячие клавиши Ctrl+Alt+1…9"),
                  ("Soundpad", "Нажали — звук играет до конца. Для треков и длинных звуков"),
                  ("Настройки", "Микрофон, вывод в Discord / Telegram, горячие клавиши")]
        self.pages.setCurrentIndex(i)
        self.nav_buttons[i].setChecked(True)
        self.page_title.setText(titles[i][0])
        self.page_sub.setText(titles[i][1])

    @staticmethod
    def scroll(widget):
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setWidget(widget)
        sa.setFrameShape(QScrollArea.NoFrame)
        return sa

    # ---------- Голос ----------
    def page_voice(self):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(16)

        self.cable_banner = Card()
        self.cable_banner.setObjectName("banner")
        bl = QHBoxLayout(self.cable_banner)
        bl.setContentsMargins(18, 12, 12, 12)
        bl.addWidget(QLabel("⚠️"))
        bl.addWidget(muted("Не найден виртуальный кабель VB-Cable — без него Discord и Telegram не услышат "
                           "изменённый голос. Установка занимает минуту.", 12), 1)
        b = QPushButton("Как подключить")
        b.setObjectName("primary")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: self.set_page(4))
        bl.addWidget(b)
        lay.addWidget(self.cable_banner)

        top = QHBoxLayout()
        top.setSpacing(16)
        wave = Card()
        wl = QVBoxLayout(wave)
        wl.setContentsMargins(18, 14, 18, 10)
        wl.addWidget(muted("ЖИВОЙ СИГНАЛ", 11))
        self.wave = Waveform(self.engine)
        wl.addWidget(self.wave, 1)
        top.addWidget(wave, 3)

        pitch = Card()
        pl = QVBoxLayout(pitch)
        pl.setContentsMargins(20, 14, 20, 16)
        row = QHBoxLayout()
        row.addWidget(muted("ВЫСОТА ГОЛОСА", 11))
        row.addStretch()
        pl.addLayout(row)
        self.pitch_value = QLabel()
        self.pitch_value.setObjectName("bigValue")
        pl.addWidget(self.pitch_value)
        self.pitch_slider = ParamSlider("pitch", "", -12, 12, "")
        self.pitch_slider.val.hide()
        self.pitch_slider.changed.connect(self.on_param)
        pl.addWidget(self.pitch_slider)
        chips = QHBoxLayout()
        chips.setSpacing(6)
        for text, v in PITCH_CHIPS:
            c = QPushButton(text)
            c.setObjectName("chip")
            c.setCursor(Qt.PointingHandCursor)
            c.clicked.connect(lambda _=False, v=v: self.on_param("pitch", v, sync=True))
            chips.addWidget(c)
        pl.addLayout(chips)
        top.addWidget(pitch, 2)
        lay.addLayout(top)

        head = QHBoxLayout()
        head.addWidget(title_label("Образы", 17))
        head.addStretch()
        self.preset_state = muted("", 12)
        head.addWidget(self.preset_state)
        lay.addLayout(head)

        self.preset_host = QWidget()
        self.preset_grid = QGridLayout(self.preset_host)
        self.preset_grid.setContentsMargins(0, 0, 0, 0)
        self.preset_grid.setSpacing(12)
        lay.addWidget(self.scroll(self.preset_host), 1)
        self.build_presets()
        return page

    def all_presets(self):
        user = [(u["name"], "⭐", "Мой пресет · ПКМ — удалить", u["values"]) for u in self.settings["user_presets"]]
        return PRESETS + user

    def build_presets(self):
        while self.preset_grid.count():
            self.preset_grid.takeAt(0).widget().deleteLater()
        self.preset_cards = {}
        for i, (name, emoji, desc, values) in enumerate(self.all_presets()):
            card = PresetCard(name, emoji, desc)
            card.clicked.connect(lambda n=name: self.apply_preset(n))
            card.right_clicked.connect(lambda n=name: self.delete_user_preset(n))
            self.preset_grid.addWidget(card, i // 4, i % 4)
            self.preset_cards[name] = card
        self.preset_grid.setRowStretch(self.preset_grid.rowCount(), 1)
        self.highlight_preset()

    def highlight_preset(self, modified=False):
        for n, c in self.preset_cards.items():
            c.set_selected(n == self.current_preset)
        if hasattr(self, "preset_state"):
            self.preset_state.setText(f"Сейчас: {self.current_preset}" + (" (изменён)" if modified else ""))

    def apply_preset(self, name):
        for n, _, _, values in self.all_presets():
            if n == name:
                self.engine.set_params({**DEFAULT_PARAMS, **values})
                self.current_preset = name
                self.sync_controls()
                self.highlight_preset()
                self.save_settings()
                return

    def step_preset(self, d):
        names = [p[0] for p in self.all_presets()]
        i = names.index(self.current_preset) if self.current_preset in names else 0
        self.apply_preset(names[(i + d) % len(names)])
        self.toast(f"Пресет: {self.current_preset}")

    def delete_user_preset(self, name):
        if not any(u["name"] == name for u in self.settings["user_presets"]):
            return
        if QMessageBox.question(self, "Удалить пресет", f"Удалить пресет «{name}»?") == QMessageBox.Yes:
            self.settings["user_presets"] = [u for u in self.settings["user_presets"] if u["name"] != name]
            self.save_settings()
            self.build_presets()

    # ---------- Эффекты ----------
    def page_effects(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        bar.addStretch()
        reset = QPushButton("↺  Сбросить всё")
        reset.setObjectName("btn")
        reset.clicked.connect(lambda: self.apply_preset("Обычный"))
        save = QPushButton("⭐  Сохранить как пресет")
        save.setObjectName("primary")
        save.clicked.connect(self.save_user_preset)
        for b in (reset, save):
            b.setCursor(Qt.PointingHandCursor)
            bar.addWidget(b)
        outer.addLayout(bar)

        host = QWidget()
        grid = QGridLayout(host)
        grid.setContentsMargins(0, 4, 8, 0)
        grid.setSpacing(14)
        self.sliders = {"pitch": [self.pitch_slider]}
        for i, (title, desc, params) in enumerate(EFFECTS):
            card = Card()
            cl = QVBoxLayout(card)
            cl.setContentsMargins(20, 16, 20, 18)
            cl.setSpacing(10)
            cl.addWidget(title_label(title, 15))
            cl.addWidget(muted(desc, 12))
            for key, label, lo, hi, unit in params:
                s = ParamSlider(key, label, lo, hi, unit)
                s.changed.connect(self.on_param)
                self.sliders.setdefault(key, []).append(s)
                cl.addWidget(s)
            cl.addStretch()
            grid.addWidget(card, i // 3, i % 3)
        grid.setRowStretch(grid.rowCount(), 1)
        outer.addWidget(self.scroll(host), 1)
        return page

    def save_user_preset(self):
        name, ok = QInputDialog.getText(self, "Новый пресет", "Название пресета:")
        name = name.strip()
        if not ok or not name:
            return
        p = self.engine.params
        values = {k: p[k] for k in DEFAULT_PARAMS if p[k] != DEFAULT_PARAMS[k]}
        self.settings["user_presets"] = [u for u in self.settings["user_presets"] if u["name"] != name]
        self.settings["user_presets"].append({"name": name, "values": values})
        self.current_preset = name
        self.save_settings()
        self.build_presets()
        self.toast(f"Пресет «{name}» сохранён")

    def on_param(self, key, value, sync=False):
        self.engine.set_param(key, value)
        if key in ("gate_db",):
            self.settings["gate_db"] = value
        else:
            self.highlight_preset(modified=True)
        if key == "pitch" or sync:
            self.sync_controls()
        self.save_later()

    def sync_controls(self):
        p = self.engine.params
        for key, sliders in self.sliders.items():
            for s in sliders:
                s.set_value(p[key])
        v = p["pitch"]
        self.pitch_value.setText("Без изменений" if abs(v) < 0.05 else f"{v:+.1f} полутона")
        self.pitch_slider.set_value(v)

    # ---------- Саундборд (держать) и Soundpad (один клик — до конца) ----------
    def page_sounds(self, kind):
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        bar = QHBoxLayout()
        add = QPushButton("＋  Добавить звуки")
        add.setObjectName("primary")
        add.clicked.connect(lambda: self.add_sounds(kind))
        stop = QPushButton("⏹  Остановить всё")
        stop.setObjectName("btn")
        stop.clicked.connect(self.engine.stop_sounds)
        for b in (add, stop):
            b.setCursor(Qt.PointingHandCursor)
            bar.addWidget(b)
        bar.addStretch()
        bar.addWidget(muted("Громкость звуков", 12))
        vol = ParamSlider("sound_volume", "", 0, 1, "%")
        vol.setFixedWidth(220)
        vol.set_value(self.engine.sound_volume)
        vol.changed.connect(self.set_sound_volume)
        self.vol_sliders.append(vol)
        bar.addWidget(vol)
        lay.addLayout(bar)
        if kind == "soundpad":
            lay.addWidget(self.build_player())

        host = QWidget()
        self.pad_grids[kind] = QGridLayout(host)
        self.pad_grids[kind].setContentsMargins(0, 0, 8, 0)
        self.pad_grids[kind].setSpacing(12)
        lay.addWidget(self.scroll(host), 1)
        how = ("Звук играет, пока держите кнопку или клавишу. Звук с «цензура» в названии глушит ваш голос."
               if kind == "sounds" else "Нажали — звук играет до конца. Подходит для треков и длинных звуков.")
        lay.addWidget(muted(how + " Поддерживаются WAV, MP3, OGG, FLAC. Правый клик по своему звуку — удалить. "
                            "Звуки слышат собеседники и вы (если включено «Слышать себя»).", 12))
        self.build_pads(kind)
        return page

    def pad_items(self, kind="sounds"):
        items = list(self.builtin_sounds) if kind == "sounds" else []
        for path in self.settings[kind]:
            items.append(("🎵", Path(path).stem, path))
        return items

    def build_pads(self, kind):
        grid = self.pad_grids[kind]
        while grid.count():
            grid.takeAt(0).widget().deleteLater()
        for i, (emoji, name, src) in enumerate(self.pad_items(kind)):
            b = QPushButton()
            b.setObjectName("pad")
            b.setCursor(Qt.PointingHandCursor)
            b.setFixedHeight(120)
            bl = QVBoxLayout(b)
            bl.setSpacing(4)
            key = f"Ctrl+Alt+{i + 1}" if kind == "sounds" and i < 9 else ""
            for text, css in ((emoji, "font-size:30px;"), (name, "font-size:14px; font-weight:700;"),
                              (key, "font-size:11px; color:#8a93a6;")):
                lb = QLabel(text)
                lb.setAlignment(Qt.AlignCenter)
                lb.setStyleSheet(css)
                lb.setAttribute(Qt.WA_TransparentForMouseEvents)
                bl.addWidget(lb)
            if kind == "sounds":
                b.pressed.connect(lambda i=i: self.press_pad(i))
                b.released.connect(lambda i=i: self.release_pad(i))
            else:
                b.clicked.connect(lambda _=False, i=i: self.play_track(i))
            if isinstance(src, str):
                b.setContextMenuPolicy(Qt.CustomContextMenu)
                b.customContextMenuRequested.connect(lambda _pos, p=src, b=b: self.pad_menu(kind, p, b))
            grid.addWidget(b, i // 5, i % 5)
        grid.setRowStretch(grid.rowCount(), 1)
        for c in range(5):
            grid.setColumnStretch(c, 1)

    def pad_menu(self, kind, path, button):
        m = QMenu(self)
        act = m.addAction("🗑  Удалить звук")
        if m.exec(button.mapToGlobal(button.rect().center())) == act:
            self.settings[kind].remove(path)
            self.save_settings()
            self.build_pads(kind)

    def add_sounds(self, kind):
        files, _ = QFileDialog.getOpenFileNames(self, "Выберите звуки", "", "Аудио (*.wav *.mp3 *.ogg *.flac)")
        SOUNDS_DIR.mkdir(exist_ok=True)
        for f in files:
            dst = SOUNDS_DIR / Path(f).name
            if Path(f).resolve() != dst.resolve():
                shutil.copy(f, dst)
            if str(dst) not in self.settings[kind]:
                self.settings[kind].append(str(dst))
        self.save_settings()
        self.build_pads(kind)

    def play_pad(self, i, kind="sounds", loop=True):
        items = self.pad_items(kind)
        if i >= len(items):
            return
        src = items[i][2]
        if isinstance(src, str):
            if src not in self.sound_cache:
                try:
                    self.sound_cache[src] = eng.load_sound(src)
                except Exception as e:  # noqa: BLE001
                    self.toast(f"Не удалось открыть звук: {e}")
                    return
            src = self.sound_cache[src]
        return self.engine.play(src.astype(np.float32), loop)

    # ---------- плеер Soundpad ----------
    def build_player(self):
        card = Card()
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 10, 18, 10)
        row.setSpacing(12)
        self.play_btn = QPushButton("▶")
        self.play_btn.setObjectName("primary")
        self.play_btn.setFixedSize(44, 44)
        self.play_btn.setStyleSheet("font-size:15px; padding:0;")
        self.play_btn.setCursor(Qt.PointingHandCursor)
        self.play_btn.clicked.connect(self.toggle_track)
        row.addWidget(self.play_btn)
        self.track_name = title_label("Выберите трек", 14)
        self.track_name.setFixedWidth(220)
        row.addWidget(self.track_name)
        self.track_time = muted("0:00", 12)
        row.addWidget(self.track_time)
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setRange(0, 1000)
        self.seek.setPageStep(50)  # клик по полоске — прыжок на 5%
        self.seek.valueChanged.connect(self.seek_track)  # сигнал идёт только от пользователя, см. update_player
        row.addWidget(self.seek, 1)
        self.track_len = muted("0:00", 12)
        row.addWidget(self.track_len)
        return card

    def play_track(self, i):
        if self.track:
            self.engine.stop_sound(self.track)  # новый трек заменяет текущий
        self.track = self.play_pad(i, "soundpad", loop=False)
        if self.track:
            self.track_name.setText(self.pad_items("soundpad")[i][1])

    def toggle_track(self):
        t = self.track
        if not t:
            return
        if self.engine.is_playing(t):
            self.engine.stop_sound(t)
        else:
            if t[1] >= len(t[0]) - 1:
                self.engine.seek(t, 0)  # трек доиграл — начинаем сначала
            self.engine.resume(t)

    def seek_track(self):
        if self.track:
            self.engine.seek(self.track, self.seek.value() / 1000 * len(self.track[0]))

    def update_player(self):
        t = self.track
        if not t or not hasattr(self, "seek"):
            return
        fmt = lambda n: f"{int(n / SR) // 60}:{int(n / SR) % 60:02d}"  # noqa: E731
        pos = min(t[1], len(t[0]))
        if not self.seek.isSliderDown():
            self.seek.blockSignals(True)
            self.seek.setValue(int(pos / len(t[0]) * 1000))
            self.seek.blockSignals(False)
        self.track_time.setText(fmt(pos))
        self.track_len.setText(fmt(len(t[0])))
        self.play_btn.setText("❚❚" if self.engine.is_playing(t) else "▶")

    def press_pad(self, i):
        self.release_pad(i)
        self.held[i] = self.play_pad(i)
        self.update_censor()

    def release_pad(self, i):
        item = self.held.pop(i, None)
        if item:
            self.engine.stop_sound(item)
        self.update_censor()

    def update_censor(self):
        # голос глушится, пока зажат хоть один звук с «цензура» в названии
        names = [n for _, n, _ in self.pad_items()]
        self.engine.censor = any(j < len(names) and "цензура" in names[j] for j in self.held)

    def set_sound_volume(self, _key, v):
        self.engine.sound_volume = v
        for s in self.vol_sliders:  # ползунки на обеих вкладках показывают одно значение
            s.set_value(v)
        self.settings["sound_volume"] = v
        self.save_later()

    # ---------- Настройки ----------
    def page_settings(self):
        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(14)

        row = QHBoxLayout()
        row.setSpacing(14)
        dev = Card()
        dl = QVBoxLayout(dev)
        dl.setContentsMargins(20, 16, 20, 18)
        dl.setSpacing(8)
        dl.addWidget(title_label("🎙️  Устройства", 15))
        self.in_combo, self.out_combo, self.mon_combo = QComboBox(), QComboBox(), QComboBox()
        for label, combo in (("Ваш микрофон", self.in_combo),
                             ("Вывод в звонок (выберите CABLE Input)", self.out_combo),
                             ("Наушники для прослушки", self.mon_combo)):
            dl.addWidget(muted(label, 12))
            dl.addWidget(combo)
        btns = QHBoxLayout()
        apply = QPushButton("Применить")
        apply.setObjectName("primary")
        apply.clicked.connect(self.apply_devices)
        refresh = QPushButton("⟳  Обновить список")
        refresh.setObjectName("btn")
        refresh.clicked.connect(self.refresh_devices)
        for b in (refresh, apply):
            b.setCursor(Qt.PointingHandCursor)
            btns.addWidget(b)
        dl.addLayout(btns)
        self.dev_status = muted("", 12)
        dl.addWidget(self.dev_status)
        row.addWidget(dev, 1)

        proc = Card()
        pl = QVBoxLayout(proc)
        pl.setContentsMargins(20, 16, 20, 18)
        pl.setSpacing(12)
        pl.addWidget(title_label("🎚️  Звук", 15))
        gate = ParamSlider("gate_db", "Шумоподавление (порог тишины)", -80, -20, "гейт")
        gate.set_value(self.settings["gate_db"])
        gate.changed.connect(self.on_param)
        ing = ParamSlider("in_db", "Усиление микрофона", -12, 24, "дБ")
        ing.set_value(self.settings["in_db"])
        outg = ParamSlider("out_db", "Громкость на выходе", -24, 12, "дБ")
        outg.set_value(self.settings["out_db"])
        ing.changed.connect(self.set_gain)
        outg.changed.connect(self.set_gain)
        for w in (gate, ing, outg):
            pl.addWidget(w)
        pl.addWidget(muted("Шумодав глушит фоновый шум, пока вы молчите: поднимайте порог, "
                           "пока клавиатура не перестанет быть слышна.", 11))
        pl.addStretch()
        row.addWidget(proc, 1)
        lay.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(14)
        guide = Card()
        gl = QVBoxLayout(guide)
        gl.setContentsMargins(20, 16, 20, 18)
        gl.setSpacing(8)
        gl.addWidget(title_label("💬  Как подключить к Discord / Telegram", 15))
        steps = [
            "1. Установите бесплатный VB-Cable (кнопка ниже) → распакуйте → запустите "
            "VBCABLE_Setup_x64.exe от имени администратора → перезагрузите ПК.",
            "2. Здесь выберите «Вывод в звонок» = CABLE Input и нажмите «Применить».",
            "3. Discord: Настройки → Голос и видео → Устройство ввода = CABLE Output. "
            "Выключите там «Шумоподавление» (Krisp), иначе эффекты могут глушиться.",
            "4. Telegram: Настройки → Звонки (или Продвинутые → Звук) → Микрофон = CABLE Output.",
        ]
        for s in steps:
            gl.addWidget(muted(s, 12))
        b = QPushButton("Скачать VB-Cable (vb-audio.com)")
        b.setObjectName("btn")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://vb-audio.com/Cable/")))
        gl.addWidget(b, 0, Qt.AlignLeft)
        row2.addWidget(guide, 1)

        keys = Card()
        kl = QVBoxLayout(keys)
        kl.setContentsMargins(20, 16, 20, 18)
        kl.setSpacing(6)
        kl.addWidget(title_label("⌨️  Горячие клавиши", 15))
        kl.addWidget(muted("Работают везде — даже когда окно свёрнуто или вы в игре.", 11))
        for hid, (_, _, label, desc) in HOTKEYS.items():
            if 101 < hid <= 109:
                continue
            r = QHBoxLayout()
            k = QLabel(label.replace("+1", "+1…9"))
            k.setObjectName("kbd")
            r.addWidget(k)
            r.addWidget(muted(desc.replace("№1", "№1…9"), 12), 1)
            kl.addLayout(r)
        folder = QPushButton("📁  Открыть папку с записями")
        folder.setObjectName("btn")
        folder.setCursor(Qt.PointingHandCursor)
        folder.clicked.connect(self.open_recordings)
        kl.addStretch()
        kl.addWidget(folder, 0, Qt.AlignLeft)
        row2.addWidget(keys, 1)
        lay.addLayout(row2)
        lay.addStretch()

        self.fill_devices()
        return self.scroll(host)

    def fill_devices(self):
        try:
            ins, outs, def_in, def_out = eng.list_devices()
        except Exception as e:  # noqa: BLE001
            self.dev_status.setText(f"Ошибка звука: {e}")
            return
        cable = eng.find_cable(outs)
        # в звонок — только виртуальные кабели, иначе голос уходит прямо в наушники
        cables = [o for o in outs if any(h in o.lower() for h in eng.CABLE_HINTS)]
        s = self.settings
        if not s["input"] or s["input"] not in ins:
            s["input"] = def_in
        if s["output"] not in cables:
            s["output"] = cable
        if not s["monitor_dev"] or s["monitor_dev"] not in outs:
            s["monitor_dev"] = def_out if def_out != cable else next((o for o in outs if o != cable), None)
        for combo, items, cur in ((self.in_combo, ins, s["input"]), (self.out_combo, [NO_DEVICE] + cables, s["output"]),
                                  (self.mon_combo, [NO_DEVICE] + outs, s["monitor_dev"])):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(items)
            combo.setCurrentText(cur or NO_DEVICE)
            combo.blockSignals(False)
        self.cable_found = cable is not None
        self.cable_banner.setVisible(not self.cable_found or s["output"] is None)

    def refresh_devices(self):
        self.engine.rescan()
        self.fill_devices()
        self.restart_audio()

    def apply_devices(self):
        val = lambda c: None if c.currentText() == NO_DEVICE else c.currentText()  # noqa: E731
        self.settings.update(input=val(self.in_combo), output=val(self.out_combo), monitor_dev=val(self.mon_combo))
        self.save_settings()
        self.restart_audio()
        self.cable_banner.setVisible(not self.cable_found or self.settings["output"] is None)

    def restart_audio(self):
        s = self.settings
        try:
            if not s["input"]:
                raise RuntimeError("Микрофон не найден")
            self.engine.start(s["input"], s["output"], s["monitor_dev"])
            self.dev_status.setText("✅ Звук работает")
        except Exception as e:  # noqa: BLE001
            self.dev_status.setText(f"❌ Не удалось запустить звук: {e}")
        self.update_status()

    def set_gain(self, key, v):
        self.settings[key] = v
        if key == "in_db":
            self.engine.in_gain = eng.gain_from_db(v)
        else:
            self.engine.out_gain = eng.gain_from_db(v)
        self.save_later()

    def open_recordings(self):
        REC_DIR.mkdir(exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(REC_DIR)))

    # ================= действия =================
    def set_enabled(self, on):
        self.engine.enabled = on
        self.power_label.setText("Эффект включён" if on else "Эффект выключен")
        self.power_label.setStyleSheet(f"font-weight:700; font-size:14px; color:{'#e6e9f2' if on else '#5b6478'};")
        self.save_later()

    def set_muted(self, on):
        self.engine.muted = on
        self.mute_btn.setText("🔇  Микрофон выкл" if on else "🎤  Микрофон")

    def set_monitor(self, on):
        self.engine.monitor = on
        if not on:
            self.engine.mon_ring.clear()
        self.save_later()

    def toggle_record(self, on):
        if on:
            self.engine.start_recording()
            self.rec_started = time.time()
        else:
            self.rec_started = None
            path = self.engine.stop_recording(REC_DIR)
            self.rec_btn.setText("⏺  Запись")
            if path:
                self.toast(f"Запись сохранена: {path.name}")

    def on_hotkey(self, hid):
        if hid == 1:
            self.power.toggle()
        elif hid == 2:
            self.mute_btn.toggle()
        elif hid == 3:
            self.step_preset(1)
        elif hid == 4:
            self.step_preset(-1)
        elif hid == 5:
            self.engine.stop_sounds()
        elif 101 <= hid <= 109:
            self.press_pad(hid - 101)
            self.held_keys[hid - 101] = HOTKEYS[hid][1]  # отпускание клавиши ловит tick()

    def toast(self, text):
        self.page_sub.setText(text)
        QTimer.singleShot(3500, lambda: self.set_page(self.pages.currentIndex()))

    def save_later(self):
        if not hasattr(self, "_save_timer"):
            self._save_timer = QTimer(self)
            self._save_timer.setSingleShot(True)
            self._save_timer.timeout.connect(self.save_settings)
        self._save_timer.start(600)

    def update_status(self):
        e = self.engine
        lines = [("🟢 Звук работает" if e.alive() else "🔴 Звук остановлен: Настройки → Обновить список"),
                 ("🟢 Вывод в звонок: " + self.settings["output"]) if self.settings["output"]
                 else "🟡 Вывод в звонок не выбран"]
        if self.hotkeys_failed():
            lines.append("🟡 Заняты клавиши: " + ", ".join(self.hotkeys_failed()))
        self.status.setText("\n".join(lines))

    def hotkeys_failed(self):
        return getattr(getattr(self, "hotkeys", None), "failed", [])

    def tick(self):
        e = self.engine
        self.meter_in.set_db(e.level_in if e.running else -90)
        self.meter_out.set_db(e.level_out if e.running else -90)
        self.wave.update()
        self.power.tick()
        self.update_player()
        for i, vk in list(self.held_keys.items()):
            if not ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000:
                del self.held_keys[i]
                self.release_pad(i)
        if self.rec_started:
            sec = int(time.time() - self.rec_started)
            self.rec_btn.setText(f"⏹  {sec // 60:02d}:{sec % 60:02d}")
        if not hasattr(self, "_status_n"):
            self._status_n = 0
        self._status_n += 1
        if self._status_n % 60 == 1:
            self.update_status()

    def showEvent(self, e):
        super().showEvent(e)
        dark_titlebar(self)
        self.set_enabled(self.engine.enabled)
        self.mon_btn.setChecked(self.engine.monitor)

    def closeEvent(self, e):
        if self.engine.recording is not None:
            self.toggle_record(False)
        self.save_settings()
        self.hotkeys.stop()
        self.engine.stop()
        super().closeEvent(e)


def main():
    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("VoxShift.VoiceChanger")
        # второй запуск удвоил бы голос в звонке — вместо этого показываем уже открытое окно
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW(None, False, "VoxShift.VoiceChanger")
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            hwnd = ctypes.windll.user32.FindWindowW(None, TITLE)
            ctypes.windll.user32.ShowWindow(hwnd, 9)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
            return
    app = QApplication(sys.argv)
    app.setStyleSheet(QSS)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())

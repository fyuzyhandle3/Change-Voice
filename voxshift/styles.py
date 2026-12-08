QSS = """
QWidget { color:#e6e9f2; font-family:'Segoe UI Variable Text','Segoe UI'; font-size:13px; }
QWidget#root { background:#0a0c11; }
QWidget#sidebar { background:#0f121a; border-right:1px solid #1a1f2c; }
QLabel { background:transparent; }
QLabel#logo { font-size:22px; font-weight:800; letter-spacing:0.5px; }
QLabel#bigValue { font-size:30px; font-weight:800; padding:4px 0 6px 0; }
QLabel#kbd { background:#1a2030; border:1px solid #2a3145; border-bottom:3px solid #2a3145; border-radius:6px;
             padding:3px 8px; font-family:'Cascadia Mono','Consolas'; font-size:12px; min-width:118px; }

QFrame#card { background:#131722; border:1px solid #1e2433; border-radius:18px; }
QFrame#banner { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 rgba(245,158,11,0.16), stop:1 rgba(244,114,182,0.08));
                border:1px solid rgba(245,158,11,0.35); border-radius:14px; }

QFrame#preset { background:#131722; border:1px solid #1e2433; border-radius:18px; }
QFrame#preset:hover { background:#181d2b; border:1px solid #2e3650; }
QFrame#preset[selected="true"] {
    background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 rgba(139,92,246,0.30), stop:1 rgba(34,211,238,0.12));
    border:1px solid #8b5cf6; }

QPushButton { border:none; }
QPushButton#nav { text-align:left; padding:12px 16px; border-radius:12px; background:transparent;
                  color:#8a93a6; font-size:14px; font-weight:600; }
QPushButton#nav:hover { background:#161b27; color:#e6e9f2; }
QPushButton#nav:checked { color:white;
    background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 rgba(139,92,246,0.35), stop:1 rgba(34,211,238,0.06)); }

QPushButton#btn { background:#1a2030; border:1px solid #262d40; border-radius:11px; padding:9px 16px; font-weight:600; }
QPushButton#btn:hover { background:#222a3d; border-color:#343d56; }
QPushButton#primary { border-radius:11px; padding:9px 18px; font-weight:700; color:white;
    background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8b5cf6, stop:1 #6366f1); }
QPushButton#primary:hover { background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #9d74ff, stop:1 #7a7cff); }

QPushButton#chip { background:#1a2030; border:1px solid #262d40; border-radius:14px; padding:6px 0; font-weight:600; color:#b8c0d2; }
QPushButton#chip:hover { background:#252c40; color:white; border-color:#8b5cf6; }

QPushButton#pill, QPushButton#pillDanger { background:#131722; border:1px solid #232a3a; border-radius:18px;
    padding:9px 16px; font-weight:600; color:#b8c0d2; }
QPushButton#pill:hover, QPushButton#pillDanger:hover { border-color:#3a4360; color:white; }
QPushButton#pill:checked { color:white; border:1px solid #8b5cf6;
    background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 rgba(139,92,246,0.35), stop:1 rgba(34,211,238,0.15)); }
QPushButton#pillDanger:checked { color:white; background:rgba(255,77,109,0.25); border:1px solid #ff4d6d; }

QPushButton#pad { background:#131722; border:1px solid #1e2433; border-radius:18px; font-size:13px; font-weight:600;
                  color:#e6e9f2; padding:8px; }
QPushButton#pad:hover { border:1px solid #8b5cf6;
    background:qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 rgba(139,92,246,0.22), stop:1 rgba(34,211,238,0.08)); }
QPushButton#pad:pressed { background:rgba(139,92,246,0.45); }

QSlider { min-height:22px; background:transparent; }
QSlider::groove:horizontal { height:6px; background:#232a3a; border-radius:3px; }
QSlider::sub-page:horizontal { border-radius:3px;
    background:qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #8b5cf6, stop:1 #22d3ee); }
QSlider::handle:horizontal { background:white; width:18px; height:18px; margin:-6px 0; border-radius:9px; }
QSlider::handle:horizontal:hover { background:#e9e3ff; }

QComboBox { background:#1a2030; border:1px solid #262d40; border-radius:10px; padding:8px 12px; }
QComboBox:hover { border-color:#3a4360; }
QComboBox::drop-down { border:none; width:28px; }
QComboBox QAbstractItemView { background:#151a25; border:1px solid #2a3145; selection-background-color:#8b5cf6;
                              outline:none; padding:4px; }

QScrollArea, QScrollArea > QWidget > QWidget { background:transparent; }
QScrollBar:vertical { width:8px; background:transparent; margin:2px; }
QScrollBar::handle:vertical { background:#2a3145; border-radius:4px; min-height:40px; }
QScrollBar::handle:vertical:hover { background:#3a4360; }
QScrollBar::add-line, QScrollBar::sub-line { height:0; }
QScrollBar::add-page, QScrollBar::sub-page { background:transparent; }

QMenu { background:#151a25; border:1px solid #2a3145; border-radius:10px; padding:6px; }
QMenu::item { padding:8px 18px; border-radius:6px; }
QMenu::item:selected { background:#8b5cf6; }
QToolTip { background:#151a25; color:#e6e9f2; border:1px solid #2a3145; padding:6px; border-radius:6px; }
QInputDialog, QMessageBox { background:#131722; }
QLineEdit { background:#1a2030; border:1px solid #262d40; border-radius:8px; padding:7px; }
"""

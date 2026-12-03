"""One shared layout and three restrained palettes."""

THEMES = {"lilac": "雾紫 · 浅色", "graphite": "石墨 · 深色", "paper": "暖纸 · 浅色"}
PALETTES = {
    "lilac": ("#242033", "#6f657f", "#fcfaff", "#ffffff", "#e7deef", "#f3edf8", "#ede3f3", "#64517d", "#514365", "#943f56"),
    "graphite": ("#f0eaf4", "#c3b6cd", "#211e29", "#282331", "#41394c", "#30283c", "#473855", "#c5a9e0", "#b9a1d1", "#ff9fae"),
    "paper": ("#352c2a", "#73635b", "#fbf8f1", "#fffdf8", "#ebe1d3", "#f4ece0", "#eee0cf", "#785e52", "#6f554a", "#963d44"),
}


def sheet(theme):
    text, muted, panel, card, stroke, surface, hover, accent, solid, error = PALETTES[theme]
    button_text = "#211a28" if theme == "graphite" else "#ffffff"
    return f"""
    QWidget {{ color:{text}; font: 13px 'Microsoft YaHei UI'; }}
    QFrame#panel, QDialog, QMenu {{ background:{panel}; border:1px solid {stroke}; border-radius:17px; }}
    QLabel#heading {{ font: 700 21px 'Segoe UI'; color:{text}; }}
    QLabel#secondary {{ color:{muted}; font-size:12px; }}
    QLabel#status {{ background:{surface}; border-radius:9px; padding:7px 9px; }}
    QLabel#error {{ color:{error}; }}
    QFrame#task {{ background:{card}; border:1px solid {stroke}; border-radius:12px; }}
    QPushButton {{ background:{surface}; border:1px solid transparent; border-radius:8px; padding:5px 10px; }}
    QPushButton#taskAction {{ background:transparent; text-align:left; padding:4px 10px; }}
    QPushButton#secondaryAction {{ background:transparent; color:{muted}; }}
    QPushButton:hover, QPushButton#taskAction:hover, QPushButton#secondaryAction:hover {{ background:{hover}; }}
    QPushButton:focus, QPushButton#taskAction:focus {{ border:1px solid {accent}; }}
    QPushButton:disabled {{ color:{muted}; }}
    QPushButton#primary, QPushButton#orb {{ background:{solid}; color:{button_text}; font-weight:700; }}
    QPushButton#orb {{ border-radius:16px; padding:0; font:700 21px 'Segoe UI'; }}
    QPushButton#orb:hover, QPushButton#primary:hover {{ background:{accent}; color:{button_text}; }}
    QLineEdit, QComboBox, QSpinBox, QKeySequenceEdit, QListWidget {{
       background:{card}; border:1px solid {stroke}; border-radius:7px; padding:5px;
       min-height:19px; selection-background-color:{accent}; selection-color:{button_text};
    }}
    QScrollArea {{ border:none; background:transparent; }}
    QWidget#taskRows {{ background:{panel}; }}
    QMenu::item {{ padding:6px 18px; }}
    QMenu::item:selected {{ background:{hover}; color:{text}; }}
    QTabWidget::pane {{ border:1px solid {stroke}; border-radius:8px; }}
    QTabBar::tab {{ padding:7px 12px; background:{surface}; border-radius:6px; }}
    QTabBar::tab:selected {{ background:{hover}; }}
    """

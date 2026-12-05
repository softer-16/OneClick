"""Shared desktop design tokens. Palette IDs preserve preferences from stage 3."""

THEMES = {"paper":"暖调纸感", "forest":"自然森系", "lilac":"现代拼色", "graphite":"深色玻璃", "rose":"玫瑰画册"}
DENSITIES = {"compact":"紧凑", "comfortable":"舒适"}
ROW_HEIGHTS = {"compact":52, "comfortable":70}
PANEL_WIDTH = 350
PANEL_PADDING = 14
MAX_LIST_HEIGHT = 348
EDGE_WIDTH = 7
ICON_LABELS = {"auto":"自动推荐","web":"网页","code":"代码","file":"资料","chat":"对话","folder":"文件夹","app":"应用"}
# DesignDNA Rose editorial colors, 807f904. Hover and text tones are Qt adaptations.
ROSE_INK = "#412A3C"
ROSE_DUST = "#DDA6AC"
ROSE_SAGE = "#C9D0B5"
ROSE_GOLD = "#E9DAB3"

PALETTES = {
    "rose": (ROSE_INK, "#65485B", "#F8F2E9", "#F1E4DD", "#DBC7C2", "#ECD8D4", "#782D47", "#782D47", "#FFFFFF"),
    "paper": ("#352a26", "#6d584e", "#fbf6ed", "#f8eee0", "#dfd0c0", "#efe3d3", "#86513c", "#793f31", "#fff7ef"),
    "forest": ("#23382e", "#4b6556", "#f3f5e9", "#edf1df", "#d7e0cd", "#e1e9d6", "#3e614f", "#305840", "#f4f8ea"),
    "lilac": ("#252137", "#625872", "#faf9fc", "#f1edf5", "#e3dbe9", "#ece4f3", "#604a78", "#574168", "#fffaff"),
    "graphite": ("#f2edf4", "#c0bdce", "#222633", "#2c3444", "#3c4354", "#343c50", "#cbb7e1", "#e1c6ee", "#231f2e"),
}
BADGES = {
    "web":("#e9d6ed","#694270","#503551","#f1c9ee"),
    "code":("#dcecdf","#2b5a43","#2e5145","#c9ead4"),
    "file":("#f3e2c6","#704a24","#614831","#ffe2b6"),
    "chat":("#dce9f3","#344f70","#304a66","#c9e4ff"),
    "folder":("#f3e2c6","#704a24","#614831","#ffe2b6"),
    "app":("#ebdfdf","#653f46","#553941","#f2cbd5"),
}


def badge(theme, kind):
    if theme == "rose":
        return ({"web":ROSE_DUST, "code":ROSE_SAGE, "chat":ROSE_DUST, "app":ROSE_SAGE}.get(kind, ROSE_GOLD),
                ROSE_INK)
    light, ink, dark, bright = BADGES.get(kind, BADGES["file"])
    return (dark, bright) if theme == "graphite" else (light, ink)


def sheet(theme):
    text, muted, panel, surface, stroke, hover, accent, solid, button = PALETTES[theme]
    return f"""
    QWidget {{ color:{text}; font: 13px 'Microsoft YaHei UI'; }}
    QFrame#panel, QDialog, QMenu {{ background:{panel}; border:1px solid {stroke}; border-radius:15px; }}
    QWidget#taskRows {{ background:{panel}; }}
    QLabel#heading {{ font: 700 17px 'Segoe UI'; color:{text}; }}
    QLabel#sectionHeading {{ font-weight:700; font-size:15px; }}
    QLabel#taskTitle {{ font-weight:700; font-size:15px; }}
    QLabel#taskSummary, QLabel#secondary {{ color:{muted}; font-size:12px; }}
    QLabel#taskMeta {{ color:{muted}; font-size:11px; }}
    QFrame#taskTools {{ background:{surface}; border-radius:8px; }}
    QPushButton#addScene {{ background:transparent; color:{accent}; text-align:left; font-weight:700; }}
    QPushButton#addScene:hover, QPushButton#addScene:pressed {{ background:{hover}; }}
    QLabel#taskArrow {{ color:{muted}; font-size:19px; }}
    QLabel#status {{ background:{surface}; border-radius:8px; padding:6px 8px; }}
    QLabel#error {{ color:{accent}; }}
    QPushButton {{ background:{surface}; border:1px solid transparent; border-radius:7px; padding:5px 9px; }}
    QPushButton#taskAction {{ background:transparent; border:2px solid transparent; border-bottom:1px solid {stroke};
                             border-radius:0; padding:0; }}
    QPushButton#taskAction:hover {{ background:{surface}; border-radius:8px; }}
    QPushButton#taskAction:pressed {{ background:{hover}; }}
    QPushButton#secondaryAction {{ background:transparent; color:{accent}; }}
    QPushButton:hover, QPushButton#secondaryAction:hover {{ background:{hover}; }}
    QPushButton:focus, QPushButton#addScene:focus, QPushButton#taskAction:focus {{ border:2px solid {accent}; }}
    QPushButton:disabled {{ color:{muted}; }}
    QPushButton#primary, QPushButton#orb {{ background:{solid}; color:{button}; font-weight:700; }}
    QPushButton#orb {{ border-radius:13px; padding:0; font:700 20px 'Segoe UI'; }}
    QPushButton#orb[peek="true"] {{ border-radius:3px; }}
    QLineEdit, QComboBox, QSpinBox, QKeySequenceEdit, QListWidget {{
      background:{panel}; border:1px solid {stroke}; border-radius:6px; padding:5px;
      min-height:19px; selection-background-color:{accent}; selection-color:{button};
    }}
    QScrollArea {{ border:none; background:transparent; }}
    QMenu::item {{ padding:6px 16px; }}
    QMenu::item:selected {{ background:{hover}; color:{text}; }}
    QTabWidget::pane {{ border:1px solid {stroke}; border-radius:7px; }}
    QTabBar::tab {{ padding:7px 12px; background:{surface}; border-radius:5px; }}
    QTabBar::tab:selected {{ background:{hover}; }}
    """

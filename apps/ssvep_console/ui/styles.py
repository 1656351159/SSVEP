"""Color tokens, fonts and reusable QSS fragments."""

from __future__ import annotations

COLORS = {
    "surface_0": "#081015",
    "surface_1": "#0E1A21",
    "surface_2": "#14242C",
    "surface_3": "#1B3039",
    "line": "#28404A",
    "text_primary": "#E8F1F2",
    "text_secondary": "#91A8AF",
    "text_muted": "#5E767E",
    "accent": "#50E3C2",
    "info": "#5CA9FF",
    "warning": "#F6C85F",
    "danger": "#FF6B6B",
    "signal": "#83F28F",
}

MONO_FONT = '"Cascadia Mono", "JetBrains Mono", "Consolas", monospace'
SANS_FONT = '"Microsoft YaHei", "Segoe UI", "PingFang SC", sans-serif'
BASE_FONT_SIZE = 14
TITLE_FONT_SIZE = 18
HEADER_FONT_SIZE = 22


def base_stylesheet() -> str:
    c = COLORS
    return f"""
    QMainWindow {{
        background-color: {c["surface_0"]};
        color: {c["text_primary"]};
        font-family: {SANS_FONT};
        font-size: {BASE_FONT_SIZE}px;
    }}
    QWidget {{
        background-color: {c["surface_0"]};
        color: {c["text_primary"]};
        font-family: {SANS_FONT};
        font-size: {BASE_FONT_SIZE}px;
    }}
    QPushButton {{
        background-color: {c["surface_2"]};
        color: {c["text_primary"]};
        border: 1px solid {c["line"]};
        padding: 10px 18px;
        border-radius: 2px;
        font-size: {BASE_FONT_SIZE}px;
    }}
    QPushButton:hover {{
        background-color: {c["surface_3"]};
        border-color: {c["accent"]};
    }}
    QPushButton:pressed {{
        background-color: {c["accent"]};
        color: {c["surface_0"]};
    }}
    QPushButton:disabled {{
        background-color: {c["surface_1"]};
        color: {c["text_muted"]};
        border-color: {c["surface_2"]};
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background-color: {c["surface_1"]};
        color: {c["text_primary"]};
        border: 1px solid {c["line"]};
        padding: 8px;
        border-radius: 2px;
        font-size: {BASE_FONT_SIZE}px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border-color: {c["accent"]};
    }}
    QLabel {{
        color: {c["text_primary"]};
        font-size: {BASE_FONT_SIZE}px;
    }}
    QListWidget {{
        background-color: {c["surface_1"]};
        border: 1px solid {c["line"]};
    }}
    QListWidget::item:selected {{
        background-color: {c["surface_3"]};
    }}
    QScrollBar:vertical {{
        background-color: {c["surface_1"]};
        width: 12px;
        border-radius: 2px;
    }}
    QScrollBar::handle:vertical {{
        background-color: {c["line"]};
        border-radius: 2px;
    }}
    QGroupBox {{
        border: 1px solid {c["line"]};
        margin-top: 10px;
        padding-top: 8px;
        font-weight: bold;
        font-size: {TITLE_FONT_SIZE}px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 8px;
        padding: 0 4px;
        color: {c["text_secondary"]};
    }}
"""


def severity_color(severity: str) -> str:
    return COLORS.get(severity, COLORS["text_secondary"])

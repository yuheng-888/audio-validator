"""Application-wide styles for the PyQt UI."""

from __future__ import annotations

from dataclasses import dataclass
from string import Template

DEFAULT_THEME_NAME = "清爽蓝"


@dataclass(frozen=True)
class ThemeSpec:
    name: str
    qss: str
    mismatch_bg: str
    mismatch_font: str


_QSS_TEMPLATE = Template(
    """
QWidget {
    font-family: "PingFang SC", "SF Pro Text", "Helvetica Neue";
    font-size: 13px;
    color: $text_primary;
}

QMainWindow {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 $bg_start, stop:1 $bg_end);
}

QWidget#centralWidget {
    background: transparent;
}

QWidget#headerCard {
    background: $card_bg;
    border: 1px solid $border;
    border-radius: 16px;
}

QLabel#title {
    font-size: 22px;
    font-weight: 600;
}

QLabel#subtitle {
    color: $text_secondary;
}

QWidget#summaryPanel {
    background: $card_bg;
    border: 1px solid $border;
    border-radius: 14px;
}

QWidget#statCard {
    background: $stat_card_bg;
    border: 1px solid $border;
    border-radius: 12px;
}

QWidget#statCard[clickable="true"]:hover {
    background: $stat_card_hover;
    border: 1px solid $stat_card_border_hover;
}

QLabel#statValue {
    font-size: 20px;
    font-weight: 600;
    color: $accent;
}

QLabel#statCaption {
    color: $text_secondary;
}

QWidget#filterCard {
    background: $filter_card_bg;
    border: 1px solid $border;
    border-radius: 12px;
}

QWidget#sourcePanel {
    background: $card_bg;
    border: 1px solid $border;
    border-radius: 12px;
}

QLabel#filterLabel {
    color: $text_secondary;
}

QLabel#projectLabel {
    color: $project_label;
    font-weight: 600;
}

QLabel#audioSourceLabel {
    color: $audio_label;
}

QLabel#docSourceLabel {
    color: $doc_label;
}

QLabel#sectionTitle {
    font-size: 16px;
    font-weight: 600;
    color: $text_primary;
}

QToolBar {
    background: $card_bg;
    border: 1px solid $border;
    border-radius: 14px;
    padding: 6px;
    spacing: 6px;
}

QToolBar::separator {
    background: $border;
    width: 1px;
    margin: 0 6px;
}

QPushButton {
    background: $button_bg;
    color: $text_primary;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 6px 12px;
}

QPushButton:hover {
    background: $button_hover;
}

QPushButton[variant="primary"] {
    background: $accent;
    color: #ffffff;
    border: 1px solid $accent;
}

QPushButton[variant="primary"]:hover {
    background: $accent_hover;
}

QPushButton:disabled {
    background: $disabled_bg;
    color: $disabled_text;
    border-color: $disabled_bg;
}

QComboBox {
    background: #ffffff;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 4px 8px;
}

QComboBox::drop-down {
    border: none;
}

QTableWidget {
    background: #ffffff;
    border: 1px solid $border;
    border-radius: 14px;
    gridline-color: $border;
    alternate-background-color: $table_alt_bg;
}

QTableWidget::item {
    padding: 6px;
}

QTableWidget::item:selected {
    background: $selection_bg;
    color: $text_primary;
}

QTableWidget::item:focus {
    outline: none;
}

QHeaderView::section {
    background: $table_header_bg;
    color: $table_header_text;
    padding: 8px;
    border: none;
    font-weight: 600;
}

QDialog {
    background: $dialog_bg;
}

QDialogButtonBox QPushButton {
    min-width: 72px;
}
"""
)


def _build_theme(
    name: str,
    *,
    mismatch_bg: str,
    mismatch_font: str,
    **colors: str,
) -> ThemeSpec:
    return ThemeSpec(
        name=name,
        qss=_QSS_TEMPLATE.substitute(colors),
        mismatch_bg=mismatch_bg,
        mismatch_font=mismatch_font,
    )


_THEMES: dict[str, ThemeSpec] = {
    "清爽蓝": _build_theme(
        "清爽蓝",
        bg_start="#f8fafc",
        bg_end="#eef2ff",
        card_bg="#ffffff",
        border="#e2e8f0",
        text_primary="#0f172a",
        text_secondary="#64748b",
        accent="#0f766e",
        accent_hover="#115e59",
        button_bg="#e2e8f0",
        button_hover="#dbe3f1",
        disabled_bg="#e5e7eb",
        disabled_text="#9ca3af",
        stat_card_bg="#f8fafc",
        stat_card_hover="#eef2ff",
        stat_card_border_hover="#c7d2fe",
        filter_card_bg="#f8fafc",
        project_label="#334155",
        audio_label="#1e63d8",
        doc_label="#00796b",
        table_alt_bg="#f8fafc",
        selection_bg="#c7d2fe",
        table_header_bg="#0f172a",
        table_header_text="#f8fafc",
        dialog_bg="#f8fafc",
        mismatch_bg="#ffecec",
        mismatch_font="#b91c1c",
    ),
    "琥珀暖": _build_theme(
        "琥珀暖",
        bg_start="#fff7ed",
        bg_end="#fef3c7",
        card_bg="#ffffff",
        border="#f3d5b5",
        text_primary="#3f2a1d",
        text_secondary="#8b6b4a",
        accent="#b45309",
        accent_hover="#92400e",
        button_bg="#f3e2d2",
        button_hover="#edd7c4",
        disabled_bg="#f1e4d8",
        disabled_text="#a68b6a",
        stat_card_bg="#fff1e6",
        stat_card_hover="#fdebd3",
        stat_card_border_hover="#f59e0b",
        filter_card_bg="#fff1e6",
        project_label="#6b3e09",
        audio_label="#1f4dbf",
        doc_label="#0f766e",
        table_alt_bg="#fff7ed",
        selection_bg="#fde68a",
        table_header_bg="#7c2d12",
        table_header_text="#fff7ed",
        dialog_bg="#fff7ed",
        mismatch_bg="#fff1f2",
        mismatch_font="#9f1239",
    ),
    "岩灰": _build_theme(
        "岩灰",
        bg_start="#f5f5f4",
        bg_end="#e7e5e4",
        card_bg="#ffffff",
        border="#d6d3d1",
        text_primary="#1f2933",
        text_secondary="#6b7280",
        accent="#334155",
        accent_hover="#1f2937",
        button_bg="#e7e5e4",
        button_hover="#d6d3d1",
        disabled_bg="#e4e4e7",
        disabled_text="#9ca3af",
        stat_card_bg="#f8f7f6",
        stat_card_hover="#e7e5e4",
        stat_card_border_hover="#94a3b8",
        filter_card_bg="#f1f0ef",
        project_label="#334155",
        audio_label="#1d4ed8",
        doc_label="#0f766e",
        table_alt_bg="#f5f5f4",
        selection_bg="#d1d5db",
        table_header_bg="#1f2937",
        table_header_text="#f9fafb",
        dialog_bg="#f5f5f4",
        mismatch_bg="#fef2f2",
        mismatch_font="#991b1b",
    ),
}


def get_theme_names() -> list[str]:
    """Return available theme names."""
    return list(_THEMES.keys())


def get_theme(name: str | None) -> ThemeSpec:
    """Return a theme spec, falling back to default."""
    if name and name in _THEMES:
        return _THEMES[name]
    return _THEMES[DEFAULT_THEME_NAME]


def build_stylesheet(theme_name: str | None = None) -> str:
    """Return the app QSS stylesheet for the theme."""
    return get_theme(theme_name).qss

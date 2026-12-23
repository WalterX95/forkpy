"""Temi scuro/chiaro in stile Fork."""

DARK = {
    "bg": "#1e2024", "panel": "#25282d", "sidebar": "#202327", "border": "#34383f",
    "text": "#d8dce1", "dim": "#8b939d", "sel": "#2f6fb5", "selText": "#ffffff",
    "hover": "#2c3036", "accent": "#4aa3df",
    "add": "#2f5c33", "del": "#5c2f2f", "addText": "#9fdfa6", "delText": "#e8a3a3",
    "hunk": "#2b3a4a", "hunkText": "#7fc4e8",
}

LIGHT = {
    "bg": "#ffffff", "panel": "#f5f6f7", "sidebar": "#eef0f2", "border": "#d3d7db",
    "text": "#23272b", "dim": "#6b7279", "sel": "#cfe2f7", "selText": "#11161b",
    "hover": "#e6eaee", "accent": "#1d6fb8",
    "add": "#dcf5e0", "del": "#fbdede", "addText": "#1d6b2a", "delText": "#9b2222",
    "hunk": "#e4eefa", "hunkText": "#14537e",
}

QSS = """
* {{ outline: 0; }}
QWidget {{ background: {bg}; color: {text}; font-size: 13px; }}
QMainWindow, QDialog {{ background: {bg}; }}
QToolBar {{ background: {panel}; border: 0; border-bottom: 1px solid {border};
            padding: 4px 6px; spacing: 2px; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 5px;
               padding: 5px 9px; color: {text}; }}
QToolButton:hover {{ background: {hover}; border-color: {border}; }}
QToolButton:pressed {{ background: {sel}; color: {selText}; }}
QToolButton:disabled {{ color: {dim}; }}
QStatusBar {{ background: {panel}; border-top: 1px solid {border}; color: {dim}; }}
QStatusBar::item {{ border: 0; }}
QSplitter::handle {{ background: {border}; }}
QSplitter::handle:horizontal {{ width: 1px; }}
QSplitter::handle:vertical {{ height: 1px; }}
QTreeWidget, QTreeView, QListWidget, QListView, QTableView {{
    background: {bg}; border: 0; alternate-background-color: {panel};
    selection-background-color: {sel}; selection-color: {selText};
}}
#sidebar {{ background: {sidebar}; border-right: 1px solid {border}; }}
#sidebar::item {{ padding: 4px 2px; border-radius: 4px; }}
#sidebar::item:hover {{ background: {hover}; }}
#sidebar::item:selected {{ background: {sel}; color: {selText}; }}
QTreeView::branch {{ background: transparent; }}
QHeaderView::section {{ background: {panel}; color: {dim}; border: 0;
    border-right: 1px solid {border}; border-bottom: 1px solid {border}; padding: 5px 8px; }}
QTableView {{ gridline-color: {border}; }}
QTableView::item:selected {{ background: {sel}; color: {selText}; }}
QPlainTextEdit, QTextEdit, QLineEdit {{
    background: {bg}; color: {text}; border: 1px solid {border}; border-radius: 5px;
    selection-background-color: {sel}; selection-color: {selText}; padding: 2px;
}}
QLineEdit {{ padding: 5px 8px; }}
QLineEdit:focus, QPlainTextEdit:focus {{ border-color: {accent}; }}
QPushButton {{ background: {panel}; border: 1px solid {border}; border-radius: 5px;
               padding: 6px 14px; color: {text}; }}
QPushButton:hover {{ background: {hover}; }}
QPushButton:default {{ background: {accent}; border-color: {accent}; color: #ffffff; }}
QPushButton:disabled {{ color: {dim}; background: {panel}; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {border}; border-radius: 5px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {dim}; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {border}; border-radius: 5px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenu {{ background: {panel}; border: 1px solid {border}; padding: 4px; }}
QMenu::item {{ padding: 6px 24px 6px 20px; border-radius: 4px; }}
QMenu::item:selected {{ background: {sel}; color: {selText}; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 4px 8px; }}
QMenuBar {{ background: {panel}; border-bottom: 1px solid {border}; }}
QMenuBar::item {{ padding: 5px 10px; background: transparent; }}
QMenuBar::item:selected {{ background: {hover}; }}
QLabel#title {{ font-size: 14px; font-weight: 600; }}
#detailHeader {{ background: {panel}; border-bottom: 1px solid {border}; }}
QLabel#dim {{ color: {dim}; }}
QGroupBox {{ border: 1px solid {border}; border-radius: 6px; margin-top: 10px;
             padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; color: {dim}; }}
QCheckBox {{ spacing: 6px; }}
QTabBar::tab {{ background: {panel}; border: 1px solid {border}; padding: 5px 12px;
                border-top-left-radius: 5px; border-top-right-radius: 5px; }}
QTabBar::tab:selected {{ background: {bg}; border-bottom-color: {bg}; }}
QProgressBar {{ border: 1px solid {border}; border-radius: 4px; text-align: center; }}
QProgressBar::chunk {{ background: {accent}; }}
QComboBox {{ background: {panel}; color: {text}; border: 1px solid {border};
             border-radius: 5px; padding: 5px 8px; combobox-popup: 0; }}
QComboBox:hover {{ border-color: {accent}; }}
QComboBox:disabled {{ color: {dim}; background: {bg}; }}
QComboBox QAbstractItemView {{ background: {panel}; color: {text};
             border: 1px solid {border}; padding: 2px;
             selection-background-color: {sel}; selection-color: {selText}; }}
QComboBox QAbstractItemView::item {{ min-height: 24px; padding: 2px 6px; }}
"""


def stylesheet(colors: dict) -> str:
    return QSS.format(**colors)

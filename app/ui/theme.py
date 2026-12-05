"""Portable glass styling, with the operating system's light/dark preference."""
from PySide6.QtCore import Qt


def glass_stylesheet(dark: bool) -> str:
    if dark:
        text, muted, border = '#ecf1ff', '#a8b7d1', 'rgba(211, 228, 255, 35)'
        start, end, panel = '#182b40', '#25243e', 'rgba(34, 48, 70, 205)'
        field, hover, selection = 'rgba(12, 23, 40, 115)', 'rgba(152, 186, 255, 30)', '#344f78'
        warning, warning_text = 'rgba(110, 80, 35, 100)', '#f2d29b'
    else:
        text, muted, border = '#21334d', '#536780', 'rgba(255, 255, 255, 210)'
        start, end, panel = '#dbeaf5', '#e8e2f4', 'rgba(255, 255, 255, 155)'
        field, hover, selection = 'rgba(255, 255, 255, 145)', 'rgba(255, 255, 255, 215)', '#d0e2fc'
        warning, warning_text = 'rgba(255, 240, 209, 200)', '#795418'
    return f'''
        QWidget {{ color: {text}; font-size: 13px; }}
        QWidget#glassRoot, QDialog {{
            background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                        stop:0 {start}, stop:1 {end});
        }}
        QWidget#glassPanel {{ background: {panel}; border: 1px solid {border}; border-radius: 18px; }}
        QWidget#glassActionBar {{
            background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                        stop:0 {hover}, stop:1 {panel});
            border: 1px solid {border}; border-radius: 18px;
        }}
        QLabel#toolbarTitle {{ font-size: 16px; font-weight: 700; padding: 0 4px; }}
        QWidget#glassActionBar QPushButton {{ border-radius: 14px; padding: 7px 12px; }}
        QLineEdit#toolbarSearch {{ border-radius: 15px; padding: 7px 12px; }}
        QLabel {{ background: transparent; border: none; }}
        QLabel[role="muted"] {{ color: {muted}; font-size: 12px; }}
        QLabel[role="groupHeading"] {{ color: {muted}; font-size: 11px; font-weight: 600; padding: 0; }}
        QLabel[role="section"] {{ color: {muted}; font-size: 11px; font-weight: 600; padding: 4px 0; }}
        QDialog#connectionEditor QLineEdit, QDialog#connectionEditor QSpinBox,
        QDialog#connectionEditor QComboBox {{ padding: 5px 8px; border-radius: 7px; }}
        QDialog#connectionEditor QPushButton {{ padding: 6px 12px; border-radius: 7px; }}
        QDialog#connectionEditor QLineEdit[role="connectionField"],
        QDialog#connectionEditor QSpinBox[role="connectionField"] {{ padding: 2px 6px; }}
        QDialog#connectionEditor QPushButton#connectionIcon {{ padding: 0; border: none; background: transparent; }}
        QDialog#connectionEditor QLineEdit#identityPath {{ background: transparent; border: none; padding: 2px 4px; }}
        QToolButton[role="identityAction"] {{ padding: 0; font-size: 13px; border-radius: 4px; }}
        QToolButton#addIdentity {{ color: #ff9500; font-size: 16px; }}
        QToolButton#removeIdentity {{ color: {'#ff7272' if dark else '#bd3030'}; font-size: 16px; }}
        QPushButton[role="forwardMode"]:checked {{ background: #3468b8; color: white; }}
        QWidget#optionOverlay {{ background: rgba(0, 0, 0, 125); }}
        QFrame#optionModal {{ background: {start}; border: 1px solid {border}; border-radius: 14px; }}
        QFrame#optionModal QLineEdit, QFrame#optionModal QComboBox {{ padding: 5px 8px; border-radius: 7px; }}
        QFrame#optionModal QPushButton {{ padding: 6px 12px; border-radius: 7px; }}
        QLabel#editorTitle {{ font-size: 19px; font-weight: 600; padding-bottom: 4px; }}
        QLabel#appTitle {{ font-size: 24px; font-weight: 700; }}
        QLabel#detailTitle {{ font-size: 24px; font-weight: 600; padding: 10px 0; }}
        QLabel#safetyNotice {{ background: {warning}; color: {warning_text}; border-radius: 10px; padding: 10px 14px; }}
        QListWidget {{ background: transparent; border: none; outline: none; padding: 2px; }}
        QListWidget::item {{ border: 1px solid transparent; border-radius: 10px; padding: 12px 10px; margin: 3px 0; }}
        QListWidget::item:hover {{ background: {hover}; }}
        QListWidget::item:selected {{ background: {selection}; color: {text}; border: 1px solid {border}; }}
        QListWidget#compactConnections {{ padding: 0; }}
        QListWidget#compactConnections::item {{ padding: 4px 6px; margin: 1px 0; border-radius: 6px; }}
        QToolButton {{ background: transparent; color: {muted}; border: none; padding: 3px 6px; }}
        QToolButton:hover {{ background: {hover}; border-radius: 6px; }}
        QToolButton#groupToggle {{ padding: 4px; border-radius: 4px; }}
        QToolButton#groupToggle:hover {{ background: {hover}; }}
        QToolButton#groupToggle:pressed {{ background: {selection}; }}
        QToolButton#groupToggle:focus {{ border: 1px solid #648ed7; }}
        QToolTip {{ background: {start}; color: {text}; border: 1px solid {muted};
                    border-radius: 4px; padding: 2px 5px; font-size: 11px; }}
        QListWidget::item:focus {{ border: 1px solid #648ed7; }}
        QLineEdit, QSpinBox, QComboBox {{ background: {field}; border: 1px solid {border}; border-radius: 9px; padding: 8px; selection-background-color: #4276c6; }}
        QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid #648ed7; }}
        QComboBox QAbstractItemView {{ background: {start}; color: {text}; selection-background-color: {selection}; }}
        QPushButton {{ background: {field}; border: 1px solid {border}; border-radius: 9px; padding: 9px 12px; font-weight: 500; }}
        QPushButton#connectionCard {{ text-align: center; font-weight: 600; border-radius: 12px; }}
        QPushButton:hover {{ background: {hover}; border-color: #8ba9d7; }}
        QPushButton:pressed {{ background: {selection}; }}
        QPushButton:focus {{ border: 1px solid #648ed7; }}
        QPushButton[role="primary"] {{ background: #3468b8; color: white; border: 1px solid #5686ce; }}
        QPushButton[role="primary"]:hover {{ background: #4079ce; }}
        QPushButton[role="danger"] {{ color: {'#ffb0b7' if dark else '#a83548'}; }}
        QPushButton:disabled {{ background: transparent; color: {muted}; border-color: {border}; font-weight: 400; }}
        QScrollArea {{ background: transparent; border: none; }}
        QScrollArea > QWidget > QWidget {{ background: transparent; }}
        QSplitter::handle {{ background: transparent; width: 14px; }}
        QMenuBar, QMenu {{ background: {start}; color: {text}; }}
        QMenuBar::item:selected, QMenu::item:selected {{ background: {selection}; }}
        QMenu::item {{ padding: 7px 20px; }}
        QStatusBar {{ background: {end}; color: {muted}; font-size: 11px; }}
        QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 0; }}
        QScrollBar::handle:vertical {{ background: #889bb8; border-radius: 4px; min-height: 24px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    '''


def apply_glass_theme(window, scheme):
    window.setStyleSheet(glass_stylesheet(scheme == Qt.ColorScheme.Dark))

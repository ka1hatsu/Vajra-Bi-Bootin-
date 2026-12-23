"""Shared light, square-edged Qt utility theme."""

from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QWidget


DIALOG_STYLE = """
QDialog, QMessageBox, QMenuBar, QMenu, QScrollArea, QScrollArea > QWidget {
    background: #efefec;
}
QWidget {
    color: #171b22;
    font-size: 13px;
    selection-background-color: #174b89;
    selection-color: white;
}
QMenuBar { border-bottom: 1px solid #aaa9a3; padding: 2px 4px; }
QMenuBar::item { padding: 3px 9px; }
QMenu { border: 1px solid #777; padding: 2px; }
QMenu::item { padding: 5px 26px 5px 20px; }
QMenu::separator { background: #b6b6b0; height: 1px; margin: 3px; }
QMenuBar::item:selected, QMenu::item:selected { background: #174b89; color: white; }
QLabel#sectionLabel, QLabel#dialogTitle {
    color: #113d70; font-size: 15px; font-weight: bold;
}
QFrame#rule { border-top: 1px solid #a5a59f; border-bottom: 1px solid white; }
QLabel#hint { color: #485260; font-size: 12px; }
QLineEdit, QComboBox, QListWidget, QComboBox QAbstractItemView {
    background: white; border: 1px solid #858991; border-bottom-color: #bbb;
    border-right-color: #bbb; padding: 2px 5px; min-height: 22px;
}
QComboBox { padding-right: 20px; }
QComboBox::drop-down { width: 20px; }
QLineEdit { placeholder-text-color: #61676d; }
QLineEdit:disabled, QComboBox:disabled {
    color: #63676e; background: #e6e6e3; border-color: #b7b8b5;
}
QLineEdit:focus, QComboBox:focus, QListWidget:focus { border: 1px solid #14559b; }
QLineEdit#eraseConfirmation:focus { border-color: #9a4021; }
QPushButton {
    padding: 2px 10px; min-height: 22px;
    background: qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #ffffff,stop:1 #deded9);
    border: 1px solid #85888a; border-radius: 2px;
}
QPushButton:focus, QPushButton:hover { border-color: #165794; background: #e2effb; }
QPushButton:pressed { background: #cadced; }
QPushButton#primaryAction { font-weight: bold; color: #103e70; border-color: #21558e; }
QPushButton#dangerAction { color: #912510; }
QPushButton:disabled, QPushButton#primaryAction:disabled, QPushButton#dangerAction:disabled {
    color: #797b7d; background: #e8e8e5; border-color: #b3b4b3;
}
QProgressBar {
    background: #fdfdfb; border: 1px solid #8c9092; text-align: center;
    min-height: 22px; padding: 2px; selection-color: white;
}
QProgressBar::chunk { background: #258348; width: 9px; margin-right: 1px; }
QLabel#footer {
    border: 1px solid white; border-left-color: #aaa; border-top-color: #aaa;
    padding: 2px 6px; color: #303740; font-size: 12px;
}
"""


class SectionLabel(QWidget):
    def __init__(self, text):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 3, 0, 0)
        title = QLabel(text)
        title.setObjectName("sectionLabel")
        row.addWidget(title)
        line = QFrame()
        line.setObjectName("rule")
        line.setFixedHeight(2)
        row.addWidget(line, 1)

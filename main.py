import sys
import logging
from PySide6.QtWidgets import QApplication
from vajra.ui.main_window import MainWindow

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def main():
    if sys.platform == "win32":
        # Give the taskbar its own group instead of using the Python host icon.
        from ctypes import windll
        windll.shell32.SetCurrentProcessExplicitAppUserModelID("Vajra.BiBootin")

    app = QApplication(sys.argv)
    app.setApplicationName("Vajra Bi-Bootin")
    app.setDesktopFileName("vajra-bi-bootin")
    app.setStyle("Fusion")
    window = MainWindow()
    app.setWindowIcon(window.windowIcon())
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
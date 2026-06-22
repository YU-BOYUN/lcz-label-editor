import sys

from PyQt5.QtWidgets import QApplication

from __version__ import __version__
from ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("LCZ Label Editor")
    app.setApplicationVersion(__version__)
    window = MainWindow()
    window.resize(1420, 900)
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()

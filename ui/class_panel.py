from PyQt5.QtCore import pyqtSignal
from PyQt5.QtGui import QColor
from PyQt5.QtWidgets import (
    QColorDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ui.i18n import translate


class ClassPanel(QWidget):
    add_class_requested = pyqtSignal()
    delete_class_requested = pyqtSignal(int)
    rename_class_requested = pyqtSignal(int, str)
    color_changed = pyqtSignal(int, tuple)
    merge_class_requested = pyqtSignal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.class_names = {}
        self.class_colors = {}
        self.lang = "en"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.title)
        self.table = QTableWidget(0, 4)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        layout.addWidget(self.table)
        buttons = QHBoxLayout()
        self.add_button = QPushButton()
        self.delete_button = QPushButton()
        self.rename_button = QPushButton()
        self.merge_button = QPushButton()
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.delete_button)
        buttons.addWidget(self.rename_button)
        buttons.addWidget(self.merge_button)
        layout.addLayout(buttons)
        self.add_button.clicked.connect(self.add_class_requested.emit)
        self.delete_button.clicked.connect(self._delete)
        self.rename_button.clicked.connect(self._rename)
        self.merge_button.clicked.connect(self._merge)
        self.table.cellDoubleClicked.connect(self._cell_double_clicked)
        self.set_language("en")

    def set_language(self, lang):
        self.lang = lang
        self.title.setText(translate(lang, "classes"))
        self.table.setHorizontalHeaderLabels(
            [translate(lang, "id"), translate(lang, "name"), translate(lang, "color"), translate(lang, "polygons")]
        )
        self.add_button.setText(translate(lang, "add"))
        self.delete_button.setText(translate(lang, "delete"))
        self.rename_button.setText(translate(lang, "rename"))
        self.merge_button.setText(translate(lang, "merge"))

    def set_classes(self, summary, names, colors):
        self.class_names = dict(names)
        self.class_colors = dict(colors)
        self.table.setRowCount(0)
        for row, class_id in enumerate(sorted(summary.keys())):
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(str(class_id)))
            self.table.setItem(row, 1, QTableWidgetItem(names.get(class_id, f"Class {class_id}")))
            color_item = QTableWidgetItem("")
            color = colors.get(class_id, (0, 0, 0))
            color_item.setBackground(QColor(*color))
            self.table.setItem(row, 2, color_item)
            self.table.setItem(row, 3, QTableWidgetItem(str(summary[class_id].get("polygons", 0))))
        self.table.resizeColumnsToContents()

    def selected_class_id(self):
        row = self.table.currentRow()
        if row < 0:
            return None
        return int(self.table.item(row, 0).text())

    def _delete(self):
        class_id = self.selected_class_id()
        if class_id is not None:
            self.delete_class_requested.emit(class_id)

    def _rename(self):
        class_id = self.selected_class_id()
        if class_id is None:
            return
        current = self.class_names.get(class_id, f"Class {class_id}")
        text, ok = QInputDialog.getText(
            self,
            translate(self.lang, "rename_class"),
            translate(self.lang, "class_name"),
            text=current,
        )
        if ok and text.strip():
            self.rename_class_requested.emit(class_id, text.strip())

    def _merge(self):
        class_id = self.selected_class_id()
        if class_id is None:
            return
        ids = sorted(self.class_names.keys())
        values = [str(v) for v in ids if v != class_id]
        if not values:
            return
        target, ok = QInputDialog.getItem(
            self,
            translate(self.lang, "merge_class"),
            translate(self.lang, "merge_to"),
            values,
            editable=False,
        )
        if ok:
            self.merge_class_requested.emit(class_id, int(target))

    def _cell_double_clicked(self, row, col):
        if col != 2:
            return
        class_id = int(self.table.item(row, 0).text())
        color = QColorDialog.getColor(QColor(*self.class_colors.get(class_id, (0, 0, 0))), self)
        if color.isValid():
            self.color_changed.emit(class_id, (color.red(), color.green(), color.blue()))

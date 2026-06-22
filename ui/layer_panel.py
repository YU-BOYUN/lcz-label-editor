from PyQt5.QtCore import pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ui.i18n import translate


class LayerPanel(QWidget):
    visibility_changed = pyqtSignal(str, bool)
    opacity_changed = pyqtSignal(str, float)
    editable_changed = pyqtSignal(str)
    layer_selected = pyqtSignal(str)
    order_changed = pyqtSignal(list)
    delete_layer_requested = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layers = {}
        self.lang = "en"
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        self.title = QLabel()
        self.title.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.title)
        self.list = QListWidget()
        layout.addWidget(self.list)
        controls = QHBoxLayout()
        self.up_button = QPushButton()
        self.down_button = QPushButton()
        self.delete_button = QPushButton("Delete")
        controls.addWidget(self.up_button)
        controls.addWidget(self.down_button)
        controls.addWidget(self.delete_button)
        layout.addLayout(controls)
        self.editable_combo = QComboBox()
        self.editable_label = QLabel()
        layout.addWidget(self.editable_label)
        layout.addWidget(self.editable_combo)
        self.editable_combo.currentTextChanged.connect(self.editable_changed.emit)
        self.list.currentRowChanged.connect(self._selection_changed)
        self.up_button.clicked.connect(lambda: self._move_selected(-1))
        self.down_button.clicked.connect(lambda: self._move_selected(1))
        self.delete_button.clicked.connect(self._delete_selected)
        self.set_language("en")

    def set_language(self, lang):
        self.lang = lang
        self.title.setText(translate(lang, "layers"))
        self.up_button.setText(translate(lang, "up"))
        self.down_button.setText(translate(lang, "down"))
        self.delete_button.setText(translate(lang, "delete"))
        self.editable_label.setText(translate(lang, "editable_label"))

    def add_layer(self, layer_id, name, opacity=1.0, editable=False):
        item = QListWidgetItem()
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(2, 2, 2, 2)
        visible = QCheckBox()
        visible.setChecked(True)
        label = QLabel(name)
        label.setMinimumWidth(84)
        alpha = QDoubleSpinBox()
        alpha.setRange(0.0, 1.0)
        alpha.setSingleStep(0.05)
        alpha.setValue(opacity)
        alpha.setDecimals(2)
        row.addWidget(visible)
        row.addWidget(label)
        row.addWidget(alpha)
        item.setSizeHint(widget.sizeHint())
        self.list.addItem(item)
        self.list.setItemWidget(item, widget)
        item.setData(32, layer_id)
        self.layers[layer_id] = {"item": item, "name": name, "widget": widget}
        visible.toggled.connect(lambda checked, lid=layer_id: self.visibility_changed.emit(lid, checked))
        alpha.valueChanged.connect(lambda value, lid=layer_id: self.opacity_changed.emit(lid, float(value)))
        if editable:
            self.editable_combo.addItem(layer_id)
        self.list.setCurrentItem(item)

    def layer_order(self):
        return [self.list.item(i).data(32) for i in range(self.list.count())]

    def _selection_changed(self, row):
        if row < 0:
            return
        layer_id = self.list.item(row).data(32)
        if layer_id:
            self.layer_selected.emit(layer_id)

    def _move_selected(self, delta):
        row = self.list.currentRow()
        new_row = row + delta
        if row < 0 or new_row < 0 or new_row >= self.list.count():
            return
        item = self.list.item(row)
        layer_id = item.data(32)
        info = self.layers.get(layer_id)
        widget = info.get("widget") if info else self.list.itemWidget(item)
        if widget is not None:
            self.list.removeItemWidget(item)
        item = self.list.takeItem(row)
        self.list.insertItem(new_row, item)
        if widget is not None:
            self.list.setItemWidget(item, widget)
        if info is not None:
            info["item"] = item
            info["widget"] = widget
        self.list.setCurrentRow(new_row)
        self.layer_selected.emit(layer_id)
        self.order_changed.emit(self.layer_order())

    def _delete_selected(self):
        row = self.list.currentRow()
        if row < 0:
            return
        layer_id = self.list.item(row).data(32)
        if layer_id:
            self.delete_layer_requested.emit(layer_id)

    def remove_layer(self, layer_id):
        info = self.layers.pop(layer_id, None)
        if not info:
            return
        row = self.list.row(info["item"])
        if row >= 0:
            self.list.removeItemWidget(info["item"])
            self.list.takeItem(row)
        index = self.editable_combo.findText(layer_id)
        if index >= 0:
            self.editable_combo.removeItem(index)
        if self.list.count() > 0:
            self.list.setCurrentRow(min(row, self.list.count() - 1))
        self.order_changed.emit(self.layer_order())

    def clear(self):
        self.layers.clear()
        self.list.clear()
        self.editable_combo.clear()

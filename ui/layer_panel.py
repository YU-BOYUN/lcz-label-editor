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
        self.order = []
        self.lang = "en"
        self._rebuilding = False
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
        self.delete_button = QPushButton()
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
        if layer_id not in self.layers:
            self.order.append(layer_id)
        self.layers[layer_id] = {
            "name": name,
            "opacity": float(opacity),
            "visible": True,
            "editable": bool(editable),
        }
        self._rebuild_list(selected_layer_id=layer_id)
        self._rebuild_editable_combo()

    def layer_order(self):
        return list(self.order)

    def _make_row_widget(self, layer_id):
        info = self.layers[layer_id]
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(2, 2, 2, 2)
        visible = QCheckBox()
        visible.setChecked(info["visible"])
        label = QLabel(info["name"])
        label.setMinimumWidth(120)
        alpha = QDoubleSpinBox()
        alpha.setRange(0.0, 1.0)
        alpha.setSingleStep(0.05)
        alpha.setValue(info["opacity"])
        alpha.setDecimals(2)
        row.addWidget(visible)
        row.addWidget(label, 1)
        row.addWidget(alpha)
        visible.toggled.connect(lambda checked, lid=layer_id: self._set_visible(lid, checked))
        alpha.valueChanged.connect(lambda value, lid=layer_id: self._set_opacity(lid, value))
        return widget

    def _rebuild_list(self, selected_layer_id=None):
        self._rebuilding = True
        self.list.clear()
        selected_row = -1
        for row, layer_id in enumerate(self.order):
            if layer_id not in self.layers:
                continue
            item = QListWidgetItem()
            item.setData(32, layer_id)
            widget = self._make_row_widget(layer_id)
            item.setSizeHint(widget.sizeHint())
            self.list.addItem(item)
            self.list.setItemWidget(item, widget)
            if layer_id == selected_layer_id:
                selected_row = row
        self._rebuilding = False
        if selected_row >= 0:
            self.list.setCurrentRow(selected_row)
        elif self.list.count() > 0:
            self.list.setCurrentRow(0)

    def _rebuild_editable_combo(self):
        current = self.editable_combo.currentText()
        self.editable_combo.blockSignals(True)
        self.editable_combo.clear()
        for layer_id in self.order:
            info = self.layers.get(layer_id)
            if info and info["editable"]:
                self.editable_combo.addItem(layer_id)
        index = self.editable_combo.findText(current)
        if index >= 0:
            self.editable_combo.setCurrentIndex(index)
        self.editable_combo.blockSignals(False)

    def _set_visible(self, layer_id, visible):
        if layer_id in self.layers:
            self.layers[layer_id]["visible"] = bool(visible)
        self.visibility_changed.emit(layer_id, bool(visible))

    def _set_opacity(self, layer_id, opacity):
        if layer_id in self.layers:
            self.layers[layer_id]["opacity"] = float(opacity)
        self.opacity_changed.emit(layer_id, float(opacity))

    def _selection_changed(self, row):
        if self._rebuilding or row < 0:
            return
        item = self.list.item(row)
        if item is None:
            return
        layer_id = item.data(32)
        if layer_id:
            self.layer_selected.emit(layer_id)

    def _move_selected(self, delta):
        row = self.list.currentRow()
        new_row = row + delta
        if row < 0 or new_row < 0 or new_row >= len(self.order):
            return
        layer_id = self.order[row]
        self.order.pop(row)
        self.order.insert(new_row, layer_id)
        self._rebuild_list(selected_layer_id=layer_id)
        self.order_changed.emit(self.layer_order())
        self.layer_selected.emit(layer_id)

    def _delete_selected(self):
        row = self.list.currentRow()
        if row < 0 or row >= len(self.order):
            return
        layer_id = self.order[row]
        if layer_id:
            self.delete_layer_requested.emit(layer_id)

    def remove_layer(self, layer_id):
        if layer_id not in self.layers:
            return
        try:
            row = self.order.index(layer_id)
        except ValueError:
            row = 0
        self.layers.pop(layer_id, None)
        self.order = [lid for lid in self.order if lid != layer_id]
        selected = self.order[min(row, len(self.order) - 1)] if self.order else None
        self._rebuild_list(selected_layer_id=selected)
        self._rebuild_editable_combo()
        self.order_changed.emit(self.layer_order())
        if selected:
            self.layer_selected.emit(selected)

    def clear(self):
        self.layers.clear()
        self.order.clear()
        self.list.clear()
        self.editable_combo.clear()

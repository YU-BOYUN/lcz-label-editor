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
        controls.addWidget(self.up_button)
        controls.addWidget(self.down_button)
        layout.addLayout(controls)
        self.editable_combo = QComboBox()
        self.editable_label = QLabel()
        layout.addWidget(self.editable_label)
        layout.addWidget(self.editable_combo)
        self.editable_combo.currentTextChanged.connect(self.editable_changed.emit)
        self.set_language("en")

    def set_language(self, lang):
        self.lang = lang
        self.title.setText(translate(lang, "layers"))
        self.up_button.setText(translate(lang, "up"))
        self.down_button.setText(translate(lang, "down"))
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
        self.layers[layer_id] = {"item": item, "name": name}
        visible.toggled.connect(lambda checked, lid=layer_id: self.visibility_changed.emit(lid, checked))
        alpha.valueChanged.connect(lambda value, lid=layer_id: self.opacity_changed.emit(lid, float(value)))
        if editable:
            self.editable_combo.addItem(layer_id)

    def clear(self):
        self.layers.clear()
        self.list.clear()
        self.editable_combo.clear()

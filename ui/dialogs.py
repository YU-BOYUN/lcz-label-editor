from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLabel,
    QSpinBox,
)

from ui.i18n import translate


class ClassSelectDialog(QDialog):
    def __init__(self, class_ids, current=None, parent=None, lang="en"):
        super().__init__(parent)
        self.setWindowTitle(translate(lang, "class_select_title"))
        layout = QFormLayout(self)
        self.combo = QComboBox()
        for class_id in sorted(class_ids):
            self.combo.addItem(f"Class {class_id}", int(class_id))
        if current is not None:
            index = self.combo.findData(int(current))
            if index >= 0:
                self.combo.setCurrentIndex(index)
        layout.addRow(QLabel(translate(lang, "class_id")), self.combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def class_id(self):
        return int(self.combo.currentData())


class AddClassDialog(QDialog):
    def __init__(self, parent=None, lang="en"):
        super().__init__(parent)
        self.setWindowTitle(translate(lang, "add_class_title"))
        layout = QFormLayout(self)
        self.spin = QSpinBox()
        self.spin.setRange(0, 25)
        layout.addRow(translate(lang, "class_id"), self.spin)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def class_id(self):
        return int(self.spin.value())


def ask_text(parent, title, label, value):
    text, ok = QInputDialog.getText(parent, title, label, text=value)
    return (text, ok)

from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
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


class OnlineBasemapDialog(QDialog):
    def __init__(self, providers, parent=None, lang="en"):
        super().__init__(parent)
        self.providers = providers
        self.setWindowTitle(translate(lang, "add_online_basemap"))
        layout = QFormLayout(self)
        self.provider_combo = QComboBox()
        for key, provider in providers.items():
            self.provider_combo.addItem(provider.name, key)
        self.zoom_spin = QSpinBox()
        self.zoom_spin.setRange(1, 21)
        self.zoom_spin.setValue(17)
        self.token_edit = QLineEdit()
        self.token_edit.setEchoMode(QLineEdit.Password)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://.../{z}/{x}/{y}...")
        layout.addRow(translate(lang, "basemap_provider"), self.provider_combo)
        layout.addRow(translate(lang, "basemap_zoom"), self.zoom_spin)
        layout.addRow(translate(lang, "basemap_token"), self.token_edit)
        layout.addRow(translate(lang, "basemap_custom_url"), self.url_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def values(self):
        return {
            "provider_key": self.provider_combo.currentData(),
            "zoom": int(self.zoom_spin.value()),
            "token": self.token_edit.text().strip(),
            "url_template": self.url_edit.text().strip(),
        }

from PyQt5.QtCore import QUrl
from PyQt5.QtGui import QDesktopServices
from PyQt5.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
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
        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        self.token_label = QLabel(translate(lang, "basemap_token"))
        self.url_label = QLabel(translate(lang, "basemap_custom_url"))
        self.key_button = QPushButton(translate(lang, "basemap_get_key"))
        layout.addRow(translate(lang, "basemap_provider"), self.provider_combo)
        layout.addRow(translate(lang, "basemap_zoom"), self.zoom_spin)
        layout.addRow(self.token_label, self.token_edit)
        layout.addRow(self.url_label, self.url_edit)
        layout.addRow(self.key_button)
        layout.addRow(self.hint_label)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)
        self.provider_combo.currentIndexChanged.connect(lambda: self._update_provider_fields(lang))
        self.key_button.clicked.connect(self._open_key_page)
        self._update_provider_fields(lang)

    def _update_provider_fields(self, lang):
        key = self.provider_combo.currentData()
        provider = self.providers.get(key)
        needs_token = bool(provider and provider.requires_token)
        is_custom = key == "custom_xyz"
        self.token_label.setVisible(needs_token)
        self.token_edit.setVisible(needs_token)
        self.url_label.setVisible(is_custom)
        self.url_edit.setVisible(is_custom)
        self.key_button.setVisible(bool(provider and provider.key_url))
        if needs_token:
            self.hint_label.setText(translate(lang, "basemap_token_hint"))
        elif is_custom:
            self.hint_label.setText(translate(lang, "basemap_custom_hint"))
        else:
            self.hint_label.setText(translate(lang, "basemap_no_token_hint"))

    def _open_key_page(self):
        provider = self.providers.get(self.provider_combo.currentData())
        if provider and provider.key_url:
            QDesktopServices.openUrl(QUrl(provider.key_url))

    def values(self):
        return {
            "provider_key": self.provider_combo.currentData(),
            "zoom": int(self.zoom_spin.value()),
            "token": self.token_edit.text().strip(),
            "url_template": self.url_edit.text().strip(),
        }

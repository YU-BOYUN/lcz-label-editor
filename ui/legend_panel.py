from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from ui.i18n import translate


class LegendPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.lang = "en"
        self.selected_layer_id = None
        root = QVBoxLayout(self)
        root.setContentsMargins(8, 8, 8, 8)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.content = QWidget()
        self.layout = QVBoxLayout(self.content)
        self.layout.setAlignment(Qt.AlignTop)
        self.scroll.setWidget(self.content)
        root.addWidget(self.scroll)

    def set_language(self, lang):
        self.lang = lang

    def set_legend(self, legend, selected_layer_id=None):
        self.selected_layer_id = selected_layer_id
        self._clear()
        for section in legend:
            self._add_section(section)
        self.layout.addStretch(1)

    def _clear(self):
        while self.layout.count():
            item = self.layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def _add_section(self, section):
        frame = QFrame()
        frame.setFrameShape(QFrame.StyledPanel)
        if section.get("layer_id") == self.selected_layer_id:
            frame.setStyleSheet("QFrame { background: #e8f1ff; border: 1px solid #4f8cff; border-radius: 4px; }")
        else:
            frame.setStyleSheet("QFrame { background: #ffffff; border: 1px solid #d8dde6; border-radius: 4px; }")
        box = QVBoxLayout(frame)
        box.setContentsMargins(8, 6, 8, 6)
        title = QLabel(section.get("title", ""))
        title.setStyleSheet("font-weight: 600;")
        box.addWidget(title)
        for line in section.get("lines", []):
            box.addWidget(QLabel(line))
        for row in section.get("classes", []):
            box.addWidget(self._class_row(row))
        if section.get("colorbar"):
            bar = QLabel("")
            bar.setFixedHeight(14)
            bar.setStyleSheet(self._colorbar_style(section["colorbar"]))
            box.addWidget(bar)
        self.layout.addWidget(frame)

    def _class_row(self, row):
        widget = QWidget()
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 1, 0, 1)
        color = row.get("color", (180, 180, 180))
        swatch = QLabel("")
        swatch.setFixedSize(14, 14)
        swatch.setStyleSheet(f"background: rgb({color[0]}, {color[1]}, {color[2]}); border: 1px solid #555;")
        text = QLabel(row.get("text", ""))
        layout.addWidget(swatch)
        layout.addWidget(text, 1)
        return widget

    def _colorbar_style(self, name):
        gradients = {
            "gray": "#111, #eee",
            "viridis": "#440154, #31688e, #35b779, #fde725",
            "plasma": "#0d0887, #9c179e, #ed7953, #f0f921",
            "terrain": "#2563eb, #22c55e, #facc15, #a16207, #f8fafc",
            "jet": "#000080, #0000ff, #00ffff, #ffff00, #ff0000",
            "hot": "#000, #b91c1c, #f97316, #fde68a, #fff",
            "cool": "#00ffff, #ff00ff",
        }
        stops = gradients.get(str(name).lower(), gradients["gray"])
        return f"background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {stops.split(',')[0].strip()}, stop:1 {stops.split(',')[-1].strip()}); border: 1px solid #777;"

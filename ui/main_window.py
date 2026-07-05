import copy
from pathlib import Path

import numpy as np
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QAction,
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFileDialog,
    QLabel,
    QDoubleSpinBox,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)
from shapely.geometry import Polygon, box
from shapely.ops import unary_union

from __version__ import __version__
from core.geometry_clean import clean_geometry, polygonal_parts
from core.edit_tools import (
    find_polygon_at,
)
from core.export import export_png, export_tiff, export_vector, prepare_polygons_for_export, rasterize_polygons
from core.online_basemap import PROVIDERS as BASEMAP_PROVIDERS, OnlineBasemapError, render_online_basemap
from core.raster_io import RasterError, read_auxiliary_raster, read_base_image, read_label
from core.renderer import label_to_rgba, render_aux_rgb, render_aux_single, stretch_rgb
from core.vectorize import LabelPolygon, label_extent_polygon, vectorize_label, vertex_count
from data.color_table import color_for_class
from ui.canvas import MapCanvas
from ui.class_panel import ClassPanel
from ui.dialogs import AddClassDialog, ClassSelectDialog, OnlineBasemapDialog
from ui.i18n import translate
from ui.layer_panel import LayerPanel
from ui.legend_panel import LegendPanel


class MainWindow(QMainWindow):
    HISTORY_LIMIT = 30

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"LCZ Label Editor v{__version__}")
        self.base = None
        self.base_display = None
        self.label = None
        self.label_path = None
        self.label_profile = None
        self.polygons = []
        self.selected_polygon = None
        self.class_names = {}
        self.class_colors = {}
        self.overlay_alpha = 130
        self.enhance_enabled = True
        self.simplify_tolerance = 0.75
        self.max_vertices = 500
        self.lang = "en"
        self.undo_stack = []
        self.redo_stack = []
        self.selected_vertex_index = None
        self.auxiliary_layers = {}
        self.reference_layers = {}
        self.online_basemap_layers = {}
        self.layer_counter = 1
        self.next_polygon_id = 1
        self.identify_previous_mode = "select"

        self.canvas = MapCanvas()
        self.layer_panel = LayerPanel()
        self.class_panel = ClassPanel()
        self.legend_panel = LegendPanel()
        self.current_layer_id = None
        self._build_ui()
        self._connect()
        self.apply_language()
        self._update_edit_actions()

    def tr_text(self, key, **kwargs):
        return translate(self.lang, key, **kwargs)

    def _build_ui(self):
        self._build_menu()
        self._build_toolbar()
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(self.layer_panel)
        self.lower_tabs = QTabWidget()
        self.lower_tabs.addTab(self.class_panel, "")
        self.lower_tabs.addTab(self.legend_panel, "")
        left_layout.addWidget(self.lower_tabs, 1)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(10, 10, 10, 10)
        self.side_title = QLabel()
        self.side_title.setStyleSheet("font-weight: 600;")
        right_layout.addWidget(self.side_title)
        self.opacity_label = QLabel()
        right_layout.addWidget(self.opacity_label)
        self.alpha_slider = QSlider(Qt.Horizontal)
        self.alpha_slider.setRange(0, 255)
        self.alpha_slider.setValue(self.overlay_alpha)
        right_layout.addWidget(self.alpha_slider)
        self.simplify_label = QLabel()
        right_layout.addWidget(self.simplify_label)
        self.simplify_spin = QDoubleSpinBox()
        self.simplify_spin.setRange(0.0, 8.0)
        self.simplify_spin.setSingleStep(0.25)
        self.simplify_spin.setDecimals(2)
        self.simplify_spin.setValue(self.simplify_tolerance)
        right_layout.addWidget(self.simplify_spin)
        self.max_vertices_label = QLabel()
        right_layout.addWidget(self.max_vertices_label)
        self.max_vertices_spin = QSpinBox()
        self.max_vertices_spin.setRange(50, 2000)
        self.max_vertices_spin.setSingleStep(50)
        self.max_vertices_spin.setValue(self.max_vertices)
        right_layout.addWidget(self.max_vertices_spin)
        self.enhance_button = QPushButton()
        right_layout.addWidget(self.enhance_button)
        self.export_tiff_button = QPushButton()
        self.export_png_button = QPushButton()
        self.export_vector_button = QPushButton()
        right_layout.addWidget(self.export_tiff_button)
        right_layout.addWidget(self.export_png_button)
        right_layout.addWidget(self.export_vector_button)
        self.symbology_title = QLabel()
        self.symbology_title.setStyleSheet("font-weight: 600;")
        right_layout.addWidget(self.symbology_title)
        self.symbology_widget = QWidget()
        self.symbology_layout = QVBoxLayout(self.symbology_widget)
        self.symbology_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.symbology_widget)
        right_layout.addStretch(1)

        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(self.canvas)
        splitter.addWidget(right)
        splitter.setSizes([280, 900, 230])
        self.setCentralWidget(splitter)
        status = QStatusBar()
        self.identify_value_label = QLabel()
        self.identify_value_label.setMinimumWidth(360)
        self.identify_value_label.setAlignment(Qt.AlignCenter)
        status.addPermanentWidget(self.identify_value_label, 1)
        self.setStatusBar(status)

    def _build_menu(self):
        self.file_menu = self.menuBar().addMenu("")
        self.open_base_action = QAction(self)
        self.open_label_action = QAction(self)
        self.add_aux_action = QAction(self)
        self.add_ref_action = QAction(self)
        self.export_tiff_menu_action = QAction(self)
        self.export_png_menu_action = QAction(self)
        self.export_vector_menu_action = QAction(self)
        self.file_menu.addAction(self.open_base_action)
        self.file_menu.addAction(self.open_label_action)
        self.file_menu.addAction(self.add_aux_action)
        self.file_menu.addAction(self.add_ref_action)
        self.file_menu.addSeparator()
        self.file_menu.addAction(self.export_tiff_menu_action)
        self.file_menu.addAction(self.export_png_menu_action)
        self.file_menu.addAction(self.export_vector_menu_action)
        self.open_base_action.triggered.connect(self.open_base_image)
        self.open_label_action.triggered.connect(self.open_label)
        self.add_aux_action.triggered.connect(self.add_auxiliary_raster)
        self.add_ref_action.triggered.connect(self.add_reference_label)
        self.export_tiff_menu_action.triggered.connect(self.export_as_tiff)
        self.export_png_menu_action.triggered.connect(self.export_as_png)
        self.export_vector_menu_action.triggered.connect(self.export_as_vector)

        self.basemap_menu = self.menuBar().addMenu("")
        self.add_online_basemap_action = QAction(self)
        self.basemap_menu.addAction(self.add_online_basemap_action)
        self.add_online_basemap_action.triggered.connect(self.add_online_basemap)

        self.language_menu = self.menuBar().addMenu("")
        self.english_action = QAction(self)
        self.chinese_action = QAction(self)
        self.english_action.triggered.connect(lambda: self.set_language("en"))
        self.chinese_action.triggered.connect(lambda: self.set_language("zh"))
        self.language_menu.addAction(self.english_action)
        self.language_menu.addAction(self.chinese_action)

        self.help_menu = self.menuBar().addMenu("")
        self.shortcuts_action = QAction(self)
        self.help_menu.addAction(self.shortcuts_action)
        self.shortcuts_action.triggered.connect(self.show_shortcuts)

    def _build_toolbar(self):
        toolbar = QToolBar("Edit Tools")
        self.addToolBar(Qt.TopToolBarArea, toolbar)
        self.tool_actions = {}
        for key, mode in [
            ("select", "select"),
            ("draw_polygon", "draw"),
            ("edit", "edit"),
            ("move_vertex", "move_vertex"),
            ("move_edge", "move_edge"),
            ("add_vertex", "add_vertex"),
            ("delete_vertex", "delete_vertex"),
            ("delete_polygon", "delete_polygon"),
        ]:
            action = QAction(self)
            action.setData(key)
            action.setCheckable(True)
            action.triggered.connect(lambda checked, m=mode: self._set_mode(m))
            toolbar.addAction(action)
            self.tool_actions[mode] = action
        toolbar.addSeparator()
        self.undo_action = QAction(self)
        self.redo_action = QAction(self)
        self.delete_action = QAction(self)
        self.export_action = QAction(self)
        self.identify_action = QAction("i", self)
        self.identify_action.setCheckable(True)
        self.identify_action.setToolTip("Identify")
        self.undo_action.setShortcut("Ctrl+Z")
        self.redo_action.setShortcuts(["Ctrl+Y", "Ctrl+Shift+Z"])
        self.delete_action.setShortcut("Ctrl+X")
        toolbar.addAction(self.identify_action)
        toolbar.addSeparator()
        toolbar.addAction(self.undo_action)
        toolbar.addAction(self.redo_action)
        toolbar.addAction(self.delete_action)
        toolbar.addAction(self.export_action)
        self.tool_actions["select"].setChecked(True)

    def _connect(self):
        self.canvas.polygon_clicked.connect(self.select_polygon_at)
        self.canvas.polygon_double_clicked.connect(self.change_polygon_class_at)
        self.canvas.draw_finished.connect(self.finish_draw_polygon)
        self.canvas.delete_pressed.connect(self.handle_delete_key)
        self.canvas.cancel_pressed.connect(lambda: self._set_mode("select"))
        self.canvas.draw_limit_reached.connect(lambda: self._error(self.tr_text("too_many_vertices")))
        self.canvas.geometry_committed.connect(self.commit_geometry_edit)
        self.canvas.add_vertex_requested.connect(self.add_vertex_at)
        self.canvas.delete_vertex_requested.connect(self.delete_vertex_at)
        self.canvas.vertex_selected.connect(self.set_selected_vertex)
        self.canvas.identify_requested.connect(self.identify_at)
        self.canvas.mouse_position.connect(lambda x, y: self.statusBar().showMessage(f"x={x:.1f}, y={y:.1f}"))
        self.layer_panel.visibility_changed.connect(self.canvas.set_layer_visible)
        self.layer_panel.opacity_changed.connect(self.set_layer_opacity)
        self.layer_panel.layer_selected.connect(self.show_layer_symbology)
        self.layer_panel.order_changed.connect(self.canvas.set_layer_order)
        self.layer_panel.order_changed.connect(lambda order: self.refresh_legend())
        self.layer_panel.delete_layer_requested.connect(self.delete_display_layer)
        self.alpha_slider.valueChanged.connect(self._set_overlay_alpha)
        self.simplify_spin.valueChanged.connect(self._set_simplify_tolerance)
        self.enhance_button.clicked.connect(self._toggle_enhance)
        self.export_tiff_button.clicked.connect(self.export_as_tiff)
        self.export_png_button.clicked.connect(self.export_as_png)
        self.export_vector_button.clicked.connect(self.export_as_vector)
        self.undo_action.triggered.connect(self.undo)
        self.redo_action.triggered.connect(self.redo)
        self.delete_action.triggered.connect(self.handle_delete_key)
        self.export_action.triggered.connect(self.export_as_tiff)
        self.identify_action.triggered.connect(self._toggle_identify)
        self.class_panel.add_class_requested.connect(self.add_class)
        self.class_panel.delete_class_requested.connect(self.delete_class)
        self.class_panel.rename_class_requested.connect(self.rename_class)
        self.class_panel.color_changed.connect(self.change_class_color)
        self.class_panel.merge_class_requested.connect(self.merge_class)
        self.max_vertices_spin.valueChanged.connect(self._set_max_vertices)

    def set_language(self, lang):
        self.lang = lang
        self.apply_language()

    def apply_language(self):
        self.setWindowTitle(self.tr_text("app_title", version=__version__))
        self.file_menu.setTitle(self.tr_text("file"))
        self.basemap_menu.setTitle(self.tr_text("basemap"))
        self.language_menu.setTitle(self.tr_text("language"))
        self.help_menu.setTitle(self.tr_text("help"))
        self.open_base_action.setText(self.tr_text("open_base"))
        self.open_label_action.setText(self.tr_text("open_label"))
        self.add_aux_action.setText(self.tr_text("add_aux_raster"))
        self.add_ref_action.setText(self.tr_text("add_ref_label"))
        self.add_online_basemap_action.setText(self.tr_text("add_online_basemap"))
        self.export_tiff_menu_action.setText(self.tr_text("export_tiff"))
        self.export_png_menu_action.setText(self.tr_text("export_png"))
        self.export_vector_menu_action.setText(self.tr_text("export_vector"))
        self.english_action.setText(self.tr_text("english"))
        self.chinese_action.setText(self.tr_text("chinese"))
        self.shortcuts_action.setText(self.tr_text("shortcut_keys"))
        for mode, action in self.tool_actions.items():
            key = action.data()
            action.setText(self.tr_text(key))
        self.undo_action.setText(self.tr_text("undo"))
        self.redo_action.setText(self.tr_text("redo"))
        self.delete_action.setText(self.tr_text("delete"))
        self.export_action.setText(self.tr_text("export"))
        self.identify_action.setText(self.tr_text("identify"))
        self.identify_action.setToolTip(self.tr_text("identify_tooltip"))
        self.side_title.setText(self.tr_text("symbology_export"))
        self.opacity_label.setText(self.tr_text("label_opacity"))
        self.simplify_label.setText(self.tr_text("simplify_tolerance"))
        self.max_vertices_label.setText(self.tr_text("max_vertices"))
        self.enhance_button.setText(self.tr_text("rgb_on") if self.enhance_enabled else self.tr_text("rgb_off"))
        self.export_tiff_button.setText(self.tr_text("export_tiff_btn"))
        self.export_png_button.setText(self.tr_text("export_png_btn"))
        self.export_vector_button.setText(self.tr_text("export_vector_btn"))
        self.symbology_title.setText(self.tr_text("layer_symbology"))
        self.layer_panel.set_language(self.lang)
        self.class_panel.set_language(self.lang)
        self.legend_panel.set_language(self.lang)
        self.lower_tabs.setTabText(0, self.tr_text("class_editor"))
        self.lower_tabs.setTabText(1, self.tr_text("layer_legend"))
        self.refresh_legend()

    def refresh_legend(self):
        if not hasattr(self, "legend_panel"):
            return
        legend = []
        for layer_id in self.layer_panel.layer_order():
            if layer_id == "Base Image" and self.base is not None:
                legend.append(
                    {
                        "layer_id": layer_id,
                        "title": "Base Image",
                        "lines": [f"{self.tr_text('rgb')}: 3 / 2 / 1", f"{self.tr_text('stretch')}: 2%–98%"],
                    }
                )
            elif layer_id == "Label" and self.polygons:
                summary = self.polygon_class_summary()
                rows = []
                for cid in sorted(summary.keys()):
                    rows.append(
                        {
                            "color": self.class_colors.get(cid, color_for_class(cid)),
                            "text": f"{cid}  {self.class_names.get(cid, f'Class {cid}')}  ({summary[cid].get('polygons', 0)})",
                        }
                    )
                legend.append({"layer_id": layer_id, "title": self.tr_text("editable_label_layer"), "classes": rows})
            elif layer_id in self.reference_layers:
                ref = self.reference_layers[layer_id]
                settings = ref["settings"]
                rows = []
                classes = sorted([int(v) for v in np.unique(ref["data"].array)])
                for cid in classes:
                    name = self.class_names.get(cid, f"Class {cid}")
                    if cid in settings.get("unknown", []):
                        name = self.tr_text("unknown_class")
                    color = self.class_colors.get(cid) if settings.get("sync", True) and cid in self.class_colors else settings["colors"].get(cid, color_for_class(cid))
                    rows.append({"color": color, "text": f"{cid}  {name}"})
                legend.append(
                    {
                        "layer_id": layer_id,
                        "title": f"{self.tr_text('reference_label_layer')}: {ref['name']}",
                        "classes": rows,
                    }
                )
            elif layer_id in self.auxiliary_layers:
                aux = self.auxiliary_layers[layer_id]
                data = aux["data"].array
                s = aux["settings"]
                if s.get("display_mode", "rgb") == "rgb" and data.shape[0] >= 3:
                    lines = [
                        f"{self.tr_text('display_mode')}: RGB",
                        f"{self.tr_text('rgb')}: {s['red']} / {s['green']} / {s['blue']}",
                        f"{self.tr_text('stretch')}: {s['stretch']}",
                    ]
                    colorbar = None
                else:
                    band = int(s.get("single_band", 1))
                    lines = [
                        f"{self.tr_text('display_mode')}: {self.tr_text('single_band')}",
                        f"{self.tr_text('band')}: {band}",
                        f"{self.tr_text('colormap')}: {s['colormap']}",
                        f"{self.tr_text('stretch')}: {s['stretch']}",
                        f"{self.tr_text('min_value')}: {s.get('vmin') if s.get('vmin') is not None else float(np.nanmin(data[band - 1])):.3g}",
                        f"{self.tr_text('max_value')}: {s.get('vmax') if s.get('vmax') is not None else float(np.nanmax(data[band - 1])):.3g}",
                    ]
                    colorbar = s["colormap"]
                legend.append(
                    {
                        "layer_id": layer_id,
                        "title": f"{self.tr_text('auxiliary_raster_layer')}: {aux['name']}",
                        "lines": lines,
                        "colorbar": colorbar,
                    }
                )
            elif layer_id in self.online_basemap_layers:
                basemap = self.online_basemap_layers[layer_id]
                s = basemap["settings"]
                provider = BASEMAP_PROVIDERS.get(s["provider_key"])
                provider_name = provider.name if provider else s["provider_key"]
                legend.append(
                    {
                        "layer_id": layer_id,
                        "title": f"{self.tr_text('online_basemap_layer')}: {basemap['name']}",
                        "lines": [
                            f"{self.tr_text('basemap_provider')}: {provider_name}",
                            f"{self.tr_text('basemap_zoom')}: {s['zoom']}",
                            f"{self.tr_text('opacity')}: {s['opacity']:.2f}",
                        ],
                    }
                )
        self.legend_panel.set_legend(legend, selected_layer_id=self.current_layer_id)

    def _set_mode(self, mode):
        if hasattr(self, "identify_action"):
            self.identify_action.setChecked(False)
        if mode == "delete_polygon":
            self.delete_selected_polygon()
            mode = "edit"
        for key, action in self.tool_actions.items():
            action.setChecked(key == mode)
        self.canvas.set_mode(mode)
        self._update_edit_actions()
        messages = {
            "draw": self.tr_text("draw_status"),
            "move_vertex": self.tr_text("move_vertex_status"),
            "move_edge": self.tr_text("move_edge_status"),
            "add_vertex": self.tr_text("add_vertex_status"),
            "delete_vertex": self.tr_text("delete_vertex_status"),
            "edit": self.tr_text("edit_status"),
        }
        self.statusBar().showMessage(messages.get(mode, self.tr_text("select_status")))

    def _toggle_identify(self, checked):
        if checked:
            self.identify_previous_mode = self.canvas.mode if self.canvas.mode != "identify" else "select"
            for action in self.tool_actions.values():
                action.setChecked(False)
            self.canvas.set_mode("identify")
            self.statusBar().showMessage(self.tr_text("identify_status"))
            return
        self._set_mode(self.identify_previous_mode or "select")

    def _update_edit_actions(self):
        edit_enabled = self.tool_actions.get("edit", QAction()).isChecked() or self.canvas.mode in {
            "move_vertex",
            "move_edge",
            "add_vertex",
            "delete_vertex",
        }
        for key in ["move_vertex", "move_edge", "add_vertex", "delete_vertex"]:
            self.tool_actions[key].setEnabled(edit_enabled)
        self.undo_action.setEnabled(bool(self.undo_stack))
        self.redo_action.setEnabled(bool(self.redo_stack))

    def _snapshot(self):
        return {
            "label": self.label.copy() if self.label is not None else None,
            "polygons": copy.deepcopy(self.polygons),
            "class_names": copy.deepcopy(self.class_names),
            "class_colors": copy.deepcopy(self.class_colors),
            "selected_id": self.selected_polygon.polygon_id if self.selected_polygon else None,
        }

    def _push_undo(self):
        self.undo_stack.append(self._snapshot())
        if len(self.undo_stack) > self.HISTORY_LIMIT:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self._update_edit_actions()

    def _restore_snapshot(self, snapshot):
        self.label = snapshot["label"].copy() if snapshot["label"] is not None else None
        self.class_names = copy.deepcopy(snapshot["class_names"])
        self.class_colors = copy.deepcopy(snapshot["class_colors"])
        self.selected_polygon = None
        self.selected_vertex_index = None
        if self.label is not None:
            self.polygons = copy.deepcopy(snapshot.get("polygons", []))
            if not self.polygons:
                self.polygons = vectorize_label(
                    self.label,
                    simplify_tolerance=self.simplify_tolerance,
                    max_vertices=self.max_vertices,
                )
            self._sync_next_polygon_id()
            selected_id = snapshot.get("selected_id")
            self.selected_polygon = next((p for p in self.polygons if p.polygon_id == selected_id), None)
        self.refresh_label_views()
        self._update_edit_actions()

    def _sync_next_polygon_id(self):
        self.next_polygon_id = max([int(p.polygon_id) for p in self.polygons], default=0) + 1

    def _new_polygon_id(self):
        polygon_id = self.next_polygon_id
        self.next_polygon_id += 1
        return polygon_id

    def _split_geometry_parts(self, geometry, min_area=1.0):
        return polygonal_parts(geometry, min_area=min_area)

    def _clean_edit_geometry(self, geometry):
        cleaned = clean_geometry(
            geometry,
            simplify_tolerance=min(self.simplify_tolerance, 1.5),
            max_vertices=self.max_vertices,
            eps=0.25,
        )
        parts = polygonal_parts(cleaned, min_area=0.1)
        if parts:
            cleaned = unary_union(parts)
        if not cleaned.is_valid:
            cleaned = cleaned.buffer(0)
            parts = polygonal_parts(cleaned, min_area=0.1)
            if parts:
                cleaned = unary_union(parts)
        if cleaned.is_empty or not cleaned.is_valid or cleaned.area <= 0:
            raise ValueError("Edited polygon geometry is invalid.")
        return cleaned

    def update_polygon_geometry(self, polygon_id, new_geometry):
        target = next((p for p in self.polygons if p.polygon_id == polygon_id), None)
        if target is None:
            raise ValueError(f"Polygon id {polygon_id} was not found.")
        if target.class_id is None:
            raise ValueError(f"Polygon id {polygon_id} has no class_id.")
        original_class = int(target.class_id)
        original_id = int(target.polygon_id)
        old_geometry = target.geometry
        old_count = vertex_count(target.geometry)
        old_neighbor_ids = {
            int(poly.polygon_id)
            for poly in self.polygons
            if poly.polygon_id != original_id
            and poly.geometry is not None
            and (
                poly.geometry.boundary.intersection(old_geometry.boundary).length > 0
                or poly.geometry.distance(old_geometry) <= 0.25
            )
        }
        cleaned = self._clean_edit_geometry(new_geometry)
        parts = self._split_geometry_parts(cleaned, min_area=1.0)
        if not parts:
            raise ValueError("Edited polygon became empty.")
        parts = sorted(parts, key=lambda g: g.area, reverse=True)
        new_count = max(0, len(parts[0].exterior.coords) - 1)
        if new_count > max(old_count + 2, int(old_count * 1.1)):
            raise ValueError(self.tr_text("edit_too_many_vertices"))

        local_area = unary_union([old_geometry, parts[0]]).buffer(2.0)
        target.geometry = parts[0]
        target.class_id = original_class
        updated = []
        for poly in self.polygons:
            if poly.polygon_id == original_id:
                updated.append(target)
                continue
            if not poly.geometry.intersects(local_area):
                updated.append(poly)
                continue
            geom = poly.geometry
            if geom.intersects(target.geometry):
                geom = geom.difference(target.geometry)
            split_parts = self._split_geometry_parts(geom, min_area=1.0)
            for index, part in enumerate(split_parts):
                cleaned_part = self._clean_edit_geometry(part)
                if index == 0:
                    poly.geometry = cleaned_part
                    updated.append(poly)
                else:
                    updated.append(LabelPolygon(self._new_polygon_id(), poly.class_id, cleaned_part))

        removed_area = old_geometry.difference(target.geometry)
        for removed_part in self._split_geometry_parts(removed_area, min_area=1.0):
            self._assign_area_to_neighbor_pixels(removed_part, updated, old_neighbor_ids, exclude_id=original_id)

        for part in parts[1:]:
            updated.append(LabelPolygon(self._new_polygon_id(), original_class, part))
        self.polygons = updated
        self.selected_polygon = target
        self.selected_vertex_index = None
        self._repair_polygon_coverage(
            priority_id=original_id,
            min_area=0.5,
            repair_area=local_area,
            gap_receiver_ids=old_neighbor_ids,
        )
        target = next((p for p in self.polygons if p.polygon_id == original_id), None)
        if target is None:
            raise ValueError(f"Edited polygon id {original_id} disappeared during topology repair.")
        self.selected_polygon = target
        self.refresh_polygon_item(original_id)
        self.validate_polygon_store(require_graphics=False)
        return target

    def _best_receiver_for_part(self, geometry, polygons, exclude_id=None, allowed_ids=None):
        allowed_ids = set(int(v) for v in allowed_ids) if allowed_ids is not None else None
        best = None
        best_score = -1.0
        for poly in polygons:
            if exclude_id is not None and poly.polygon_id == exclude_id:
                continue
            if allowed_ids is not None and int(poly.polygon_id) not in allowed_ids:
                continue
            if poly.geometry is None or poly.geometry.is_empty:
                continue
            shared = geometry.boundary.intersection(poly.geometry.boundary).length
            if shared <= 0 and geometry.intersects(poly.geometry):
                shared = geometry.intersection(poly.geometry).area
            if shared > best_score:
                best = poly
                best_score = shared
        if best is not None:
            return best
        candidates = [
            p for p in polygons
            if p.polygon_id != exclude_id
            and (allowed_ids is None or int(p.polygon_id) in allowed_ids)
            and p.geometry is not None
            and not p.geometry.is_empty
        ]
        return min(candidates, key=lambda p: geometry.distance(p.geometry)) if candidates else None

    def _assign_area_to_neighbor_pixels(self, geometry, polygons, allowed_ids, exclude_id=None):
        allowed_ids = set(int(v) for v in allowed_ids) if allowed_ids is not None else set()
        allowed = [
            p for p in polygons
            if (not allowed_ids or int(p.polygon_id) in allowed_ids)
            and (exclude_id is None or p.polygon_id != exclude_id)
            and p.geometry is not None
            and not p.geometry.is_empty
        ]
        if not allowed:
            near_area = geometry.buffer(2.0)
            allowed = [
                p for p in polygons
                if (exclude_id is None or p.polygon_id != exclude_id)
                and p.geometry is not None
                and not p.geometry.is_empty
                and p.geometry.intersects(near_area)
            ]
        if not allowed:
            allowed = [
                p for p in polygons
                if (exclude_id is None or p.polygon_id != exclude_id)
                and p.geometry is not None
                and not p.geometry.is_empty
            ]
        if not allowed:
            allowed = [
                p for p in polygons
                if p.geometry is not None
                and not p.geometry.is_empty
            ]
        if not allowed:
            return False
        minx, miny, maxx, maxy = geometry.bounds
        x0 = max(0, int(np.floor(minx)))
        y0 = max(0, int(np.floor(miny)))
        x1 = min(self.label.shape[1], int(np.ceil(maxx)))
        y1 = min(self.label.shape[0], int(np.ceil(maxy)))
        grouped = {int(p.polygon_id): [] for p in allowed}
        for y in range(y0, y1):
            for x in range(x0, x1):
                pixel = box(x, y, x + 1, y + 1)
                clipped = pixel.intersection(geometry)
                if clipped.is_empty or clipped.area <= 0:
                    continue
                receiver = min(allowed, key=lambda p: clipped.centroid.distance(p.geometry))
                grouped[int(receiver.polygon_id)].append(clipped)
        assigned_area = 0.0
        for poly in allowed:
            parts = grouped.get(int(poly.polygon_id), [])
            if not parts:
                continue
            patch = unary_union(parts)
            assigned_area += patch.area
            poly.geometry = self._clean_edit_geometry(unary_union([poly.geometry, patch]))
        if assigned_area <= 0:
            receiver = self._best_receiver_for_part(
                geometry,
                polygons,
                exclude_id=exclude_id,
                allowed_ids=allowed_ids if allowed_ids else None,
            )
            if receiver is None:
                receiver = self._best_receiver_for_part(geometry, polygons, exclude_id=exclude_id)
            if receiver is None:
                receiver = self._best_receiver_for_part(geometry, polygons)
            if receiver is None:
                return False
            receiver.geometry = self._clean_edit_geometry(unary_union([receiver.geometry, geometry]))
        return True

    def _repair_polygon_coverage(self, priority_id=None, min_area=0.5, repair_area=None, gap_receiver_ids=None):
        if self.label is None or not self.polygons:
            return
        extent = label_extent_polygon(self.label.shape[1], self.label.shape[0])
        repair_extent = extent if repair_area is None else repair_area.intersection(extent)
        if repair_extent.is_empty:
            return
        selected_id = self.selected_polygon.polygon_id if self.selected_polygon else priority_id
        untouched = [p for p in self.polygons if priority_id is not None and not p.geometry.intersects(repair_extent) and p.polygon_id != priority_id]
        untouched_ids = {p.polygon_id for p in untouched}
        candidates = [p for p in self.polygons if p.polygon_id not in untouched_ids]
        clipped = []
        for poly in candidates:
            if poly.class_id is None:
                raise ValueError(f"Polygon {poly.polygon_id} has no class_id.")
            geom = poly.geometry.intersection(extent)
            for index, part in enumerate(self._split_geometry_parts(geom, min_area=min_area)):
                cleaned = self._clean_edit_geometry(part)
                if index == 0:
                    poly.geometry = cleaned
                    clipped.append(poly)
                else:
                    clipped.append(LabelPolygon(self._new_polygon_id(), int(poly.class_id), cleaned))

        ordered = []
        if priority_id is not None:
            ordered.extend([p for p in clipped if p.polygon_id == priority_id])
        ordered.extend([p for p in clipped if priority_id is None or p.polygon_id != priority_id])

        non_overlapping = []
        covered = None
        for poly in ordered:
            geom = poly.geometry
            if covered is not None and not covered.is_empty and geom.intersects(covered):
                geom = geom.difference(covered)
            parts = self._split_geometry_parts(geom, min_area=min_area)
            for index, part in enumerate(parts):
                cleaned = self._clean_edit_geometry(part)
                if index == 0:
                    poly.geometry = cleaned
                    non_overlapping.append(poly)
                else:
                    non_overlapping.append(LabelPolygon(self._new_polygon_id(), int(poly.class_id), cleaned))
            valid_geoms = [p.geometry for p in non_overlapping if p.geometry is not None and not p.geometry.is_empty]
            covered = unary_union(valid_geoms) if valid_geoms else None

        self.polygons = untouched + non_overlapping
        geoms = [p.geometry for p in self.polygons if p.geometry is not None and not p.geometry.is_empty]
        union = unary_union(geoms) if geoms else None
        if union is None or union.is_empty:
            raise ValueError("Polygon coverage became empty.")
        gaps = repair_extent.difference(union)
        for gap in self._split_geometry_parts(gaps, min_area=min_area):
            if gap_receiver_ids is not None:
                assigned = self._assign_area_to_neighbor_pixels(
                    gap, self.polygons, gap_receiver_ids, exclude_id=priority_id
                )
                if assigned:
                    continue
                receiver = self._best_receiver_for_part(gap, self.polygons, exclude_id=priority_id)
            else:
                receiver = self._best_receiver_for_part(gap, self.polygons, exclude_id=priority_id)
            if receiver is None:
                receiver = self._best_receiver_for_part(gap, self.polygons)
            if receiver is None:
                continue
            try:
                receiver.geometry = self._clean_edit_geometry(unary_union([receiver.geometry, gap]))
            except ValueError:
                continue
        self.selected_polygon = next((p for p in self.polygons if p.polygon_id == selected_id), None)

    def add_polygon_to_store(self, points, class_id):
        new_geometry = self._clean_edit_geometry(Polygon(points))
        new_id = self._new_polygon_id()
        local_area = new_geometry.buffer(2.0)
        updated = []
        for poly in self.polygons:
            if not poly.geometry.intersects(local_area):
                updated.append(poly)
                continue
            if poly.geometry.is_empty or not poly.geometry.intersects(new_geometry):
                updated.append(poly)
                continue
            diff = poly.geometry.difference(new_geometry)
            for index, part in enumerate(self._split_geometry_parts(diff, min_area=1.0)):
                if index == 0:
                    poly.geometry = self._clean_edit_geometry(part)
                    updated.append(poly)
                else:
                    updated.append(LabelPolygon(self._new_polygon_id(), poly.class_id, self._clean_edit_geometry(part)))
        new_poly = LabelPolygon(new_id, int(class_id), new_geometry)
        updated.append(new_poly)
        self.polygons = updated
        self.selected_polygon = new_poly
        self.selected_vertex_index = None
        self._repair_polygon_coverage(priority_id=new_id, min_area=0.5, repair_area=local_area)
        self.selected_polygon = next((p for p in self.polygons if p.polygon_id == new_id), None)
        self.validate_polygon_store(require_graphics=False)
        return self.selected_polygon

    def refresh_polygon_item(self, polygon_id):
        polygon = next((p for p in self.polygons if p.polygon_id == polygon_id), None)
        if polygon is not None:
            self.canvas.refresh_polygon_item(polygon, self.class_colors, alpha=self.overlay_alpha)

    def polygon_class_summary(self):
        summary = {}
        for poly in self.polygons:
            cid = int(poly.class_id)
            entry = summary.setdefault(cid, {"pixels": 0, "polygons": 0})
            entry["polygons"] += 1
            entry["pixels"] += int(round(poly.geometry.area)) if poly.geometry is not None else 0
        for cid in self.class_names:
            summary.setdefault(int(cid), {"pixels": 0, "polygons": 0})
        return summary

    def validate_polygon_store(self, require_graphics=True):
        errors = []
        seen = set()
        class_ids = set(int(k) for k in self.class_names.keys())
        for index, poly in enumerate(self.polygons):
            if getattr(poly, "polygon_id", None) is None:
                errors.append(f"Polygon at index {index} has no id.")
                continue
            if poly.polygon_id in seen:
                errors.append(f"Duplicate polygon id {poly.polygon_id}.")
            seen.add(poly.polygon_id)
            if getattr(poly, "class_id", None) is None:
                errors.append(f"Polygon {poly.polygon_id} has no class_id.")
            elif int(poly.class_id) not in class_ids:
                errors.append(f"Polygon {poly.polygon_id} has missing class_id {poly.class_id}.")
            if poly.geometry is None or poly.geometry.is_empty:
                errors.append(f"Polygon {poly.polygon_id} has empty geometry.")
            elif not poly.geometry.is_valid:
                errors.append(f"Polygon {poly.polygon_id} has invalid geometry.")
        if self.selected_polygon is not None and self.selected_polygon.polygon_id not in seen:
            errors.append(f"Selected polygon id {self.selected_polygon.polygon_id} is not in polygon store.")
        if require_graphics:
            item_ids = set(self.canvas.polygon_items.keys())
            missing_items = seen - item_ids
            stale_items = item_ids - seen
            if missing_items:
                errors.append(f"Missing graphics items for polygon ids: {sorted(missing_items)[:10]}")
            if stale_items:
                errors.append(f"Stale graphics items for polygon ids: {sorted(stale_items)[:10]}")
        if errors:
            message = "\n".join(errors)
            print("Polygon store validation failed:\n" + message)
            raise ValueError(message)
        return True

    def undo(self):
        if not self.undo_stack:
            return
        self.redo_stack.append(self._snapshot())
        self._restore_snapshot(self.undo_stack.pop())

    def redo(self):
        if not self.redo_stack:
            return
        self.undo_stack.append(self._snapshot())
        self._restore_snapshot(self.redo_stack.pop())

    def open_base_image(self):
        path, _ = QFileDialog.getOpenFileName(self, self.tr_text("open_base_dialog"), "", "Images (*.png *.tif *.tiff)")
        if not path:
            return
        try:
            self.base = read_base_image(path)
        except RasterError as exc:
            self._error(str(exc))
            return
        self.base_display = stretch_rgb(self.base.array, enabled=self.enhance_enabled)
        self.canvas.set_base_image(self.base_display)
        self.layer_panel.add_layer("Base Image", "Base Image", opacity=1.0)
        self.canvas.set_layer_order(self.layer_panel.layer_order())
        self.statusBar().showMessage(self.tr_text("base_opened", path=path))

    def open_label(self):
        if self.base is None:
            self._error(self.tr_text("please_open_base"))
            return
        path, _ = QFileDialog.getOpenFileName(self, self.tr_text("open_label_dialog"), "", "Labels (*.png *.tif *.tiff)")
        if not path:
            return
        try:
            data = read_label(path, expected_shape=self.base.array.shape[:2])
            self.label = data.array.copy()
            self.label_path = path
            self.label_profile = data.profile
            self.polygons = vectorize_label(
                self.label,
                simplify_tolerance=self.simplify_tolerance,
                max_vertices=self.max_vertices,
            )
        except Exception as exc:
            self._error(str(exc))
            return
        warnings = [p for p in self.polygons if vertex_count(p.geometry) > self.max_vertices]
        if warnings:
            QMessageBox.warning(
                self,
                self.tr_text("complex_polygon"),
                self.tr_text("complex_polygon_msg", count=len(warnings), max_vertices=self.max_vertices),
            )
        for class_id in np.unique(self.label):
            cid = int(class_id)
            self.class_names.setdefault(cid, f"Class {cid}")
            self.class_colors.setdefault(cid, color_for_class(cid))
        self.layer_panel.add_layer("Label", "Label", opacity=1.0, editable=True)
        self.canvas.set_layer_order(self.layer_panel.layer_order())
        self._sync_next_polygon_id()
        self.undo_stack.clear()
        self.redo_stack.clear()
        self.refresh_label_views()
        try:
            self.validate_polygon_store()
        except Exception as exc:
            self._error(str(exc))
        self.statusBar().showMessage(self.tr_text("label_vectorized", count=len(self.polygons)))

    def add_auxiliary_raster(self):
        if self.base is None:
            self._error(self.tr_text("no_base_for_aux"))
            return
        path, _ = QFileDialog.getOpenFileName(self, self.tr_text("add_aux_raster"), "", "TIFF (*.tif *.tiff)")
        if not path:
            return
        try:
            raster = read_auxiliary_raster(path, expected_shape=self.base.array.shape[:2])
        except Exception as exc:
            self._error(str(exc))
            return
        layer_id = f"aux_{self.layer_counter}"
        self.layer_counter += 1
        bands = raster.array.shape[0]
        settings = {
            "display_mode": "rgb" if bands >= 3 else "single",
            "red": 3 if bands >= 3 else 1,
            "green": 2 if bands >= 3 else 1,
            "blue": 1,
            "single_band": 1,
            "stretch": "percentile",
            "gamma": 1.0,
            "colormap": "gray",
            "invert": False,
            "vmin": None,
            "vmax": None,
            "opacity": 0.75,
        }
        self.auxiliary_layers[layer_id] = {"data": raster, "settings": settings, "name": path.split("/")[-1].split("\\")[-1]}
        self.render_auxiliary_layer(layer_id)
        self.layer_panel.add_layer(layer_id, f"[Raster] {self.auxiliary_layers[layer_id]['name']}", opacity=settings["opacity"])
        self.canvas.set_layer_order(self.layer_panel.layer_order())
        self.refresh_legend()

    def add_reference_label(self):
        if self.base is None:
            self._error(self.tr_text("no_base_for_aux"))
            return
        path, _ = QFileDialog.getOpenFileName(self, self.tr_text("add_ref_label"), "", "Labels (*.png *.tif *.tiff)")
        if not path:
            return
        try:
            data = read_label(path, expected_shape=self.base.array.shape[:2])
        except Exception as exc:
            self._error(str(exc))
            return
        layer_id = f"ref_{self.layer_counter}"
        self.layer_counter += 1
        classes = [int(v) for v in np.unique(data.array)]
        colors = {cid: self.class_colors.get(cid, color_for_class(cid + 17)) for cid in classes}
        settings = {"opacity": 0.6, "sync": True, "colors": colors, "unknown": [cid for cid in classes if cid not in self.class_colors]}
        self.reference_layers[layer_id] = {"data": data, "settings": settings, "name": path.split("/")[-1].split("\\")[-1]}
        self.render_reference_layer(layer_id)
        self.layer_panel.add_layer(layer_id, f"[Ref Label] {self.reference_layers[layer_id]['name']}", opacity=settings["opacity"])
        self.canvas.set_layer_order(self.layer_panel.layer_order())
        self.refresh_legend()
        if settings["unknown"]:
            self.statusBar().showMessage(self.tr_text("ref_unknown_classes", classes=", ".join(map(str, settings["unknown"]))))

    def add_online_basemap(self):
        if self.base is None:
            self._error(self.tr_text("please_open_base"))
            return
        dialog = OnlineBasemapDialog(BASEMAP_PROVIDERS, parent=self, lang=self.lang)
        if dialog.exec_() != dialog.Accepted:
            return
        values = dialog.values()
        provider_key = values["provider_key"]
        provider = BASEMAP_PROVIDERS.get(provider_key)
        if provider is None:
            self._error(self.tr_text("unknown_basemap_provider"))
            return
        url_template = values["url_template"] if provider_key == "custom_xyz" else None
        try:
            rgb, failed = render_online_basemap(
                self.base,
                provider_key,
                zoom=values["zoom"],
                token=values["token"],
                url_template=url_template,
                cache_dir=self._basemap_cache_dir(),
            )
        except OnlineBasemapError as exc:
            self._error(self._translate_basemap_error(str(exc)))
            return
        except Exception as exc:
            self._error(str(exc))
            return
        layer_id = f"online_{self.layer_counter}"
        self.layer_counter += 1
        name = provider.name
        settings = {
            "provider_key": provider_key,
            "zoom": values["zoom"],
            "token": values["token"],
            "url_template": url_template,
            "opacity": 1.0,
            "failed_tiles": failed,
        }
        self.online_basemap_layers[layer_id] = {"array": rgb, "settings": settings, "name": name}
        self.canvas.set_extra_layer(layer_id, rgb, opacity=settings["opacity"])
        self.layer_panel.add_layer(layer_id, f"[Basemap] {name}", opacity=settings["opacity"])
        self.canvas.set_layer_order(self.layer_panel.layer_order())
        self.current_layer_id = layer_id
        self.refresh_legend()
        if failed:
            self.statusBar().showMessage(self.tr_text("basemap_loaded_with_failed_tiles", count=failed))
        else:
            self.statusBar().showMessage(self.tr_text("basemap_loaded", name=name))

    def _basemap_cache_dir(self):
        if self.base is None or not self.base.path:
            return None
        return Path(self.base.path).parent / "lcz_basemap_cache"

    def render_auxiliary_layer(self, layer_id):
        layer = self.auxiliary_layers[layer_id]
        data = layer["data"].array
        s = layer["settings"]
        if s.get("display_mode", "rgb") == "rgb" and data.shape[0] >= 3:
            rgb = render_aux_rgb(data, s["red"], s["green"], s["blue"], s["stretch"], s["gamma"])
        else:
            manual_minmax = s.get("stretch") == "manual"
            rgb = render_aux_single(
                data,
                s["colormap"],
                s["stretch"],
                s["gamma"],
                s["vmin"] if manual_minmax else None,
                s["vmax"] if manual_minmax else None,
                s["invert"],
                band=s.get("single_band", 1),
            )
        self.canvas.set_extra_layer(layer_id, rgb, opacity=s["opacity"])

    def render_reference_layer(self, layer_id):
        layer = self.reference_layers[layer_id]
        s = layer["settings"]
        if s.get("sync", True):
            for cid in np.unique(layer["data"].array):
                cid = int(cid)
                if cid in self.class_colors:
                    s["colors"][cid] = self.class_colors[cid]
        rgba = label_to_rgba(layer["data"].array, s["colors"], alpha=int(255 * s["opacity"]))
        self.canvas.set_extra_layer(layer_id, rgba, opacity=1.0)

    def delete_display_layer(self, layer_id):
        if layer_id in {"Base Image", "Label"}:
            return
        self.auxiliary_layers.pop(layer_id, None)
        self.reference_layers.pop(layer_id, None)
        self.online_basemap_layers.pop(layer_id, None)
        self.canvas.remove_extra_layer(layer_id)
        self.layer_panel.remove_layer(layer_id)
        if self.current_layer_id == layer_id:
            self.current_layer_id = None
        self.refresh_legend()

    def set_layer_opacity(self, layer_id, opacity):
        if layer_id in self.auxiliary_layers:
            self.auxiliary_layers[layer_id]["settings"]["opacity"] = float(opacity)
        if layer_id in self.reference_layers:
            self.reference_layers[layer_id]["settings"]["opacity"] = float(opacity)
        if layer_id in self.online_basemap_layers:
            self.online_basemap_layers[layer_id]["settings"]["opacity"] = float(opacity)
        self.canvas.set_layer_opacity(layer_id, opacity)
        self.refresh_legend()

    def _clear_symbology(self):
        while self.symbology_layout.count():
            item = self.symbology_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def show_layer_symbology(self, layer_id):
        self.current_layer_id = layer_id
        self._clear_symbology()
        if layer_id in self.auxiliary_layers:
            self._build_aux_symbology(layer_id)
        elif layer_id in self.reference_layers:
            self._build_reference_symbology(layer_id)
        elif layer_id in self.online_basemap_layers:
            self._build_online_basemap_symbology(layer_id)
        self.refresh_legend()

    def _add_form_row(self, form, label_key, widget):
        form.addRow(self.tr_text(label_key), widget)

    def _build_aux_symbology(self, layer_id):
        layer = self.auxiliary_layers[layer_id]
        data = layer["data"].array
        settings = layer["settings"]
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        mode = QComboBox()
        if data.shape[0] >= 3:
            mode.addItems(["rgb", "single"])
        else:
            mode.addItems(["single"])
        mode.setCurrentText(settings.get("display_mode", "rgb" if data.shape[0] >= 3 else "single"))
        self._add_form_row(form, "display_mode", mode)
        if data.shape[0] >= 3:
            red = QSpinBox(); red.setRange(1, data.shape[0]); red.setValue(settings["red"])
            green = QSpinBox(); green.setRange(1, data.shape[0]); green.setValue(settings["green"])
            blue = QSpinBox(); blue.setRange(1, data.shape[0]); blue.setValue(settings["blue"])
            self._add_form_row(form, "red_band", red)
            self._add_form_row(form, "green_band", green)
            self._add_form_row(form, "blue_band", blue)
        single_band = QSpinBox(); single_band.setRange(1, data.shape[0]); single_band.setValue(settings.get("single_band", 1))
        cmap = QComboBox(); cmap.addItems(["gray", "viridis", "plasma", "terrain", "jet", "hot", "cool"])
        cmap.setCurrentText(settings["colormap"])
        invert = QCheckBox(); invert.setChecked(settings["invert"])
        current_band = max(1, min(int(settings.get("single_band", 1)), data.shape[0])) - 1
        vmin = QDoubleSpinBox(); vmin.setRange(-1e12, 1e12); vmin.setDecimals(3); vmin.setValue(float(np.nanmin(data[current_band])))
        vmax = QDoubleSpinBox(); vmax.setRange(-1e12, 1e12); vmax.setDecimals(3); vmax.setValue(float(np.nanmax(data[current_band])))
        self._add_form_row(form, "single_band", single_band)
        self._add_form_row(form, "colormap", cmap)
        self._add_form_row(form, "min_value", vmin)
        self._add_form_row(form, "max_value", vmax)
        self._add_form_row(form, "invert_colormap", invert)
        stretch = QComboBox(); stretch.addItems(["none", "minmax", "percentile", "gamma", "manual"])
        stretch.setCurrentText(settings["stretch"])
        gamma = QDoubleSpinBox(); gamma.setRange(0.05, 5.0); gamma.setSingleStep(0.05); gamma.setValue(settings["gamma"])
        opacity = QDoubleSpinBox(); opacity.setRange(0.0, 1.0); opacity.setSingleStep(0.05); opacity.setValue(settings["opacity"])
        apply_button = QPushButton(self.tr_text("apply"))
        self._add_form_row(form, "stretch", stretch)
        self._add_form_row(form, "gamma", gamma)
        self._add_form_row(form, "opacity", opacity)
        form.addRow(apply_button)
        self.symbology_layout.addWidget(form_widget)

        def update_minmax():
            band_index = max(1, min(single_band.value(), data.shape[0])) - 1
            vmin.setValue(float(np.nanmin(data[band_index])))
            vmax.setValue(float(np.nanmax(data[band_index])))

        single_band.valueChanged.connect(lambda _: update_minmax())

        def apply():
            settings["display_mode"] = mode.currentText()
            settings["stretch"] = stretch.currentText()
            settings["gamma"] = gamma.value()
            settings["opacity"] = opacity.value()
            if data.shape[0] >= 3:
                settings["red"] = red.value(); settings["green"] = green.value(); settings["blue"] = blue.value()
            settings["single_band"] = single_band.value()
            settings["colormap"] = cmap.currentText(); settings["invert"] = invert.isChecked()
            settings["vmin"] = vmin.value() if settings["stretch"] == "manual" else None
            settings["vmax"] = vmax.value() if settings["stretch"] == "manual" else None
            self.render_auxiliary_layer(layer_id)
            self.refresh_legend()

        apply_button.clicked.connect(apply)

    def _build_reference_symbology(self, layer_id):
        layer = self.reference_layers[layer_id]
        settings = layer["settings"]
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        opacity = QDoubleSpinBox(); opacity.setRange(0.0, 1.0); opacity.setSingleStep(0.05); opacity.setValue(settings["opacity"])
        sync = QCheckBox(); sync.setChecked(settings.get("sync", True))
        unknown = QLabel(", ".join(map(str, settings.get("unknown", []))) or "-")
        preview = QLabel(", ".join([f"{cid}" for cid in sorted(settings["colors"].keys())[:30]]))
        apply_button = QPushButton(self.tr_text("apply"))
        self._add_form_row(form, "opacity", opacity)
        self._add_form_row(form, "sync_colors", sync)
        self._add_form_row(form, "unknown_classes", unknown)
        self._add_form_row(form, "class_color_preview", preview)
        form.addRow(apply_button)
        self.symbology_layout.addWidget(form_widget)

        def apply():
            settings["opacity"] = opacity.value()
            settings["sync"] = sync.isChecked()
            self.render_reference_layer(layer_id)
            self.refresh_legend()

        apply_button.clicked.connect(apply)

    def _build_online_basemap_symbology(self, layer_id):
        layer = self.online_basemap_layers[layer_id]
        settings = layer["settings"]
        provider = BASEMAP_PROVIDERS.get(settings["provider_key"])
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        provider_label = QLabel(provider.name if provider else settings["provider_key"])
        zoom_label = QLabel(str(settings["zoom"]))
        failed_label = QLabel(str(settings.get("failed_tiles", 0)))
        opacity = QDoubleSpinBox()
        opacity.setRange(0.0, 1.0)
        opacity.setSingleStep(0.05)
        opacity.setValue(settings["opacity"])
        apply_button = QPushButton(self.tr_text("apply"))
        self._add_form_row(form, "basemap_provider", provider_label)
        self._add_form_row(form, "basemap_zoom", zoom_label)
        self._add_form_row(form, "basemap_failed_tiles", failed_label)
        self._add_form_row(form, "opacity", opacity)
        form.addRow(apply_button)
        self.symbology_layout.addWidget(form_widget)

        def apply():
            settings["opacity"] = opacity.value()
            self.canvas.set_layer_opacity(layer_id, settings["opacity"])
            self.layer_panel.layers[layer_id]["opacity"] = settings["opacity"]
            self.layer_panel._rebuild_list(selected_layer_id=layer_id)
            self.refresh_legend()

        apply_button.clicked.connect(apply)

    def _translate_basemap_error(self, message):
        lowered = message.lower()
        if "no georeference" in lowered or "no crs" in lowered:
            return self.tr_text("basemap_no_georef")
        if "requires an api token" in lowered:
            return self.tr_text("basemap_token_required")
        if "too large" in lowered:
            return self.tr_text("basemap_too_large")
        if "failed to load" in lowered:
            return self.tr_text("basemap_load_failed")
        return message

    def refresh_label_views(self, refresh_polygons=False):
        if self.label is None:
            self.canvas.set_selected_geometry(None)
            return
        selected_id = self.selected_polygon.polygon_id if self.selected_polygon else None
        if refresh_polygons:
            for poly in self.polygons:
                poly.geometry = self._clean_edit_geometry(poly.geometry)
            self.selected_polygon = next((p for p in self.polygons if p.polygon_id == selected_id), None)
        self.canvas.set_label_overlay(np.zeros((self.label.shape[0], self.label.shape[1], 4), dtype=np.uint8))
        self.canvas.set_polygon_items(self.polygons, self.class_colors, alpha=self.overlay_alpha)
        self.canvas.set_layer_order(self.layer_panel.layer_order())
        self.class_panel.set_classes(self.polygon_class_summary(), self.class_names, self.class_colors)
        self.canvas.set_selected_geometry(self.selected_polygon.geometry if self.selected_polygon else None)
        self._update_edit_actions()
        self.refresh_legend()

    def select_polygon_at(self, x, y):
        if self.label is None:
            return
        polygon = find_polygon_at(self.polygons, x, y)
        self.selected_polygon = polygon
        self.canvas.set_selected_geometry(polygon.geometry if polygon else None)
        self.selected_vertex_index = None
        if polygon:
            self.statusBar().showMessage(
                self.tr_text(
                    "selected_polygon",
                    polygon_id=polygon.polygon_id,
                    class_id=polygon.class_id,
                    vertices=max(0, len(polygon.geometry.exterior.coords) - 1),
                )
            )

    def change_polygon_class_at(self, x, y):
        if self.label is None:
            self._error(self.tr_text("no_editable_label"))
            return
        polygon = find_polygon_at(self.polygons, x, y)
        if polygon is None:
            return
        dialog = ClassSelectDialog(self.class_names.keys(), current=polygon.class_id, parent=self, lang=self.lang)
        if dialog.exec_() == dialog.Accepted:
            self._push_undo()
            polygon.class_id = dialog.class_id()
            self.selected_polygon = polygon
            self.refresh_label_views()
            try:
                self.validate_polygon_store()
            except Exception as exc:
                self.undo()
                self._error(str(exc))

    def finish_draw_polygon(self, points):
        if self.label is None:
            self._error(self.tr_text("no_editable_label"))
            return
        if len(points) > self.canvas.max_draw_points:
            self._error(self.tr_text("too_many_vertices"))
            return
        dialog = ClassSelectDialog(self.class_names.keys(), parent=self, lang=self.lang)
        if dialog.exec_() != dialog.Accepted:
            return
        try:
            self._push_undo()
            self.add_polygon_to_store(points, dialog.class_id())
        except Exception as exc:
            self.undo()
            self._error(str(exc))
            return
        self.refresh_label_views()
        try:
            self.validate_polygon_store()
        except Exception as exc:
            self.undo()
            self._error(str(exc))

    def commit_geometry_edit(self, coords):
        if self.selected_polygon is None:
            return
        old_count = len(self.canvas.selected_coords)
        try:
            new_geometry = Polygon(coords)
            self._push_undo()
            selected_id = self.selected_polygon.polygon_id
            self.update_polygon_geometry(selected_id, new_geometry)
        except Exception as exc:
            self.undo()
            self._error(str(exc))
            return
        new_count = len(list(new_geometry.exterior.coords)) - 1
        if new_count > max(old_count + 2, int(old_count * 1.1)):
            self.undo()
            self._error(self.tr_text("edit_too_many_vertices"))
            return
        self.refresh_label_views()
        try:
            self.validate_polygon_store()
        except Exception as exc:
            self.undo()
            self._error(str(exc))

    def add_vertex_at(self, x, y):
        if self.selected_polygon is None:
            return
        coords = list(self.canvas.selected_coords)
        if len(coords) >= self.max_vertices:
            self._error(self.tr_text("current_polygon_too_many"))
            return
        edge_index = self.canvas._nearest_edge(x, y)
        if edge_index is None:
            return
        coords.insert(edge_index + 1, (x, y))
        self.commit_geometry_edit(coords)

    def delete_vertex_at(self, x, y):
        if self.selected_polygon is None:
            return
        coords = list(self.canvas.selected_coords)
        if len(coords) <= 3:
            self._error(self.tr_text("polygon_min_vertices"))
            return
        vertex_index = self.canvas._nearest_vertex(x, y)
        if vertex_index is None:
            return
        coords.pop(vertex_index)
        self.commit_geometry_edit(coords)

    def handle_delete_key(self):
        if self.selected_vertex_index is not None and self.selected_polygon is not None:
            coords = list(self.canvas.selected_coords)
            if 0 <= self.selected_vertex_index < len(coords):
                x, y = coords[self.selected_vertex_index]
                self.delete_vertex_at(x, y)
                return
        if self.selected_polygon is None:
            self.statusBar().showMessage(self.tr_text("nothing_selected"))
            return
        self.delete_selected_polygon()

    def set_selected_vertex(self, index):
        self.selected_vertex_index = index if index >= 0 else None

    def identify_at(self, x, y):
        layer_id = self.current_layer_id
        if not layer_id:
            self.identify_value_label.setText(self.tr_text("identify_no_layer"))
            return
        px = int(round(x))
        py = int(round(y))
        if self.base is None or py < 0 or px < 0 or py >= self.base.array.shape[0] or px >= self.base.array.shape[1]:
            self.identify_value_label.setText(self.tr_text("identify_outside"))
            return
        try:
            text = self._identify_layer_value(layer_id, px, py)
        except Exception as exc:
            text = str(exc)
        self.identify_value_label.setText(text)

    def _identify_layer_value(self, layer_id, px, py):
        if layer_id == "Base Image" and self.base is not None:
            values = self.base.array[py, px, :3]
            return self._format_identify(layer_id, px, py, values)
        if layer_id == "Label" and self.label is not None:
            return self._format_identify(layer_id, px, py, [int(self.label[py, px])])
        if layer_id in self.reference_layers:
            layer = self.reference_layers[layer_id]
            return self._format_identify(layer["name"], px, py, [int(layer["data"].array[py, px])])
        if layer_id in self.online_basemap_layers:
            layer = self.online_basemap_layers[layer_id]
            return self._format_identify(layer["name"], px, py, layer["array"][py, px, :3])
        if layer_id in self.auxiliary_layers:
            layer = self.auxiliary_layers[layer_id]
            data = layer["data"].array
            settings = layer["settings"]
            if settings.get("display_mode", "rgb") == "rgb" and data.shape[0] >= 3:
                bands = [settings["red"], settings["green"], settings["blue"]]
                values = [data[int(b) - 1, py, px] for b in bands]
                return self._format_identify(layer["name"], px, py, values, prefix=f"RGB {bands}")
            band = int(settings.get("single_band", 1))
            return self._format_identify(layer["name"], px, py, [data[band - 1, py, px]], prefix=f"Band {band}")
        return self.tr_text("identify_no_layer")

    def _format_identify(self, layer_name, px, py, values, prefix=""):
        clean_values = []
        for value in values:
            if isinstance(value, np.generic):
                value = value.item()
            if isinstance(value, float):
                clean_values.append(f"{value:.4g}")
            else:
                clean_values.append(str(value))
        value_text = ", ".join(clean_values)
        prefix_text = f"{prefix}: " if prefix else ""
        return f"{layer_name}  x={px}, y={py}  {prefix_text}{value_text}"

    def delete_selected_polygon(self):
        if self.selected_polygon is None:
            return
        try:
            self._push_undo()
            target = self.selected_polygon
            neighbor = None
            best_shared = -1.0
            for poly in self.polygons:
                if poly.polygon_id == target.polygon_id:
                    continue
                if not poly.geometry.intersects(target.geometry):
                    continue
                shared = poly.geometry.boundary.intersection(target.geometry.boundary).length
                if shared > best_shared:
                    best_shared = shared
                    neighbor = poly
            if neighbor is None:
                raise ValueError("This polygon has no mergeable neighbor.")
            neighbor.geometry = self._clean_edit_geometry(unary_union([neighbor.geometry, target.geometry]))
            self.polygons = [p for p in self.polygons if p.polygon_id != target.polygon_id]
            self._repair_polygon_coverage(priority_id=neighbor.polygon_id, min_area=0.5, repair_area=target.geometry.buffer(2.0))
        except Exception as exc:
            self.undo()
            self._error(str(exc))
            return
        self.selected_polygon = None
        self.selected_vertex_index = None
        self.refresh_label_views()
        try:
            self.validate_polygon_store()
        except Exception as exc:
            self.undo()
            self._error(str(exc))

    def add_class(self):
        dialog = AddClassDialog(self, lang=self.lang)
        if dialog.exec_() != dialog.Accepted:
            return
        class_id = dialog.class_id()
        if class_id > 25:
            self._error(self.tr_text("new_class_limit"))
            return
        self._push_undo()
        self.class_names.setdefault(class_id, f"Class {class_id}")
        self.class_colors.setdefault(class_id, color_for_class(class_id))
        self.refresh_label_views()

    def delete_class(self, class_id):
        if any(int(poly.class_id) == int(class_id) for poly in self.polygons):
            self._error(self.tr_text("class_has_pixels"))
            return
        self._push_undo()
        self.class_names.pop(class_id, None)
        self.class_colors.pop(class_id, None)
        self.refresh_label_views()

    def rename_class(self, class_id, name):
        self._push_undo()
        self.class_names[class_id] = name
        self.refresh_label_views()

    def change_class_color(self, class_id, color):
        self._push_undo()
        self.class_colors[class_id] = color
        for layer_id, layer in self.reference_layers.items():
            if layer["settings"].get("sync", True):
                self.render_reference_layer(layer_id)
        self.refresh_label_views()

    def merge_class(self, source, target):
        if self.label is None:
            return
        self._push_undo()
        self.label[self.label == source] = np.uint8(target)
        for poly in self.polygons:
            if poly.class_id == source:
                poly.class_id = target
        self.class_names.pop(source, None)
        self.class_colors.pop(source, None)
        self.refresh_label_views()

    def show_shortcuts(self):
        QMessageBox.information(
            self,
            self.tr_text("shortcut_keys"),
            self.tr_text("shortcuts_text"),
        )

    def _prepare_export(self):
        if self.label is None:
            self._error(self.tr_text("no_editable_label"))
            return False
        try:
            self._repair_polygon_coverage(priority_id=self.selected_polygon.polygon_id if self.selected_polygon else None, min_area=0.5)
            self.polygons = prepare_polygons_for_export(self.polygons, label=None, min_area=2.0)
            self._sync_next_polygon_id()
        except Exception as exc:
            self._error(str(exc))
            return False
        warning = self._export_topology_warning()
        if warning:
            reply = QMessageBox.question(
                self,
                self.tr_text("topology_warning"),
                warning + "\n\n" + self.tr_text("continue_export"),
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return False
        self.refresh_label_views()
        try:
            self.validate_polygon_store()
        except Exception as exc:
            self._error(str(exc))
            return False
        return True

    def _export_topology_warning(self):
        if not self.polygons or self.label is None:
            return None
        try:
            extent = label_extent_polygon(self.label.shape[1], self.label.shape[0])
            geoms = [p.geometry for p in self.polygons if not p.geometry.is_empty]
            union = unary_union(geoms)
            gap = extent.difference(union).area
            extra = union.difference(extent).area
            overlap = max(0.0, sum(g.area for g in geoms) - union.area)
        except Exception as exc:
            return f"Topology check failed: {exc}"
        messages = []
        if gap > 2.0:
            messages.append(f"Gap area: {gap:.2f} px")
        if overlap > 2.0:
            messages.append(f"Overlap area: {overlap:.2f} px")
        if extra > 2.0:
            messages.append(f"Outside extent area: {extra:.2f} px")
        return "\n".join(messages) if messages else None

    def export_as_tiff(self):
        if not self._prepare_export():
            return
        path, _ = QFileDialog.getSaveFileName(self, self.tr_text("export_tiff"), "", "TIFF (*.tif *.tiff)")
        if not path:
            return
        try:
            export_label = rasterize_polygons(self.polygons, self.label.shape)
            export_tiff(export_label, path, self.label_profile)
        except Exception as exc:
            self._error(str(exc))
            return
        QMessageBox.information(self, self.tr_text("export_complete"), self.tr_text("exported", path=path))

    def export_as_png(self):
        if not self._prepare_export():
            return
        path, _ = QFileDialog.getSaveFileName(self, self.tr_text("export_png"), "", "PNG (*.png)")
        if not path:
            return
        try:
            export_label = rasterize_polygons(self.polygons, self.label.shape)
            export_png(export_label, path)
        except Exception as exc:
            self._error(str(exc))
            return
        QMessageBox.information(self, self.tr_text("export_complete"), self.tr_text("exported", path=path))

    def export_as_vector(self):
        if not self._prepare_export():
            return
        path, _ = QFileDialog.getSaveFileName(self, self.tr_text("export_vector"), "", "GeoPackage (*.gpkg);;Shapefile (*.shp)")
        if not path:
            return
        try:
            export_vector(self.polygons, path, self.class_names, crs=self.base.crs if self.base else None)
        except Exception as exc:
            self._error(str(exc))
            return
        QMessageBox.information(self, self.tr_text("export_complete"), self.tr_text("exported", path=path))

    def _set_overlay_alpha(self, value):
        self.overlay_alpha = int(value)
        self.refresh_label_views()

    def _set_simplify_tolerance(self, value):
        self.simplify_tolerance = float(value)
        if self.label is not None:
            self.refresh_label_views(refresh_polygons=True)

    def _set_max_vertices(self, value):
        self.max_vertices = int(value)
        if self.label is not None:
            self.refresh_label_views(refresh_polygons=True)

    def _toggle_enhance(self):
        if self.base is None:
            return
        self.enhance_enabled = not self.enhance_enabled
        self.enhance_button.setText(self.tr_text("rgb_on") if self.enhance_enabled else self.tr_text("rgb_off"))
        self.base_display = stretch_rgb(self.base.array, enabled=self.enhance_enabled)
        self.canvas.set_base_image(self.base_display)

    def _error(self, message):
        QMessageBox.critical(self, self.tr_text("error"), message)

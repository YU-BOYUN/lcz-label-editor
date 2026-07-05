from math import hypot

from PyQt5.QtCore import QPointF, Qt, pyqtSignal
from PyQt5.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import (
    QGraphicsEllipseItem,
    QGraphicsItem,
    QGraphicsPathItem,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
)

from core.renderer import array_to_qimage
from core.geometry_clean import polygonal_parts


class MapCanvas(QGraphicsView):
    polygon_clicked = pyqtSignal(float, float)
    polygon_double_clicked = pyqtSignal(float, float)
    draw_finished = pyqtSignal(list)
    delete_pressed = pyqtSignal()
    cancel_pressed = pyqtSignal()
    draw_limit_reached = pyqtSignal()
    mouse_position = pyqtSignal(float, float)
    geometry_committed = pyqtSignal(list)
    add_vertex_requested = pyqtSignal(float, float)
    delete_vertex_requested = pyqtSignal(float, float)
    vertex_selected = pyqtSignal(int)
    identify_requested = pyqtSignal(float, float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRenderHint(QPainter.Antialiasing, True)
        self.setDragMode(QGraphicsView.NoDrag)
        self.setMouseTracking(True)
        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        self.base_item = QGraphicsPixmapItem()
        self.label_item = QGraphicsPixmapItem()
        self.scene.addItem(self.base_item)
        self.scene.addItem(self.label_item)
        self.polygon_items = {}
        self.extra_layer_items = {}

        red = QColor(230, 35, 35)
        self.selected_item = QGraphicsPathItem()
        self.selected_item.setPen(QPen(red, 0.8, Qt.DashLine))
        self.selected_item.setBrush(QBrush(Qt.NoBrush))
        self.scene.addItem(self.selected_item)

        self.hover_edge_item = QGraphicsPathItem()
        self.hover_edge_item.setPen(QPen(QColor(255, 220, 40), 4))
        self.scene.addItem(self.hover_edge_item)

        self.draw_item = QGraphicsPathItem()
        self.draw_item.setPen(QPen(red, 2, Qt.DashLine))
        self.scene.addItem(self.draw_item)

        self.mode = "select"
        self.drawing_points = []
        self.draw_markers = []
        self.selected_geometry = None
        self.selected_coords = []
        self.vertex_markers = []
        self.hover_vertex = None
        self.hover_edge = None
        self.selected_vertex = None
        self.max_draw_points = 500

        self._panning = False
        self._last_pan = None
        self._space_down = False
        self._drag_kind = None
        self._drag_index = None
        self._drag_start = None
        self._drag_coords = None

    def set_base_image(self, array):
        pixmap = QPixmap.fromImage(array_to_qimage(array))
        self.base_item.setPixmap(pixmap)
        self.scene.setSceneRect(0, 0, array.shape[1], array.shape[0])
        self.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)

    def set_label_overlay(self, rgba):
        self.label_item.setPixmap(QPixmap.fromImage(array_to_qimage(rgba)))

    def set_extra_layer(self, layer_id, array, opacity=1.0):
        item = self.extra_layer_items.get(layer_id)
        if item is None:
            item = QGraphicsPixmapItem()
            item.setZValue(8)
            self.scene.addItem(item)
            self.extra_layer_items[layer_id] = item
        item.setPixmap(QPixmap.fromImage(array_to_qimage(array)))
        item.setOpacity(opacity)
        item.setVisible(True)

    def remove_extra_layer(self, layer_id):
        item = self.extra_layer_items.pop(layer_id, None)
        if item is not None:
            self.scene.removeItem(item)

    def set_polygon_items(self, polygons, class_colors, alpha=120):
        existing = set(self.polygon_items.keys())
        incoming = set()
        for poly in polygons:
            if poly.geometry is None or poly.geometry.is_empty:
                continue
            incoming.add(poly.polygon_id)
            item = self.polygon_items.get(poly.polygon_id)
            if item is None:
                item = QGraphicsPathItem()
                item.setZValue(6)
                item.setFlag(QGraphicsItem.ItemIsSelectable, False)
                self.scene.addItem(item)
                self.polygon_items[poly.polygon_id] = item
            path = QPainterPath()
            self._append_geometry(path, poly.geometry)
            color = class_colors.get(int(poly.class_id), (180, 180, 180))
            fill = QColor(color[0], color[1], color[2], int(alpha))
            item.setPath(path)
            item.setData(0, int(poly.polygon_id))
            item.setData(1, int(poly.class_id))
            item.setPen(QPen(fill, 0))
            item.setBrush(QBrush(fill))
            item.setVisible(True)
        for polygon_id in existing - incoming:
            item = self.polygon_items.pop(polygon_id)
            self.scene.removeItem(item)

    def refresh_polygon_item(self, polygon, class_colors, alpha=120):
        if polygon.geometry is None or polygon.geometry.is_empty:
            item = self.polygon_items.pop(polygon.polygon_id, None)
            if item is not None:
                self.scene.removeItem(item)
            return
        item = self.polygon_items.get(polygon.polygon_id)
        if item is None:
            item = QGraphicsPathItem()
            item.setZValue(6)
            item.setFlag(QGraphicsItem.ItemIsSelectable, False)
            self.scene.addItem(item)
            self.polygon_items[polygon.polygon_id] = item
        path = QPainterPath()
        self._append_geometry(path, polygon.geometry)
        color = class_colors.get(int(polygon.class_id), (180, 180, 180))
        fill = QColor(color[0], color[1], color[2], int(alpha))
        item.setPath(path)
        item.setData(0, int(polygon.polygon_id))
        item.setData(1, int(polygon.class_id))
        item.setPen(QPen(fill, 0))
        item.setBrush(QBrush(fill))
        item.setVisible(True)

    def set_layer_visible(self, layer_id, visible):
        if layer_id == "Base Image":
            self.base_item.setVisible(visible)
        elif layer_id == "Label":
            self.label_item.setVisible(visible)
            for item in self.polygon_items.values():
                item.setVisible(visible)
        elif layer_id in self.extra_layer_items:
            self.extra_layer_items[layer_id].setVisible(visible)

    def set_layer_opacity(self, layer_id, opacity):
        if layer_id == "Base Image":
            self.base_item.setOpacity(opacity)
        elif layer_id == "Label":
            self.label_item.setOpacity(opacity)
            for item in self.polygon_items.values():
                item.setOpacity(opacity)
        elif layer_id in self.extra_layer_items:
            self.extra_layer_items[layer_id].setOpacity(opacity)

    def set_layer_order(self, order):
        count = len(order)
        for z, layer_id in enumerate(order):
            value = 2 + (count - z - 1) * 2
            if layer_id == "Base Image":
                self.base_item.setZValue(value)
            elif layer_id == "Label":
                self.label_item.setZValue(value)
                for item in self.polygon_items.values():
                    item.setZValue(value + 0.2)
            elif layer_id in self.extra_layer_items:
                self.extra_layer_items[layer_id].setZValue(value)
        self.selected_item.setZValue(100)
        self.hover_edge_item.setZValue(101)
        self.draw_item.setZValue(102)

    def set_mode(self, mode):
        self.mode = mode
        if mode != "draw":
            self.cancel_drawing()
        self._drag_kind = None

    def clear_vertex_selection(self):
        self.selected_vertex = None
        self.vertex_selected.emit(-1)
        self._update_hover_markers()

    def cancel_drawing(self):
        self.drawing_points = []
        self.draw_item.setPath(QPainterPath())
        self._clear_items(self.draw_markers)

    def set_selected_geometry(self, geometry):
        self.selected_geometry = geometry
        self.selected_coords = []
        self.selected_vertex = None
        if geometry is not None and not geometry.is_empty:
            parts = polygonal_parts(geometry)
            if parts:
                editable_part = max(parts, key=lambda part: part.area)
                self.selected_coords = [(float(x), float(y)) for x, y in list(editable_part.exterior.coords)[:-1]]
        self._refresh_selected_path()
        self._refresh_vertex_markers()

    def _refresh_selected_path(self):
        path = QPainterPath()
        if self.selected_coords:
            self._append_coords(path, self.selected_coords, closed=True)
        elif self.selected_geometry is not None and not self.selected_geometry.is_empty:
            self._append_geometry(path, self.selected_geometry)
        self.selected_item.setPath(path)

    def _refresh_vertex_markers(self):
        self._clear_items(self.vertex_markers)
        for index, (x, y) in enumerate(self.selected_coords):
            marker = self._make_marker(x, y, radius=6, color=QColor(230, 35, 35))
            marker.setZValue(20)
            self.vertex_markers.append(marker)
        self._update_hover_markers()

    def _make_marker(self, x, y, radius, color):
        item = QGraphicsEllipseItem(-radius, -radius, radius * 2, radius * 2)
        item.setPos(x, y)
        item.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        item.setPen(QPen(QColor(255, 255, 255), 1))
        item.setBrush(QBrush(color))
        self.scene.addItem(item)
        return item

    def _clear_items(self, items):
        while items:
            item = items.pop()
            self.scene.removeItem(item)

    def _append_geometry(self, path, geometry):
        for geom in polygonal_parts(geometry):
            self._append_coords(path, list(geom.exterior.coords), closed=True)

    def _append_coords(self, path, coords, closed=False):
        if not coords:
            return
        path.moveTo(QPointF(coords[0][0], coords[0][1]))
        for x, y in coords[1:]:
            path.lineTo(QPointF(x, y))
        if closed:
            path.closeSubpath()

    def _scene_pos(self, event):
        p = self.mapToScene(event.pos())
        return p.x(), p.y()

    def _hit_radius(self):
        return max(4.0, 8.0 / max(self.transform().m11(), 0.001))

    def _nearest_vertex(self, x, y):
        if not self.selected_coords:
            return None
        radius = self._hit_radius()
        best = None
        best_dist = radius
        for index, (vx, vy) in enumerate(self.selected_coords):
            dist = hypot(x - vx, y - vy)
            if dist <= best_dist:
                best = index
                best_dist = dist
        return best

    def _nearest_edge(self, x, y):
        if len(self.selected_coords) < 2:
            return None
        radius = self._hit_radius()
        best = None
        best_dist = radius
        coords = self.selected_coords
        for index in range(len(coords)):
            a = coords[index]
            b = coords[(index + 1) % len(coords)]
            dist = self._point_segment_distance(x, y, a, b)
            if dist <= best_dist:
                best = index
                best_dist = dist
        return best

    def _point_segment_distance(self, x, y, a, b):
        ax, ay = a
        bx, by = b
        dx, dy = bx - ax, by - ay
        if dx == 0 and dy == 0:
            return hypot(x - ax, y - ay)
        t = max(0.0, min(1.0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        px, py = ax + t * dx, ay + t * dy
        return hypot(x - px, y - py)

    def _update_hover(self, x, y):
        self.hover_vertex = self._nearest_vertex(x, y)
        self.hover_edge = None if self.hover_vertex is not None else self._nearest_edge(x, y)
        self._update_hover_markers()
        self._update_hover_edge()

    def _update_hover_markers(self):
        for index, marker in enumerate(self.vertex_markers):
            selected = index == self.selected_vertex
            radius = 9 if selected else (8 if index == self.hover_vertex else 6)
            x, y = self.selected_coords[index]
            marker.setRect(-radius, -radius, radius * 2, radius * 2)
            marker.setPos(x, y)
            if selected:
                color = QColor(35, 110, 255)
            elif index == self.hover_vertex:
                color = QColor(255, 80, 80)
            else:
                color = QColor(230, 35, 35)
            marker.setBrush(QBrush(color))

    def _update_hover_edge(self):
        path = QPainterPath()
        if self.hover_edge is not None and self.selected_coords:
            a = self.selected_coords[self.hover_edge]
            b = self.selected_coords[(self.hover_edge + 1) % len(self.selected_coords)]
            path.moveTo(QPointF(*a))
            path.lineTo(QPointF(*b))
        self.hover_edge_item.setPath(path)

    def wheelEvent(self, event):
        factor = 1.2 if event.angleDelta().y() > 0 else 1 / 1.2
        self.scale(factor, factor)

    def mousePressEvent(self, event):
        both_buttons = bool(event.buttons() & Qt.LeftButton) and bool(event.buttons() & Qt.RightButton)
        space_left = event.button() == Qt.LeftButton and self._space_down
        if event.button() == Qt.MiddleButton or both_buttons or space_left:
            self._panning = True
            self._last_pan = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            return
        x, y = self._scene_pos(event)
        if event.button() == Qt.LeftButton and self.mode == "draw":
            if len(self.drawing_points) >= self.max_draw_points:
                self.draw_limit_reached.emit()
                return
            self.drawing_points.append((x, y))
            self._update_draw_path(x, y)
            self._refresh_draw_markers()
            return
        if event.button() == Qt.LeftButton and self.mode == "identify":
            self.identify_requested.emit(x, y)
            return
        if event.button() == Qt.LeftButton and self.mode == "move_vertex":
            idx = self._nearest_vertex(x, y)
            if idx is not None:
                self.selected_vertex = idx
                self.vertex_selected.emit(idx)
                self._update_hover_markers()
                self._start_drag("vertex", idx, x, y)
                return
        if event.button() == Qt.LeftButton and self.mode == "move_edge":
            idx = self._nearest_edge(x, y)
            if idx is not None:
                self._start_drag("edge", idx, x, y)
                return
        if event.button() == Qt.LeftButton and self.mode == "add_vertex":
            idx = self._nearest_edge(x, y)
            if idx is not None and self.selected_coords:
                self.selected_coords.insert(idx + 1, (x, y))
                self.selected_vertex = idx + 1
                self.vertex_selected.emit(self.selected_vertex)
                self._refresh_selected_path()
                self._refresh_vertex_markers()
                self._start_drag("vertex", self.selected_vertex, x, y)
            return
        if event.button() == Qt.LeftButton and self.mode == "delete_vertex":
            idx = self._nearest_vertex(x, y)
            if idx is not None:
                self.selected_vertex = idx
                self.vertex_selected.emit(idx)
                self._update_hover_markers()
                vx, vy = self.selected_coords[idx]
                self.delete_vertex_requested.emit(vx, vy)
            return
        if event.button() == Qt.LeftButton and self.mode in {"select", "edit"}:
            idx = self._nearest_vertex(x, y)
            if idx is not None:
                self.selected_vertex = idx
                self.vertex_selected.emit(idx)
                self._update_hover_markers()
                return
            self.clear_vertex_selection()
        if event.button() == Qt.LeftButton:
            self.polygon_clicked.emit(x, y)
        super().mousePressEvent(event)

    def _start_drag(self, kind, index, x, y):
        self._drag_kind = kind
        self._drag_index = index
        self._drag_start = (x, y)
        self._drag_coords = list(self.selected_coords)

    def mouseMoveEvent(self, event):
        x, y = self._scene_pos(event)
        self.mouse_position.emit(x, y)
        if not self._panning and (event.buttons() & Qt.LeftButton) and (event.buttons() & Qt.RightButton):
            self._panning = True
            self._last_pan = event.pos()
            self.setCursor(Qt.ClosedHandCursor)
            return
        if self._panning and self._last_pan is not None:
            delta = event.pos() - self._last_pan
            self._last_pan = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
            return
        if self.mode == "draw":
            self._update_draw_path(x, y)
            return
        if self._drag_kind and self._drag_coords:
            dx = x - self._drag_start[0]
            dy = y - self._drag_start[1]
            coords = list(self._drag_coords)
            if self._drag_kind == "vertex":
                coords[self._drag_index] = (coords[self._drag_index][0] + dx, coords[self._drag_index][1] + dy)
            elif self._drag_kind == "edge":
                i = self._drag_index
                j = (i + 1) % len(coords)
                coords[i] = (coords[i][0] + dx, coords[i][1] + dy)
                coords[j] = (coords[j][0] + dx, coords[j][1] + dy)
            self.selected_coords = coords
            self._refresh_selected_path()
            self._refresh_vertex_markers()
            return
        self._update_hover(x, y)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._panning:
            self._panning = False
            self._last_pan = None
            self.setCursor(Qt.ArrowCursor)
            return
        if self._drag_kind:
            coords = list(self.selected_coords)
            self._drag_kind = None
            self._drag_index = None
            self._drag_start = None
            self._drag_coords = None
            self.selected_vertex = None
            self.geometry_committed.emit(coords)
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        x, y = self._scene_pos(event)
        if self.mode == "draw" and len(self.drawing_points) >= 3:
            points = list(self.drawing_points)
            self.cancel_drawing()
            self.draw_finished.emit(points)
            return
        self.polygon_double_clicked.emit(x, y)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Delete or (event.key() == Qt.Key_X and event.modifiers() & Qt.ControlModifier):
            index = self.selected_vertex if self.selected_vertex is not None else self.hover_vertex
            if index is not None and self.selected_coords:
                x, y = self.selected_coords[index]
                self.delete_vertex_requested.emit(x, y)
                return
            self.delete_pressed.emit()
            return
        if event.key() == Qt.Key_Escape:
            self.cancel_drawing()
            self.cancel_pressed.emit()
            return
        if event.key() == Qt.Key_Space:
            self._space_down = True
            self.setCursor(Qt.OpenHandCursor)
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event):
        if event.key() == Qt.Key_Space:
            self._space_down = False
            if not self._panning:
                self.setCursor(Qt.ArrowCursor)
            return
        super().keyReleaseEvent(event)

    def _update_draw_path(self, mouse_x=None, mouse_y=None):
        path = QPainterPath()
        if self.drawing_points:
            self._append_coords(path, self.drawing_points, closed=False)
            if mouse_x is not None and mouse_y is not None:
                path.lineTo(QPointF(mouse_x, mouse_y))
        self.draw_item.setPath(path)

    def _refresh_draw_markers(self):
        self._clear_items(self.draw_markers)
        for x, y in self.drawing_points:
            marker = self._make_marker(x, y, radius=6, color=QColor(230, 35, 35))
            marker.setZValue(25)
            self.draw_markers.append(marker)

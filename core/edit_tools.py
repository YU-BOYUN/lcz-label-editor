import numpy as np
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from core.topology import largest_touching_neighbor, make_valid
from core.vectorize import LabelPolygon, vectorize_label


class EditError(ValueError):
    pass


def find_polygon_at(polygons, x, y):
    point = Point(float(x), float(y))
    for poly in reversed(polygons):
        if poly.geometry.contains(point) or poly.geometry.touches(point):
            return poly
    return None


def update_polygon_class(polygons, label, polygon_id, class_id):
    if class_id < 0 or class_id > 255:
        raise EditError("Class id must be in 0-255.")
    for poly in polygons:
        if poly.polygon_id == polygon_id:
            poly.class_id = int(class_id)
            burn_polygon_to_label(label, poly.geometry, int(class_id))
            return poly
    raise EditError("Selected polygon was not found.")


def delete_polygon_merge(label, polygons, polygon_id, transform=None, simplify_tolerance=0.0):
    target = next((p for p in polygons if p.polygon_id == polygon_id), None)
    if target is None:
        raise EditError("Selected polygon was not found.")
    neighbor = largest_touching_neighbor(target, polygons)
    if neighbor is None:
        raise EditError("This polygon has no mergeable neighbor.")
    burn_polygon_to_label(label, target.geometry, neighbor.class_id)
    try:
        neighbor.geometry = make_valid(unary_union([neighbor.geometry, target.geometry]))
    except Exception:
        pass
    return [p for p in polygons if p.polygon_id != polygon_id]


def add_polygon_cover(label, points, class_id, transform=None, simplify_tolerance=0.0):
    if len(points) < 3:
        raise EditError("A new polygon needs at least 3 points.")
    if class_id < 0 or class_id > 255:
        raise EditError("Class id must be in 0-255.")
    polygon = make_valid(Polygon(points))
    if polygon.geom_type != "Polygon" or polygon.area <= 0:
        raise EditError("New polygon geometry is invalid.")
    burn_polygon_to_label(label, polygon, int(class_id))
    return vectorize_label(label, transform=transform, simplify_tolerance=simplify_tolerance)


def replace_polygon_geometry(label, polygons, polygon_id, new_geometry, transform=None, simplify_tolerance=0.0):
    target = next((p for p in polygons if p.polygon_id == polygon_id), None)
    if target is None:
        raise EditError("Selected polygon was not found.")
    new_geometry = make_valid(new_geometry)
    if new_geometry.geom_type != "Polygon" or new_geometry.area <= 0:
        raise EditError("Edited polygon geometry is invalid.")

    old_vertex_count = len(list(target.geometry.exterior.coords)) - 1
    new_vertex_count = len(list(new_geometry.exterior.coords)) - 1
    if new_vertex_count > max(old_vertex_count + 2, int(old_vertex_count * 1.1)):
        raise EditError("This edit unexpectedly increased vertex count; it was reverted.")

    neighbor = largest_touching_neighbor(target, polygons)
    fill_class = neighbor.class_id if neighbor is not None else target.class_id
    old_mask = polygon_mask(label.shape, target.geometry)
    new_mask = polygon_mask(label.shape, new_geometry)
    removed = old_mask & ~new_mask
    label[removed] = np.uint8(fill_class)
    label[new_mask] = np.uint8(target.class_id)
    target.geometry = new_geometry
    return clean_small_polygons(polygons, label=label, min_area=2.0)


def clean_small_polygons(polygons, label=None, min_area=2.0):
    cleaned = [p for p in polygons if p.geometry is not None]
    changed = True
    while changed:
        changed = False
        tiny = [p for p in cleaned if p.geometry.is_empty or p.geometry.area < min_area]
        for small in tiny:
            if small not in cleaned:
                continue
            neighbor = largest_touching_neighbor(small, cleaned)
            if neighbor is None:
                candidates = [p for p in cleaned if p.polygon_id != small.polygon_id and not p.geometry.is_empty]
                if candidates:
                    neighbor = min(candidates, key=lambda p: small.geometry.distance(p.geometry))
            if neighbor is not None:
                if label is not None:
                    burn_polygon_to_label(label, small.geometry, neighbor.class_id)
                try:
                    neighbor.geometry = make_valid(unary_union([neighbor.geometry, small.geometry]))
                except Exception:
                    pass
            cleaned = [p for p in cleaned if p.polygon_id != small.polygon_id]
            changed = True
    return cleaned


def split_reasonable_parts(polygons, label=None, min_area=2.0):
    result = []
    next_id = max([p.polygon_id for p in polygons], default=0) + 1
    for poly in polygons:
        geom = make_valid(poly.geometry)
        if geom.is_empty:
            continue
        if geom.geom_type == "Polygon":
            poly.geometry = geom
            result.append(poly)
        elif geom.geom_type == "MultiPolygon":
            parts = [part for part in geom.geoms if part.area >= min_area]
            if not parts:
                continue
            largest = max(parts, key=lambda g: g.area)
            poly.geometry = largest
            result.append(poly)
            for part in parts:
                if not part.equals(largest):
                    result.append(LabelPolygon(next_id, poly.class_id, part))
                    next_id += 1
    return clean_small_polygons(result, label=label, min_area=min_area)


def burn_polygon_to_label(label, geometry, class_id):
    mask = polygon_mask(label.shape, geometry)
    label[mask] = np.uint8(class_id)
    return label


def polygon_mask(shape, geometry):
    try:
        from rasterio import features
        from rasterio.transform import Affine

        mask = features.rasterize(
            [(geometry, 1)],
            out_shape=shape,
            transform=Affine.identity(),
            fill=0,
            dtype="uint8",
            all_touched=False,
        ).astype(bool)
    except Exception:
        mask = _fallback_polygon_mask(shape, geometry)
    return mask


def _fallback_polygon_mask(shape, geometry):
    try:
        from skimage.draw import polygon as draw_polygon
    except Exception as exc:
        raise EditError("Rasterizing polygons needs rasterio or scikit-image.") from exc
    mask = np.zeros(shape, dtype=bool)
    geoms = geometry.geoms if geometry.geom_type == "MultiPolygon" else [geometry]
    for geom in geoms:
        x, y = geom.exterior.coords.xy
        rr, cc = draw_polygon(np.array(y), np.array(x), shape=shape)
        mask[rr, cc] = True
        for interior in geom.interiors:
            ix, iy = interior.coords.xy
            rr, cc = draw_polygon(np.array(iy), np.array(ix), shape=shape)
            mask[rr, cc] = False
    return mask


def delete_nearest_vertex(polygons, polygon_id, x, y, min_vertices=4):
    target = next((p for p in polygons if p.polygon_id == polygon_id), None)
    if target is None:
        raise EditError("Selected polygon was not found.")
    coords = list(target.geometry.exterior.coords)
    if len(coords) <= min_vertices:
        raise EditError("Too few vertices to delete.")
    point = Point(x, y)
    open_coords = coords[:-1]
    idx = min(range(len(open_coords)), key=lambda i: point.distance(Point(open_coords[i])))
    new_coords = open_coords[:idx] + open_coords[idx + 1 :]
    new_poly = make_valid(Polygon(new_coords))
    if new_poly.geom_type != "Polygon" or new_poly.area <= 0:
        raise EditError("Deleting this vertex would make the geometry invalid.")
    target.geometry = new_poly
    return target

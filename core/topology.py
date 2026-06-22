from shapely.ops import unary_union


class TopologyError(ValueError):
    pass


def make_valid(geometry):
    if geometry.is_valid:
        return geometry
    try:
        from shapely import make_valid as shapely_make_valid

        fixed = shapely_make_valid(geometry)
    except Exception:
        fixed = geometry.buffer(0)
    if fixed.is_empty or not fixed.is_valid:
        raise TopologyError("几何修复失败。")
    return fixed


def check_polygons(polygons, extent_polygon=None, tolerance=1e-6):
    for poly in polygons:
        if poly.geometry.is_empty or not poly.geometry.is_valid:
            raise TopologyError(f"polygon {poly.polygon_id} 几何无效。")
        if poly.class_id < 0 or poly.class_id > 255:
            raise TopologyError("存在 0-255 范围外类别。")

    if extent_polygon is not None and polygons:
        union = unary_union([p.geometry for p in polygons])
        missing = extent_polygon.difference(union)
        extra = union.difference(extent_polygon)
        if missing.area > tolerance:
            raise TopologyError("存在未分类空洞/gap。")
        if extra.area > tolerance:
            raise TopologyError("polygon 超出图像范围。")
    return True


def largest_touching_neighbor(target, polygons):
    best_poly = None
    best_score = -1.0
    boundary = target.geometry.boundary
    for poly in polygons:
        if poly.polygon_id == target.polygon_id:
            continue
        if not target.geometry.intersects(poly.geometry):
            continue
        shared_len = boundary.intersection(poly.geometry.boundary).length
        if shared_len <= 0:
            shared_len = target.geometry.intersection(poly.geometry).area
        if shared_len > best_score:
            best_score = shared_len
            best_poly = poly
    return best_poly

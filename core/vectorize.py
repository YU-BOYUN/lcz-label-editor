from dataclasses import dataclass
from itertools import count

import numpy as np
from shapely.geometry import shape
from shapely.ops import unary_union

from core.geometry_clean import clean_geometry, vertex_count


@dataclass
class LabelPolygon:
    polygon_id: int
    class_id: int
    geometry: object


def vectorize_label(label, transform=None, simplify_tolerance=0.75, max_vertices=500):
    try:
        from rasterio import features
        from rasterio.transform import Affine
    except Exception as exc:
        raise RuntimeError("矢量化需要安装 rasterio。") from exc

    affine = transform if transform is not None else Affine.identity()
    polygons = []
    ids = count(1)
    for geom, value in features.shapes(label.astype(np.uint8), mask=None, transform=affine):
        geometry = shape(geom)
        if geometry.is_empty:
            continue
        geometry = clean_geometry(
            geometry,
            simplify_tolerance=simplify_tolerance,
            max_vertices=max_vertices,
            eps=0.5,
        )
        if geometry.geom_type == "MultiPolygon":
            for part in geometry.geoms:
                polygons.append(LabelPolygon(next(ids), int(value), part))
        else:
            polygons.append(LabelPolygon(next(ids), int(value), geometry))
    return polygons


def class_summary(label, polygons=None):
    unique, counts = np.unique(label, return_counts=True)
    poly_counts = {int(v): 0 for v in unique}
    if polygons:
        for poly in polygons:
            poly_counts[poly.class_id] = poly_counts.get(poly.class_id, 0) + 1
    return {
        int(v): {"pixels": int(c), "polygons": int(poly_counts.get(int(v), 0))}
        for v, c in zip(unique, counts)
    }


def label_extent_polygon(width, height, transform=None):
    from shapely.geometry import box

    if transform is None:
        return box(0, 0, width, height)
    xs = [0, width, 0, width]
    ys = [0, 0, height, height]
    pts = [transform * (x, y) for x, y in zip(xs, ys)]
    minx = min(p[0] for p in pts)
    maxx = max(p[0] for p in pts)
    miny = min(p[1] for p in pts)
    maxy = max(p[1] for p in pts)
    return box(minx, miny, maxx, maxy)


def dissolve_by_class(polygons):
    grouped = {}
    for poly in polygons:
        grouped.setdefault(poly.class_id, []).append(poly.geometry)
    return {class_id: unary_union(geoms) for class_id, geoms in grouped.items()}

from pathlib import Path

import numpy as np
from PIL import Image
from shapely.geometry import box
from shapely.ops import unary_union

from core.edit_tools import clean_small_polygons, split_reasonable_parts
from core.geometry_clean import polygonal_parts
from core.topology import make_valid


def validate_label_array(label):
    if label is None:
        raise ValueError("No editable label is active.")
    if not np.issubdtype(label.dtype, np.integer):
        raise ValueError("Export label must be integer.")
    min_value, max_value = int(np.min(label)), int(np.max(label))
    if min_value < 0 or max_value > 255:
        raise ValueError("Export classes must be in 0-255.")
    return True


def prepare_polygons_for_export(polygons, label=None, min_area=2.0):
    if polygons is None:
        return []
    cleaned = split_reasonable_parts(polygons, label=label, min_area=min_area)
    cleaned = clean_small_polygons(cleaned, label=label, min_area=min_area)
    if label is not None:
        cleaned = fill_export_gaps_with_neighbors(cleaned, label.shape, min_area=min_area)
    for poly in cleaned:
        if poly.geometry.is_empty:
            raise ValueError("Export contains empty geometry.")
        if not poly.geometry.is_valid:
            raise ValueError("Export contains invalid geometry.")
        if poly.class_id < 0 or poly.class_id > 255:
            raise ValueError("Export classes must be in 0-255.")
    return cleaned


def _best_neighbor_for_gap(gap, polygons):
    adjacent = []
    nearest = None
    nearest_distance = None
    for poly in polygons:
        if poly.geometry is None or poly.geometry.is_empty:
            continue
        shared = gap.boundary.intersection(poly.geometry.boundary).length
        distance = gap.distance(poly.geometry)
        if shared <= 1e-6 and distance <= 0.5:
            shared = gap.boundary.intersection(poly.geometry.buffer(0.5)).length
        if shared > 1e-6:
            adjacent.append((-shared, distance, int(poly.polygon_id), poly))
        if nearest_distance is None or distance < nearest_distance:
            nearest = poly
            nearest_distance = distance
    if adjacent:
        adjacent.sort(key=lambda item: (item[0], item[1], item[2]))
        return adjacent[0][3]
    return nearest


def fill_export_gaps_with_neighbors(polygons, shape, min_area=2.0):
    if not polygons:
        return polygons
    height, width = shape
    extent = box(0, 0, width, height)
    geoms = [p.geometry for p in polygons if p.geometry is not None and not p.geometry.is_empty]
    if not geoms:
        return polygons
    union = unary_union(geoms)
    gaps = extent.difference(union)
    for gap in polygonal_parts(gaps, min_area=0.0):
        receiver = _best_neighbor_for_gap(gap, polygons)
        if receiver is None:
            continue
        receiver.geometry = make_valid(unary_union([receiver.geometry, gap]))
    return clean_small_polygons(polygons, label=None, min_area=min_area)


def export_png(label, path):
    validate_label_array(label)
    Image.fromarray(label.astype(np.uint8), mode="L").save(path)


def export_tiff(label, path, profile=None):
    validate_label_array(label)
    try:
        import rasterio
    except Exception as exc:
        raise RuntimeError("Exporting TIFF requires rasterio.") from exc

    h, w = label.shape
    if profile:
        out_profile = profile.copy()
        out_profile.update(driver="GTiff", width=w, height=h, count=1, dtype="uint8", nodata=None)
    else:
        out_profile = {
            "driver": "GTiff",
            "width": w,
            "height": h,
            "count": 1,
            "dtype": "uint8",
        }
    with rasterio.open(path, "w", **out_profile) as dst:
        dst.write(label.astype(np.uint8), 1)


def rasterize_polygons(polygons, shape):
    try:
        from rasterio import features
        from rasterio.transform import Affine
    except Exception as exc:
        raise RuntimeError("Raster export requires rasterio.") from exc

    shapes = []
    has_zero_class = False
    for poly in polygons:
        if poly.class_id is None:
            raise ValueError(f"Polygon {poly.polygon_id} has no class_id.")
        if poly.class_id < 0 or poly.class_id > 255:
            raise ValueError(f"Polygon {poly.polygon_id} has invalid class_id {poly.class_id}.")
        if poly.geometry is None or poly.geometry.is_empty:
            continue
        class_id = int(poly.class_id)
        has_zero_class = has_zero_class or class_id == 0
        shapes.append((poly.geometry, class_id))
    if not shapes:
        raise ValueError("No polygons to rasterize.")
    label = features.rasterize(
        shapes,
        out_shape=shape,
        transform=Affine.identity(),
        fill=0,
        dtype="uint8",
        all_touched=False,
    )
    return label if has_zero_class else fill_zero_pixels(label)


def fill_zero_pixels(label, max_iterations=16):
    label = label.astype(np.uint8, copy=True)
    zero_mask = label == 0
    if not np.any(zero_mask):
        return label

    for _ in range(max_iterations):
        if not np.any(label == 0):
            return label
        filled = label.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dx == 0 and dy == 0:
                    continue
                shifted = np.zeros_like(label)
                y_src = slice(max(0, -dy), label.shape[0] - max(0, dy))
                x_src = slice(max(0, -dx), label.shape[1] - max(0, dx))
                y_dst = slice(max(0, dy), label.shape[0] - max(0, -dy))
                x_dst = slice(max(0, dx), label.shape[1] - max(0, -dx))
                shifted[y_dst, x_dst] = label[y_src, x_src]
                take = (filled == 0) & (shifted != 0)
                filled[take] = shifted[take]
        if np.array_equal(filled, label):
            break
        label = filled

    if np.any(label == 0):
        try:
            from scipy import ndimage

            nonzero = label != 0
            if np.any(nonzero):
                _, indices = ndimage.distance_transform_edt(~nonzero, return_indices=True)
                label[label == 0] = label[tuple(indices[:, label == 0])]
        except Exception:
            pass
    return label


def export_vector(polygons, path, class_names=None, crs=None):
    try:
        import geopandas as gpd
    except Exception as exc:
        raise RuntimeError("Exporting vector data requires geopandas. Install it with conda-forge.") from exc

    class_names = class_names or {}
    rows = []
    for index, poly in enumerate(polygons, start=1):
        rows.append(
            {
                "id": int(poly.polygon_id or index),
                "class_id": int(poly.class_id),
                "class_name": class_names.get(int(poly.class_id), f"Class {int(poly.class_id)}"),
                "area": float(poly.geometry.area),
                "geometry": poly.geometry,
            }
        )
    gdf = gpd.GeoDataFrame(rows, geometry="geometry", crs=crs)
    suffix = Path(path).suffix.lower()
    if suffix == ".gpkg":
        gdf.to_file(path, driver="GPKG")
    elif suffix == ".shp":
        gdf.to_file(path, driver="ESRI Shapefile")
    else:
        raise ValueError("Vector export supports .shp or .gpkg.")


def export_label(label, path, profile=None):
    suffix = Path(path).suffix.lower()
    if suffix == ".png":
        return export_png(label, path)
    if suffix in {".tif", ".tiff"}:
        return export_tiff(label, path, profile)
    raise ValueError("Export supports PNG, TIF, or TIFF.")

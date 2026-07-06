from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

MAX_SIZE = 10000


class RasterError(ValueError):
    pass


@dataclass
class RasterData:
    array: np.ndarray
    path: str
    profile: dict | None = None
    transform: object | None = None
    crs: object | None = None


def _check_size(width, height):
    if width > MAX_SIZE or height > MAX_SIZE:
        raise RasterError(f"Image size is {width} x {height}, exceeding the {MAX_SIZE} x {MAX_SIZE} limit.")


def _read_tiff(path):
    try:
        import rasterio
    except Exception as exc:
        raise RasterError("Reading TIFF files requires rasterio.") from exc

    with rasterio.open(path) as src:
        _check_size(src.width, src.height)
        profile = src.profile.copy()
        transform = src.transform
        crs = src.crs
        data = src.read()
    return data, profile, transform, crs


def _stretch_uint8(arr):
    arr = arr.astype(np.float32)
    finite = np.isfinite(arr)
    if not np.any(finite):
        return np.zeros(arr.shape, dtype=np.uint8)
    valid = arr[finite]
    lo, hi = np.percentile(valid, [2, 98])
    if hi <= lo:
        lo, hi = float(np.min(valid)), float(np.max(valid))
    if hi <= lo:
        return np.zeros(arr.shape, dtype=np.uint8)
    scaled = np.clip((arr - lo) * 255.0 / (hi - lo), 0, 255)
    scaled = np.nan_to_num(scaled, nan=0.0, posinf=255.0, neginf=0.0)
    return scaled.astype(np.uint8)


def read_base_image(path):
    path = str(path)
    suffix = Path(path).suffix.lower()
    if suffix in {".tif", ".tiff"}:
        data, profile, transform, crs = _read_tiff(path)
        bands, height, width = data.shape
        if bands >= 3:
            rgb = np.stack([_stretch_uint8(data[2]), _stretch_uint8(data[1]), _stretch_uint8(data[0])], axis=-1)
        elif bands == 1:
            gray = _stretch_uint8(data[0])
            rgb = np.repeat(gray[:, :, None], 3, axis=2)
        else:
            raise RasterError("The TIFF base image has no readable bands.")
        return RasterData(rgb, path, profile, transform, crs)

    if suffix == ".png":
        with Image.open(path) as img:
            _check_size(img.width, img.height)
            if img.mode not in ("RGB", "RGBA", "L"):
                img = img.convert("RGB")
            arr = np.array(img)
        if arr.ndim == 2:
            arr = np.repeat(arr[:, :, None], 3, axis=2)
        if arr.shape[2] == 4:
            arr = arr[:, :, :3]
        return RasterData(arr.astype(np.uint8), path)

    raise RasterError("Base image supports only PNG, TIF, and TIFF.")


def read_label(path, expected_shape=None):
    path = str(path)
    suffix = Path(path).suffix.lower()
    profile = transform = crs = None
    if suffix in {".tif", ".tiff"}:
        data, profile, transform, crs = _read_tiff(path)
        if data.shape[0] != 1:
            raise RasterError("Label TIFF must be single-band.")
        arr = data[0]
    elif suffix == ".png":
        with Image.open(path) as img:
            _check_size(img.width, img.height)
            arr = np.array(img)
        if arr.ndim == 3:
            raise RasterError("Label PNG must be single-band grayscale, not RGB/RGBA.")
    else:
        raise RasterError("Label supports only single-band PNG, TIF, and TIFF.")

    if expected_shape is not None and tuple(arr.shape[:2]) != tuple(expected_shape[:2]):
        raise RasterError(f"Label size {arr.shape[1]} x {arr.shape[0]} does not match the base image.")
    if not np.issubdtype(arr.dtype, np.integer):
        if np.all(np.equal(arr, np.round(arr))):
            arr = arr.astype(np.int32)
        else:
            raise RasterError("Label values must be integers.")
    min_value, max_value = int(np.min(arr)), int(np.max(arr))
    if min_value < 0 or max_value > 255:
        raise RasterError("Label classes must be in the 0-255 range.")
    return RasterData(arr.astype(np.uint8), path, profile, transform, crs)


def read_auxiliary_raster(path, expected_shape=None):
    path = str(path)
    suffix = Path(path).suffix.lower()
    if suffix not in {".tif", ".tiff"}:
        raise RasterError("Auxiliary raster must be a TIFF file.")
    data, profile, transform, crs = _read_tiff(path)
    if expected_shape is not None and tuple(data.shape[1:3]) != tuple(expected_shape[:2]):
        raise RasterError(f"Auxiliary raster size {data.shape[2]} x {data.shape[1]} does not match the base image.")
    return RasterData(data, path, profile, transform, crs)

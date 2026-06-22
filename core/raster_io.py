from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

MAX_SIZE = 5000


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
        raise RasterError(f"图像尺寸为 {width} x {height}，超过 {MAX_SIZE} x {MAX_SIZE} 限制。")


def _read_tiff(path):
    try:
        import rasterio
    except Exception as exc:
        raise RasterError("读取 TIFF 需要安装 rasterio。") from exc

    with rasterio.open(path) as src:
        _check_size(src.width, src.height)
        profile = src.profile.copy()
        transform = src.transform
        crs = src.crs
        data = src.read()
    return data, profile, transform, crs


def _stretch_uint8(arr):
    arr = arr.astype(np.float32)
    lo, hi = np.nanpercentile(arr, [2, 98])
    if hi <= lo:
        lo, hi = float(np.nanmin(arr)), float(np.nanmax(arr))
    if hi <= lo:
        return np.zeros(arr.shape, dtype=np.uint8)
    return np.clip((arr - lo) * 255.0 / (hi - lo), 0, 255).astype(np.uint8)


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
            raise RasterError("TIFF 底图没有可读取波段。")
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

    raise RasterError("底图仅支持 PNG、TIF、TIFF。")


def read_label(path, expected_shape=None):
    path = str(path)
    suffix = Path(path).suffix.lower()
    profile = transform = crs = None
    if suffix in {".tif", ".tiff"}:
        data, profile, transform, crs = _read_tiff(path)
        if data.shape[0] != 1:
            raise RasterError("label TIFF 必须是单波段。")
        arr = data[0]
    elif suffix == ".png":
        with Image.open(path) as img:
            _check_size(img.width, img.height)
            arr = np.array(img)
        if arr.ndim == 3:
            raise RasterError("label PNG 必须是单波段灰度图，不能是 RGB/RGBA。")
    else:
        raise RasterError("label 仅支持单波段 PNG、TIF、TIFF。")

    if expected_shape is not None and tuple(arr.shape[:2]) != tuple(expected_shape[:2]):
        raise RasterError(f"label 尺寸 {arr.shape[1]} x {arr.shape[0]} 与底图不一致。")
    if not np.issubdtype(arr.dtype, np.integer):
        if np.all(np.equal(arr, np.round(arr))):
            arr = arr.astype(np.int32)
        else:
            raise RasterError("label 必须是整数值。")
    min_value, max_value = int(np.min(arr)), int(np.max(arr))
    if min_value < 0 or max_value > 255:
        raise RasterError("label 类别必须在 0-255 范围内。")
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

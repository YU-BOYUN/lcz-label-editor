import numpy as np

from data.color_table import color_for_class


def stretch_rgb(image, mode="percentile", gamma=1.0, enabled=True):
    if not enabled:
        return image.astype(np.uint8)
    out = image.astype(np.float32)
    result = np.empty_like(out)
    for channel in range(3):
        band = out[:, :, channel]
        if mode == "minmax":
            lo, hi = np.nanmin(band), np.nanmax(band)
        else:
            lo, hi = np.nanpercentile(band, [2, 98])
        if hi <= lo:
            result[:, :, channel] = 0
        else:
            result[:, :, channel] = np.clip((band - lo) / (hi - lo), 0, 1)
    gamma = max(float(gamma), 0.05)
    result = np.power(result, 1.0 / gamma)
    return (result * 255).astype(np.uint8)


def label_to_rgba(label, class_colors=None, alpha=130):
    if class_colors is None:
        class_colors = {}
    rgba = np.zeros((label.shape[0], label.shape[1], 4), dtype=np.uint8)
    for class_id in np.unique(label):
        color = class_colors.get(int(class_id), color_for_class(int(class_id)))
        mask = label == class_id
        rgba[mask, 0] = color[0]
        rgba[mask, 1] = color[1]
        rgba[mask, 2] = color[2]
        rgba[mask, 3] = int(alpha)
    return rgba


def stretch_band(band, mode="percentile", gamma=1.0, vmin=None, vmax=None):
    band = band.astype(np.float32)
    mode = str(mode or "percentile").lower()
    if mode == "manual" and vmin is not None and vmax is not None and vmax > vmin:
        lo, hi = float(vmin), float(vmax)
    elif mode in {"none", "minmax", "gamma", "manual"}:
        lo, hi = float(np.nanmin(band)), float(np.nanmax(band))
    elif mode == "percentile":
        lo, hi = np.nanpercentile(band, [2, 98])
    else:
        lo, hi = np.nanpercentile(band, [2, 98])
    if hi <= lo:
        return np.zeros(band.shape, dtype=np.uint8)
    out = np.clip((band - lo) / (hi - lo), 0, 1)
    if mode in {"gamma", "manual"}:
        gamma = max(float(gamma), 0.05)
        out = np.power(out, 1.0 / gamma)
    return (out * 255).astype(np.uint8)


def render_aux_rgb(data, red=3, green=2, blue=1, stretch="percentile", gamma=1.0):
    bands = data.shape[0]
    indexes = [max(1, min(int(red), bands)) - 1, max(1, min(int(green), bands)) - 1, max(1, min(int(blue), bands)) - 1]
    return np.stack([stretch_band(data[i], mode=stretch, gamma=gamma) for i in indexes], axis=-1)


def apply_colormap(gray, cmap="gray", invert=False):
    x = gray.astype(np.float32) / 255.0
    if invert:
        x = 1.0 - x
    if cmap == "gray":
        rgb = np.stack([x, x, x], axis=-1)
    elif cmap == "hot":
        rgb = np.stack([np.clip(3 * x, 0, 1), np.clip(3 * x - 1, 0, 1), np.clip(3 * x - 2, 0, 1)], axis=-1)
    elif cmap == "cool":
        rgb = np.stack([x, 1 - x, np.ones_like(x)], axis=-1)
    elif cmap == "plasma":
        rgb = np.stack([np.clip(1.6 * x, 0, 1), np.clip(1.2 * (1 - np.abs(x - 0.55)), 0, 1), np.clip(1.4 * (1 - x), 0, 1)], axis=-1)
    elif cmap == "terrain":
        rgb = np.stack([0.25 + 0.55 * x, 0.35 + 0.55 * np.sqrt(x), 0.25 + 0.35 * (1 - x)], axis=-1)
    elif cmap == "jet":
        rgb = np.stack([
            np.clip(1.5 - np.abs(4 * x - 3), 0, 1),
            np.clip(1.5 - np.abs(4 * x - 2), 0, 1),
            np.clip(1.5 - np.abs(4 * x - 1), 0, 1),
        ], axis=-1)
    else:
        rgb = np.stack([0.25 + 0.55 * x, 0.15 + 0.85 * np.sqrt(x), 0.45 + 0.45 * (1 - x)], axis=-1)
    return (np.clip(rgb, 0, 1) * 255).astype(np.uint8)


def render_aux_single(data, cmap="gray", stretch="percentile", gamma=1.0, vmin=None, vmax=None, invert=False, band=1):
    index = max(1, min(int(band), data.shape[0])) - 1
    gray = stretch_band(data[index], mode=stretch, gamma=gamma, vmin=vmin, vmax=vmax)
    return apply_colormap(gray, cmap=cmap, invert=invert)


def array_to_qimage(arr):
    from PyQt5.QtGui import QImage

    arr = np.ascontiguousarray(arr)
    if arr.ndim == 2:
        h, w = arr.shape
        return QImage(arr.data, w, h, w, QImage.Format_Grayscale8).copy()
    h, w, c = arr.shape
    if c == 3:
        return QImage(arr.data, w, h, w * 3, QImage.Format_RGB888).copy()
    if c == 4:
        return QImage(arr.data, w, h, w * 4, QImage.Format_RGBA8888).copy()
    raise ValueError("Unsupported image array shape.")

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

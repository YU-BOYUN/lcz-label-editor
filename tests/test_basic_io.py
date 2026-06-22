import numpy as np
from PIL import Image

from core.raster_io import read_base_image, read_label


def test_read_png_base_and_label(tmp_path):
    base_path = tmp_path / "base.png"
    label_path = tmp_path / "label.png"
    Image.fromarray(np.zeros((8, 8, 3), dtype=np.uint8), mode="RGB").save(base_path)
    Image.fromarray(np.ones((8, 8), dtype=np.uint8), mode="L").save(label_path)

    base = read_base_image(base_path)
    label = read_label(label_path, expected_shape=base.array.shape[:2])

    assert base.array.shape == (8, 8, 3)
    assert label.array.shape == (8, 8)
    assert label.array.dtype == np.uint8

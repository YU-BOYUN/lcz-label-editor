import math
import tempfile
import urllib.parse
import urllib.request
import hashlib
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image


WEB_MERCATOR_LIMIT = 20037508.342789244
TILE_SIZE = 256


@dataclass
class OnlineBasemapProvider:
    key: str
    name: str
    url_template: str
    requires_token: bool = False
    token_name: str = "token"
    attribution: str = ""
    key_url: str = ""
    subdomains: tuple[str, ...] = ("0", "1", "2", "3", "4", "5", "6", "7")


PROVIDERS = {
    "amap_satellite": OnlineBasemapProvider(
        key="amap_satellite",
        name="AMap Satellite (China)",
        url_template="https://webst0{s}.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}",
        requires_token=False,
        attribution="AMap",
        subdomains=("1", "2", "3", "4"),
    ),
    "esri_world_imagery": OnlineBasemapProvider(
        key="esri_world_imagery",
        name="Esri World Imagery",
        url_template="https://services.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        requires_token=False,
        attribution="Esri",
    ),
    "tianditu_img": OnlineBasemapProvider(
        key="tianditu_img",
        name="Tianditu Satellite",
        url_template=(
            "https://t{s}.tianditu.gov.cn/img_w/wmts?"
            "SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&LAYER=img"
            "&STYLE=default&TILEMATRIXSET=w&FORMAT=tiles"
            "&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}&tk={token}"
        ),
        requires_token=True,
        token_name="tk",
        attribution="Tianditu",
        key_url="https://console.tianditu.gov.cn/api/key",
        subdomains=("0", "1", "2", "3", "4", "5", "6", "7"),
    ),
    "mapbox_satellite": OnlineBasemapProvider(
        key="mapbox_satellite",
        name="Mapbox Satellite",
        url_template="https://api.mapbox.com/styles/v1/mapbox/satellite-v9/tiles/256/{z}/{x}/{y}@2x?access_token={token}",
        requires_token=True,
        token_name="access_token",
        attribution="Mapbox",
        key_url="https://console.mapbox.com/account/access-tokens/",
    ),
    "custom_xyz": OnlineBasemapProvider(
        key="custom_xyz",
        name="Custom XYZ",
        url_template="",
        requires_token=False,
        token_name="token",
        attribution="Custom",
    ),
}


class OnlineBasemapError(RuntimeError):
    pass


def _lonlat_to_mercator(lon, lat):
    lat = max(min(lat, 85.05112878), -85.05112878)
    x = lon * WEB_MERCATOR_LIMIT / 180.0
    y = math.log(math.tan((90.0 + lat) * math.pi / 360.0)) * WEB_MERCATOR_LIMIT / math.pi
    return x, y


def _mercator_to_pixel(x, y, zoom):
    scale = TILE_SIZE * (2 ** int(zoom))
    px = (x + WEB_MERCATOR_LIMIT) / (2 * WEB_MERCATOR_LIMIT) * scale
    py = (WEB_MERCATOR_LIMIT - y) / (2 * WEB_MERCATOR_LIMIT) * scale
    return px, py


def _format_url(template, provider_key, x, y, z, token=""):
    provider = PROVIDERS.get(provider_key)
    subdomains = provider.subdomains if provider and provider.subdomains else ("0",)
    subdomain = subdomains[(int(x) + int(y)) % len(subdomains)]
    return template.format(x=int(x), y=int(y), z=int(z), s=subdomain, token=urllib.parse.quote(token or ""))


def _tile_cache_path(provider_key, url, z, x, y):
    root = Path(tempfile.gettempdir()) / "lcz_label_editor_tiles" / provider_key / str(z) / str(x)
    root.mkdir(parents=True, exist_ok=True)
    suffix = ".jpg" if ".jpg" in url.lower() or "format=jpg" in url.lower() else ".png"
    return root / f"{y}{suffix}"


def fetch_tile(provider_key, url, z, x, y, timeout=10):
    path = _tile_cache_path(provider_key, url, z, x, y)
    if path.exists() and path.stat().st_size > 0:
        return Image.open(path).convert("RGB").resize((TILE_SIZE, TILE_SIZE))
    request = urllib.request.Request(url, headers={"User-Agent": "LCZ-Label-Editor/0.3.0"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = response.read()
    path.write_bytes(data)
    return Image.open(path).convert("RGB").resize((TILE_SIZE, TILE_SIZE))


def _image_bounds_to_web_mercator(raster_data):
    if raster_data is None or raster_data.transform is None:
        raise OnlineBasemapError("The base image has no georeference, so online basemap tiles cannot be aligned.")
    transform = raster_data.transform
    height, width = raster_data.array.shape[:2]
    corners = [
        transform * (0, 0),
        transform * (width, 0),
        transform * (0, height),
        transform * (width, height),
    ]
    xs = [p[0] for p in corners]
    ys = [p[1] for p in corners]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)

    crs = raster_data.crs
    if crs is None:
        raise OnlineBasemapError("The base image has no CRS, so online basemap tiles cannot be aligned.")
    try:
        import rasterio
        from rasterio.warp import transform_bounds

        src_crs = rasterio.crs.CRS.from_user_input(crs)
        dst = transform_bounds(src_crs, "EPSG:3857", xmin, ymin, xmax, ymax, densify_pts=21)
        return dst
    except Exception as exc:
        raise OnlineBasemapError(f"Could not transform base image bounds to Web Mercator: {exc}") from exc


def _render_cache_path(cache_dir, provider_key, z, crop_box, width, height):
    if not cache_dir:
        return None
    root = Path(cache_dir)
    root.mkdir(parents=True, exist_ok=True)
    payload = f"{provider_key}|{z}|{crop_box}|{width}|{height}".encode("utf-8")
    digest = hashlib.sha1(payload).hexdigest()[:20]
    return root / f"{provider_key}_z{z}_{digest}.png"


def render_online_basemap(raster_data, provider_key, zoom=17, token="", url_template=None, cache_dir=None):
    provider = PROVIDERS.get(provider_key)
    if provider is None:
        raise OnlineBasemapError(f"Unknown basemap provider: {provider_key}")
    template = url_template or provider.url_template
    if not template:
        raise OnlineBasemapError("The online basemap URL template is empty.")
    if provider.requires_token and not token:
        raise OnlineBasemapError(f"{provider.name} requires an API token.")

    height, width = raster_data.array.shape[:2]
    minx, miny, maxx, maxy = _image_bounds_to_web_mercator(raster_data)
    z = int(max(1, min(int(zoom), 21)))
    px_min, py_max = _mercator_to_pixel(minx, miny, z)
    px_max, py_min = _mercator_to_pixel(maxx, maxy, z)
    left_px, right_px = sorted([px_min, px_max])
    top_px, bottom_px = sorted([py_min, py_max])

    tile_x0 = int(math.floor(left_px / TILE_SIZE))
    tile_x1 = int(math.floor((right_px - 1) / TILE_SIZE))
    tile_y0 = int(math.floor(top_px / TILE_SIZE))
    tile_y1 = int(math.floor((bottom_px - 1) / TILE_SIZE))
    max_tile = 2 ** z - 1
    tile_x0, tile_x1 = max(0, tile_x0), min(max_tile, tile_x1)
    tile_y0, tile_y1 = max(0, tile_y0), min(max_tile, tile_y1)
    if tile_x1 < tile_x0 or tile_y1 < tile_y0:
        raise OnlineBasemapError("The base image extent is outside the online basemap tile range.")

    cols = tile_x1 - tile_x0 + 1
    rows = tile_y1 - tile_y0 + 1
    if cols * rows > 900:
        raise OnlineBasemapError("The requested basemap area is too large at this zoom level. Please use a lower zoom.")

    crop_box = (
        int(max(0, left_px - tile_x0 * TILE_SIZE)),
        int(max(0, top_px - tile_y0 * TILE_SIZE)),
        int(min(cols * TILE_SIZE, right_px - tile_x0 * TILE_SIZE)),
        int(min(rows * TILE_SIZE, bottom_px - tile_y0 * TILE_SIZE)),
    )
    rendered_cache = _render_cache_path(cache_dir, provider_key, z, crop_box, width, height)
    if rendered_cache is not None and rendered_cache.exists() and rendered_cache.stat().st_size > 0:
        return np.array(Image.open(rendered_cache).convert("RGB"), dtype=np.uint8), 0

    mosaic = Image.new("RGB", (cols * TILE_SIZE, rows * TILE_SIZE), (245, 245, 245))
    failed = 0
    for tx in range(tile_x0, tile_x1 + 1):
        for ty in range(tile_y0, tile_y1 + 1):
            url = _format_url(template, provider_key, tx, ty, z, token=token)
            try:
                tile = fetch_tile(provider_key, url, z, tx, ty)
                mosaic.paste(tile, ((tx - tile_x0) * TILE_SIZE, (ty - tile_y0) * TILE_SIZE))
            except Exception:
                failed += 1
    if failed == cols * rows:
        raise OnlineBasemapError("All online basemap tiles failed to load. Check network access, token, or provider availability.")

    cropped = mosaic.crop(crop_box)
    if cropped.width <= 0 or cropped.height <= 0:
        raise OnlineBasemapError("The online basemap crop is empty.")
    resampled = cropped.resize((width, height), Image.BILINEAR)
    if rendered_cache is not None:
        resampled.save(rendered_cache)
    return np.array(resampled, dtype=np.uint8), failed

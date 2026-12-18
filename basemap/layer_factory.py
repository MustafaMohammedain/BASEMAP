"""Turns catalog entries into QGIS map layers (XYZ, Terrarium DEM, Vector, WMS/WMTS, ArcGIS Image)."""

import json
import time
from urllib.parse import urljoin

from qgis.core import (
    QgsBlockingNetworkRequest,
    QgsColorRampShader,
    QgsDataSourceUri,
    QgsHillshadeRenderer,
    QgsRasterLayer,
    QgsRasterShader,
    QgsSettings,
    QgsSingleBandPseudoColorRenderer,
    QgsVectorTileLayer,
)
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtNetwork import QNetworkRequest

from .compat import enum_value, qbytes_to_str

PROP_ID = "basemap/id"
PROP_ROLE = "basemap/role"
PROP_KIND = "basemap/kind"


class BasemapError(Exception):
    """A basemap could not be built (network error, bad response, ...)."""


class MissingKeyError(BasemapError):
    """The basemap needs an API key the user has not entered yet."""

    def __init__(self, provider_id):
        super().__init__("API key required for '{}'".format(provider_id))
        self.provider_id = provider_id


def encode_uri(params):
    """Build a data source URI the way QGIS itself does (handles '&' in URLs)."""
    uri = QgsDataSourceUri()
    for key, value in params:
        uri.setParam(key, str(value))
    return qbytes_to_str(uri.encodedUri())


def fill_key(url, key):
    if "{apikey}" not in url:
        return url
    return url.replace("{apikey}", key)


def fetch_json(url):
    """Small blocking GET through QGIS's network stack (proxy, User-Agent, SSL)."""
    request = QgsBlockingNetworkRequest()
    error = request.get(QNetworkRequest(QUrl(url)))
    if error != enum_value(QgsBlockingNetworkRequest, "ErrorCode", "NoError"):
        raise BasemapError("{}: {}".format(url, request.errorMessage()))
    text = qbytes_to_str(request.reply().content())
    try:
        return json.loads(text)
    except ValueError as exc:
        raise BasemapError("{}: invalid JSON ({})".format(url, exc))


VECTOR_CACHE_KEY = "basemap/vector_sources"
VECTOR_CACHE_TTL = 24 * 3600


def _load_disk_cache():
    try:
        return json.loads(QgsSettings().value(VECTOR_CACHE_KEY, "") or "{}")
    except ValueError:
        return {}


def store_vector_source(style_url, resolved, cache=None):
    if cache is not None:
        cache[style_url] = (time.time(), resolved)
    disk = _load_disk_cache()
    disk[style_url] = {"t": time.time(), "v": list(resolved)}
    QgsSettings().setValue(VECTOR_CACHE_KEY, json.dumps(disk))


def cached_vector_source(style_url, cache=None):
    if cache is not None and style_url in cache:
        stamp, value = cache[style_url]
        if time.time() - stamp < VECTOR_CACHE_TTL:
            return value
        cache.pop(style_url)
    entry = _load_disk_cache().get(style_url)
    if entry and time.time() - entry.get("t", 0) < VECTOR_CACHE_TTL:
        resolved = tuple(entry["v"])
        if cache is not None:
            cache[style_url] = (entry["t"], resolved)
        return resolved
    return None


def parse_vector_source(style, fetch, base_url=""):
    """Pick the primary vector source of a MapLibre style; ``fetch`` loads TileJSON."""
    for source in style.get("sources", {}).values():
        if source.get("type") != "vector":
            continue
        tilejson = source
        if "url" in source and "tiles" not in source:
            tj_url = urljoin(base_url, source["url"]) if base_url else source["url"]
            tilejson = fetch(tj_url)
        tiles = tilejson.get("tiles") or []
        if tiles:
            tile_url = urljoin(base_url, tiles[0]) if base_url else tiles[0]
            return (
                tile_url,
                int(tilejson.get("minzoom", 0)),
                int(tilejson.get("maxzoom", 14)),
            )
    return None


def resolve_vector_source(style_url, cache):
    resolved = cached_vector_source(style_url, cache)
    if resolved:
        return resolved
    resolved = parse_vector_source(fetch_json(style_url), fetch_json, base_url=style_url)
    if not resolved:
        raise BasemapError("{}: no vector tile source in style".format(style_url))
    store_vector_source(style_url, resolved, cache)
    return resolved


def _apply_default_style(layer):
    try:
        result = layer.loadDefaultStyle()
    except TypeError:
        return False, "loadDefaultStyle() not available"
    ok, message = False, ""
    items = result if isinstance(result, tuple) else (result,)
    for item in items:
        if isinstance(item, bool):
            ok = ok or item
        elif isinstance(item, str) and item:
            message = item
    return ok, message


def _apply_elevation_renderer(layer, renderer_name, z_factor=1.5):
    """Apply live QGIS DEM styling (hillshade, contours, relief) to decoded Terrarium tiles."""
    provider = layer.dataProvider()
    if renderer_name in ("hillshade", "hillshade_dark"):
        renderer = QgsHillshadeRenderer(provider, 1, 315.0, 45.0)
        renderer.setMultiDirectional(True)
        renderer.setZFactor(z_factor)
        layer.setRenderer(renderer)
    elif renderer_name == "contours":
        try:
            from qgis.core import QgsLineSymbol, QgsRasterContourRenderer
            renderer = QgsRasterContourRenderer(provider)
            renderer.setInputBand(1)
            renderer.setContourInterval(50.0)
            renderer.setContourIndexInterval(250.0)
            renderer.setDownscale(4.0)
            sym = QgsLineSymbol.createSimple({"color": "#8b6f4e", "width": "0.22"})
            idx_sym = QgsLineSymbol.createSimple({"color": "#5c4328", "width": "0.45"})
            renderer.setContourSymbol(sym)
            renderer.setContourIndexSymbol(idx_sym)
            layer.setRenderer(renderer)
        except Exception:
            renderer = QgsHillshadeRenderer(provider, 1, 315.0, 45.0)
            renderer.setMultiDirectional(True)
            layer.setRenderer(renderer)
    elif renderer_name == "relief":
        shader = QgsRasterShader()
        ramp = QgsColorRampShader()
        ramp.setColorRampType(enum_value(QgsColorRampShader, "Type", "Interpolated"))
        stops = [
            (-500.0, "#1c4b73", "-500 m"),
            (-1.0, "#4b8ab8", "Sea"),
            (0.0, "#5c9456", "0 m"),
            (300.0, "#a8c67e", "300 m"),
            (900.0, "#dfd098", "900 m"),
            (1800.0, "#b88a5e", "1800 m"),
            (3000.0, "#a69c99", "3000 m"),
            (4500.0, "#f5f7fa", "4500 m+"),
        ]
        ramp.setColorRampItemList(
            [QgsColorRampShader.ColorRampItem(val, QColor(col), lbl) for val, col, lbl in stops]
        )
        shader.setRasterShaderFunction(ramp)
        renderer = QgsSingleBandPseudoColorRenderer(provider, 1, shader)
        renderer.setClassificationMin(-500.0)
        renderer.setClassificationMax(4500.0)
        layer.setRenderer(renderer)

    try:
        from qgis.core import QgsBilinearRasterResampler
        rf = layer.resampleFilter()
        if rf is not None:
            rf.setZoomedInResampler(QgsBilinearRasterResampler())
            rf.setMaxOversampling(1.0)
    except Exception:
        pass
    try:
        props = layer.elevationProperties()
        if props is not None:
            props.setEnabled(True)
    except Exception:
        pass


def _set_metadata(layer, basemap, layer_def):
    metadata = layer.metadata()
    metadata.setTitle("{} ({})".format(basemap.name, basemap.provider_name))
    if layer_def.attribution:
        metadata.setRights([layer_def.attribution])
    if basemap.license:
        metadata.setLicenses([basemap.license])
    layer.setMetadata(metadata)
    layer.setCustomProperty(PROP_ID, basemap.id)
    layer.setCustomProperty(PROP_ROLE, layer_def.role)
    layer.setCustomProperty(PROP_KIND, basemap.kind)


def build_layers(basemap, key="", vector_cache=None):
    """Return the QGIS layers for a basemap or overlay, topmost first."""
    if vector_cache is None:
        vector_cache = {}
    if basemap.key and not key:
        raise MissingKeyError(basemap.key)

    layers = []
    for layer_def in basemap.layers:
        if len(basemap.layers) > 1 and layer_def.title:
            name = layer_def.title
        else:
            name = "{} ({})".format(basemap.name, basemap.provider_name)

        if layer_def.type == "xyz":
            params = [
                ("type", "xyz"),
                ("url", fill_key(layer_def.url, key)),
                ("zmin", layer_def.zmin),
                ("zmax", layer_def.zmax),
            ]
            if layer_def.interpretation:
                params.append(("interpretation", layer_def.interpretation))
            if layer_def.tile_pixel_ratio:
                params.append(("tilePixelRatio", layer_def.tile_pixel_ratio))
            uri = encode_uri(params)
            layer = QgsRasterLayer(uri, name, "wms")
            if layer.isValid() and layer_def.renderer:
                _apply_elevation_renderer(layer, layer_def.renderer, z_factor=layer_def.z_factor)

        elif layer_def.type == "vectortile":
            style_url = fill_key(layer_def.style_url, key)
            tiles, zmin, zmax = resolve_vector_source(style_url, vector_cache)
            uri = encode_uri(
                [
                    ("type", "xyz"),
                    ("url", tiles),
                    ("zmin", zmin),
                    ("zmax", zmax),
                    ("styleUrl", style_url),
                ]
            )
            layer = QgsVectorTileLayer(uri, name)
            if layer.isValid():
                ok, message = _apply_default_style(layer)
                if not ok and message:
                    layer.setCustomProperty("basemap/style_warning", message)

        elif layer_def.type == "wms":
            params = [
                ("contextualWMSLegend", "0"),
                ("crs", layer_def.crs),
                ("dpiMode", "7"),
                ("format", layer_def.format),
                ("layers", layer_def.layers),
                ("styles", layer_def.styles),
                ("url", fill_key(layer_def.url, key)),
            ]
            uri = encode_uri(params)
            layer = QgsRasterLayer(uri, name, "wms")

        elif layer_def.type == "wmts":
            params = [
                ("contextualWMSLegend", "0"),
                ("crs", layer_def.crs),
                ("dpiMode", "7"),
                ("format", layer_def.format),
                ("layers", layer_def.layers),
                ("styles", layer_def.styles),
                ("tileMatrixSet", layer_def.tile_matrix_set),
                ("url", fill_key(layer_def.url, key)),
            ]
            uri = encode_uri(params)
            layer = QgsRasterLayer(uri, name, "wms")

        elif layer_def.type == "arcgis_image":
            url = fill_key(layer_def.url, key).rstrip("/")
            uri = "crs='EPSG:3857' format='PNG32' url='{}'".format(url)
            layer = QgsRasterLayer(uri, name, "arcgismapserver")

        else:
            raise BasemapError("Unsupported layer type: {}".format(layer_def.type))

        if not layer.isValid():
            raise BasemapError("Could not open '{}'".format(name))
        _set_metadata(layer, basemap, layer_def)
        layers.append(layer)
    return layers

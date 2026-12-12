"""Turns catalog entries into QGIS map layers."""

import json
import time

from qgis.core import (
    QgsBlockingNetworkRequest,
    QgsSettings,
    QgsDataSourceUri,
    QgsRasterLayer,
    QgsVectorTileLayer,
)
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest

from .compat import enum_value, qbytes_to_str

PROP_ID = "basemap/id"
PROP_ROLE = "basemap/role"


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
VECTOR_CACHE_TTL = 24 * 3600  # OpenFreeMap rolls its tile URLs roughly weekly


def _load_disk_cache():
    try:
        return json.loads(QgsSettings().value(VECTOR_CACHE_KEY, "") or "{}")
    except ValueError:
        return {}


def store_vector_source(style_url, resolved, cache=None):
    """Remember a resolved source in memory and in the QGIS settings."""
    if cache is not None:
        cache[style_url] = (time.time(), resolved)
    disk = _load_disk_cache()
    disk[style_url] = {"t": time.time(), "v": list(resolved)}
    QgsSettings().setValue(VECTOR_CACHE_KEY, json.dumps(disk))


def cached_vector_source(style_url, cache=None):
    """Return a resolved source without any network call, or None."""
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


def parse_vector_source(style, fetch):
    """Pick the vector source of a MapLibre style; ``fetch`` loads TileJSON."""
    for source in style.get("sources", {}).values():
        if source.get("type") != "vector":
            continue
        tilejson = source
        if "url" in source and "tiles" not in source:
            tilejson = fetch(source["url"])
        tiles = tilejson.get("tiles") or []
        if tiles:
            return (
                tiles[0],
                int(tilejson.get("minzoom", 0)),
                int(tilejson.get("maxzoom", 14)),
            )
    return None


def resolve_vector_source(style_url, cache):
    """Find the tile template and zoom range behind a MapLibre style URL.

    OpenFreeMap (and others) version their tile URLs, so the template is read
    from the style's TileJSON instead of being hard-coded. The answer is kept
    for a day, so only the first load of the day waits for it.
    """
    resolved = cached_vector_source(style_url, cache)
    if resolved:
        return resolved
    resolved = parse_vector_source(fetch_json(style_url), fetch_json)
    if not resolved:
        raise BasemapError("{}: no vector tile source in style".format(style_url))
    store_vector_source(style_url, resolved, cache)
    return resolved


def _apply_default_style(layer):
    """Load the style named by ``styleUrl``; tolerant of API differences."""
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


def build_layers(basemap, key="", vector_cache=None):
    """Return the QGIS layers for a basemap, topmost first.

    Raises MissingKeyError or BasemapError; nothing is added to the project here.
    """
    if vector_cache is None:
        vector_cache = {}
    if basemap.key and not key:
        raise MissingKeyError(basemap.key)

    layers = []
    for layer_def in basemap.layers:
        if len(basemap.layers) > 1:
            name = layer_def.title
        else:
            name = "{} ({})".format(basemap.name, basemap.provider_name)

        if layer_def.type == "xyz":
            uri = encode_uri(
                [
                    ("type", "xyz"),
                    ("url", fill_key(layer_def.url, key)),
                    ("zmin", layer_def.zmin),
                    ("zmax", layer_def.zmax),
                ]
            )
            layer = QgsRasterLayer(uri, name, "wms")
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
                    # Keep the layer (QGIS draws a default style) but say so.
                    layer.setCustomProperty("basemap/style_warning", message)
        else:
            raise BasemapError("Unsupported layer type: {}".format(layer_def.type))

        if not layer.isValid():
            raise BasemapError("Could not open '{}'".format(name))
        _set_metadata(layer, basemap, layer_def)
        layers.append(layer)
    return layers

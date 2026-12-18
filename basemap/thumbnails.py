"""Gallery thumbnails, rendered automatically in the background (Blend style).

Blend thumbnail strategy:
- Imagery uses a classic flattened World view (iconic Earth-from-space row).
- Streets, Canvas, Terrain & Relief, Land Cover & Ocean, and Overlays render
  at tailored localized showcase extents (city, Alps, ocean shelf, coast,
  harbor/rail/trail hubs) so every card reveals its true cartographic style.
- Transparent Overlays are composited over a subtle neutral or satellite base
  during thumbnail generation so seamarks, rail lines, trails, and labels are
  immediately visible.

Each rendered PNG is cached once in ``<QGIS profile>/basemap/thumbnails_blend``;
locked basemaps use offline previews until the user configures an API key.
"""

import json
import os
from urllib.parse import urljoin

from qgis.core import (
    QgsApplication,
    QgsBilinearRasterResampler,
    QgsCoordinateReferenceSystem,
    QgsMapRendererParallelJob,
    QgsMapSettings,
    QgsNetworkAccessManager,
    QgsRasterLayer,
    QgsRectangle,
)
from qgis.PyQt.QtCore import QObject, QSize, QUrl, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtNetwork import QNetworkRequest

from .catalog import PLUGIN_DIR
from .compat import qbytes_to_str
from .layer_factory import (
    BasemapError,
    build_layers,
    cached_vector_source,
    encode_uri,
    fill_key,
    parse_vector_source,
    store_vector_source,
)

BUNDLED_DIR = os.path.join(PLUGIN_DIR, "data", "thumbnails")

SIZE = (354, 222)  # 3x supersampled for razor-sharp icons at 100%-300% HiDPI
OUTPUT_DPI = 192   # 2x logical DPI: crisp vector label sizing & clean XYZ zoom selection
ASPECT = SIZE[1] / float(SIZE[0])
WORLD_X = 20037508.342789244  # Web Mercator half-width
CENTER_Y = 1500000.0  # shift north a little: less Antarctica, more land

# Slow service / overlay types queued AFTER fast XYZ & vector basemaps
DEFERRED_TYPES = {"arcgis_image", "wms", "wmts"}

# Lightweight backdrops used ONLY when rendering transparent overlay previews
BACKDROP_LIGHT_URL = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}"
)
BACKDROP_SAT_URL = (
    "https://server.arcgisonline.com/ArcGIS/rest/services/"
    "World_Imagery/MapServer/tile/{z}/{y}/{x}"
)
DARK_BACKDROP_OVERLAYS = {"ov_eox_labels", "ov_esri_transportation"}


def _rect(cx, cy, half_w):
    half_h = half_w * ASPECT
    return QgsRectangle(cx - half_w, cy - half_h, cx + half_w, cy + half_h)


def _world_extent():
    return _rect(0.0, CENTER_Y, WORLD_X)


# Per-item showcase extents (EPSG:3857)
ITEM_EXTENTS = {
    "ofm_positron": _rect(951500.0, 6002500.0, 2200.0),  # Zurich city labels
    "ofm_dark": _rect(1100000.0, 5900000.0, 1200000.0),  # Europe borders (dark)
    "ofm_fiord": _rect(1100000.0, 5900000.0, 1200000.0),  # Europe borders (fiord)
    "esri_ocean": _rect(-900000.0, 4400000.0, 2200000.0),  # Atlantic shelf
    "esri_landcover_10m": _rect(6515000.0, 2703000.0, 25000.0),  # Muscat coast LULC
    "gebco_bathymetry": _rect(1600000.0, 4450000.0, 1600000.0),  # Mediterranean basin
    "nasa_black_marble": _rect(2000000.0, 4600000.0, 3200000.0),  # Night lights
    "ov_openseamap": _rect(1131000.0, 7252000.0, 6000.0),  # Kiel Fjord seamarks
    "ov_openrailwaymap": _rect(950500.0, 6004000.0, 5000.0),  # Zurich HB rail hub
    "ov_waymarked_hiking": _rect(883000.0, 5874000.0, 10000.0),  # Swiss Alps trails
    "ov_eox_labels": _rect(951500.0, 6002500.0, 90000.0),  # Switzerland EOX labels
    "ov_esri_transportation": _rect(951500.0, 6002500.0, 9000.0),  # Zurich roads
}

# Category fallback extents (also used for user-added entries in user_basemaps.json)
CATEGORY_EXTENTS = {
    "imagery": _world_extent(),  # Blend: flattened world for Imagery
    "streets": _rect(951500.0, 6002500.0, 5500.0),  # Zurich streets & lake
    "canvas": _rect(951500.0, 6002500.0, 9500.0),  # Zurich metropolitan canvas
    "topographic": _rect(883000.0, 5874000.0, 22000.0),  # Swiss Alps relief & DEM
    "thematic": _rect(6515000.0, 2703000.0, 25000.0),  # Regional coastal showcase
    "overlays": _rect(951500.0, 6002500.0, 7000.0),  # Zurich overlay showcase
}


def cache_dir():
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "basemap", "thumbnails_blend_hd")


def cached_thumbnail_path(basemap_id):
    """Profile-cached live provider thumbnail for a basemap, or ''."""
    if not basemap_id or os.path.basename(basemap_id) != basemap_id:
        return ""
    path = os.path.join(cache_dir(), basemap_id + ".png")
    return path if os.path.exists(path) else ""


def thumbnail_path(basemap_id):
    """Existing thumbnail file for a basemap (live cache preferred over bundled), or ''."""
    cached = cached_thumbnail_path(basemap_id)
    if cached:
        return cached
    if not basemap_id or os.path.basename(basemap_id) != basemap_id:
        return ""
    bundled = os.path.join(BUNDLED_DIR, basemap_id + ".png")
    return bundled if os.path.exists(bundled) else ""


def extent_for(basemap):
    """Return the Blend preview extent for a catalog entry."""
    if basemap.id in ITEM_EXTENTS:
        return ITEM_EXTENTS[basemap.id]
    return CATEGORY_EXTENTS.get(basemap.category, _world_extent())


def _backdrop_for(basemap):
    """Build a subtle XYZ backdrop layer for transparent overlay thumbnails."""
    if not basemap.is_overlay:
        return None
    if basemap.id in DARK_BACKDROP_OVERLAYS:
        url, zmax = BACKDROP_SAT_URL, 19
    else:
        url, zmax = BACKDROP_LIGHT_URL, 16
    uri = encode_uri([("type", "xyz"), ("url", url), ("zmin", 0), ("zmax", zmax)])
    layer = QgsRasterLayer(uri, "_thumb_backdrop", "wms")
    return layer if layer.isValid() else None


def _bg_color_for(basemap):
    bid = basemap.id.lower()
    if any(k in bid for k in ("dark", "black", "fiord", "night")):
        return QColor("#11161f")
    return QColor("white")


def _is_deferred(basemap):
    return basemap.is_overlay or any(layer.type in DEFERRED_TYPES for layer in basemap.layers)


class ThumbnailRenderer(QObject):
    thumbnailReady = pyqtSignal(str)

    def __init__(self, catalog, key_store, vector_cache, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.key_store = key_store
        self.vector_cache = vector_cache
        self.queue = []
        self.failed = set()
        self.job = None
        self.job_layers = []
        self.reply = None
        self.current = None

    def start(self, force=False):
        """Queue basemaps that still need a thumbnail (fast maps first, overlays/WMS after)."""
        if force:
            self.failed.clear()
        fast, deferred = [], []
        # Walk categories in gallery display order so visible top rows render first
        ordered = []
        seen = set()
        for cat_id, _ in self.catalog.categories:
            for bm in self.catalog.in_category(cat_id):
                if bm.id not in seen:
                    ordered.append(bm)
                    seen.add(bm.id)
        for bm in self.catalog.basemaps:
            if bm.id not in seen:
                ordered.append(bm)

        for basemap in ordered:
            if basemap.id in self.queue or basemap.id == self.current:
                continue
            if basemap.id in self.failed:
                continue
            if not force and cached_thumbnail_path(basemap.id):
                continue
            if basemap.key and not self.key_store.get(basemap.key):
                continue
            if _is_deferred(basemap):
                deferred.append(basemap.id)
            else:
                fast.append(basemap.id)

        self.queue.extend(fast)
        self.queue.extend(deferred)
        if self.current is None:
            self._next()

    def stop(self):
        self.queue = []
        self.current = None
        if self.job is not None:
            self.job.cancelWithoutBlocking()
        if self.reply is not None:
            self.reply.abort()

    # ------------------------------------------------------------ internals
    def _next(self):
        self.current = None
        self.job = None
        self.job_layers = []
        if not self.queue:
            return
        self.current = self.queue.pop(0)
        basemap = self.catalog.get(self.current)
        if basemap is None:
            return self._next()
        key = self.key_store.get(basemap.key) if basemap.key else ""
        style_urls = [
            fill_key(lyr.style_url, key)
            for lyr in basemap.layers
            if lyr.type == "vectortile"
        ]
        missing = [u for u in style_urls if not cached_vector_source(u, self.vector_cache)]
        if missing:
            self._resolve_async(missing[0])
        else:
            self._render(basemap)

    def _get(self, url, callback):
        self.reply = QgsNetworkAccessManager.instance().get(QNetworkRequest(QUrl(url)))
        reply = self.reply

        def finished():
            self.reply = None
            data = None
            try:
                data = json.loads(qbytes_to_str(reply.readAll()))
            except ValueError:
                data = None
            reply.deleteLater()
            if self.current is not None:
                callback(data)

        reply.finished.connect(finished)

    def _resolve_async(self, style_url):
        def on_style(style):
            if not style:
                return self._fail()
            for source in style.get("sources", {}).values():
                if source.get("type") == "vector" and "url" in source and "tiles" not in source:
                    tj_url = urljoin(style_url, source["url"])
                    return self._get(tj_url, lambda tj: on_tilejson(style, tj))
            on_tilejson(style, None)

        def on_tilejson(style, tilejson):
            resolved = parse_vector_source(style, lambda _url: tilejson or {}, base_url=style_url)
            if not resolved:
                return self._fail()
            store_vector_source(style_url, resolved, self.vector_cache)
            self._next_same()

        self._get(style_url, on_style)

    def _next_same(self):
        self.queue.insert(0, self.current)
        self._next()

    def _fail(self):
        self.failed.add(self.current)
        self._next()

    def _render(self, basemap):
        key = self.key_store.get(basemap.key) if basemap.key else ""
        try:
            layers = build_layers(basemap, key=key, vector_cache=self.vector_cache)
        except BasemapError:
            return self._fail()
        backdrop = _backdrop_for(basemap)
        if backdrop is not None:
            layers.append(backdrop)
        for lyr in layers:
            if isinstance(lyr, QgsRasterLayer):
                rf = lyr.resampleFilter()
                if rf is not None:
                    rf.setZoomedInResampler(QgsBilinearRasterResampler())
                    rf.setZoomedOutResampler(QgsBilinearRasterResampler())
        self.job_layers = layers

        settings = QgsMapSettings()
        settings.setLayers(self.job_layers)
        settings.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
        settings.setExtent(extent_for(basemap))
        settings.setOutputSize(QSize(*SIZE))
        settings.setOutputDpi(OUTPUT_DPI)
        scoped_flags = getattr(QgsMapSettings, "Flag", None)
        for flag_name in ("Antialiasing", "HighQualityImageTransforms", "UseRenderingOptimization"):
            flag = (
                getattr(scoped_flags, flag_name, None)
                if scoped_flags is not None
                else getattr(QgsMapSettings, flag_name, None)
            )
            if flag is not None:
                settings.setFlag(flag, True)
        settings.setBackgroundColor(_bg_color_for(basemap))
        self.job = QgsMapRendererParallelJob(settings)
        self.job.finished.connect(self._on_rendered)
        self.job.start()

    def _on_rendered(self):
        job, basemap_id = self.job, self.current
        if job is None or basemap_id is None:
            return
        image = job.renderedImage()
        if job.errors() or image.isNull() or all(
            image.pixel(x, y) == image.pixel(0, 0)
            for x in range(0, image.width(), 6) for y in range(0, image.height(), 6)
        ):
            self.failed.add(basemap_id)
        else:
            os.makedirs(cache_dir(), exist_ok=True)
            path = os.path.join(cache_dir(), basemap_id + ".png")
            if image.save(path, "PNG"):
                self.thumbnailReady.emit(basemap_id)
        self._next()

"""Gallery thumbnails, rendered automatically in the background.

The first time the gallery opens, each basemap without a thumbnail is rendered
once (the whole world) and saved in the QGIS profile.
Rendering is non-blocking: one basemap at a time, so QGIS stays responsive.
"""

import json
import os

from qgis.core import (
    QgsApplication,
    QgsCoordinateReferenceSystem,
    QgsMapRendererParallelJob,
    QgsMapSettings,
    QgsNetworkAccessManager,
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
    parse_vector_source,
    store_vector_source,
)

BUNDLED_DIR = os.path.join(PLUGIN_DIR, "data", "thumbnails")

SIZE = (236, 148)  # 2x the gallery thumbnail, for sharp icons
WORLD_X = 20037508.342789244  # Web Mercator half-width
CENTER_Y = 1500000.0  # shift north a little: less Antarctica, more land


def cache_dir():
    # "world" in the folder name: thumbnails from older versions are not reused.
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "basemap", "thumbnails_world")


def thumbnail_path(basemap_id):
    """Existing thumbnail file for a basemap, or ''."""
    if not basemap_id or os.path.basename(basemap_id) != basemap_id:
        return ""
    path = os.path.join(cache_dir(), basemap_id + ".png")
    return path if os.path.exists(path) else ""


def _extent():
    """The whole world, cropped to the thumbnail's aspect ratio."""
    half_h = WORLD_X * SIZE[1] / SIZE[0]
    return QgsRectangle(-WORLD_X, CENTER_Y - half_h, WORLD_X, CENTER_Y + half_h)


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
        """Queue every basemap that still needs a thumbnail."""
        if force:
            self.failed.clear()
        for basemap in self.catalog.basemaps:
            if basemap.id in self.queue or basemap.id == self.current:
                continue
            if basemap.id in self.failed:
                continue
            if not force and thumbnail_path(basemap.id):
                continue
            if basemap.key and not self.key_store.get(basemap.key):
                continue
            self.queue.append(basemap.id)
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
        style_urls = [l.style_url for l in basemap.layers if l.type == "vectortile"]
        missing = [u for u in style_urls if not cached_vector_source(u, self.vector_cache)]
        if missing:
            self._resolve_async(missing[0])  # comes back to _render via callbacks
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
                pass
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
                    return self._get(source["url"], lambda tj: on_tilejson(style, tj))
            on_tilejson(style, None)

        def on_tilejson(style, tilejson):
            resolved = parse_vector_source(style, lambda _url: tilejson or {})
            if not resolved:
                return self._fail()
            store_vector_source(style_url, resolved, self.vector_cache)
            self._next_same()

        self._get(style_url, on_style)

    def _next_same(self):
        """Continue with the current basemap (its vector source is now cached)."""
        self.queue.insert(0, self.current)
        self._next()

    def _fail(self):
        self.failed.add(self.current)
        self._next()

    def _render(self, basemap):
        key = self.key_store.get(basemap.key) if basemap.key else ""
        try:
            self.job_layers = build_layers(basemap, key=key, vector_cache=self.vector_cache)
        except BasemapError:
            return self._fail()
        settings = QgsMapSettings()
        settings.setLayers(self.job_layers)
        settings.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
        settings.setExtent(_extent())
        settings.setOutputSize(QSize(*SIZE))
        settings.setBackgroundColor(QColor("white"))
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
            if job.renderedImage().save(path, "PNG"):
                self.thumbnailReady.emit(basemap_id)
        self._next()

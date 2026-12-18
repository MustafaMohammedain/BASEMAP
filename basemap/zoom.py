"""Bounded raster fallback for missing centre tiles, using the native XYZ provider."""
import re
from time import monotonic
from urllib.parse import unquote

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform,
                       QgsNetworkAccessManager, QgsProject, QgsRasterLayer)
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtNetwork import QNetworkRequest

from .compat import enum_value
from .layer_factory import PROP_ID, PROP_ROLE


def tile(x, y, z):
    half = 20037508.342789244
    return int((1 + x / half) * 2 ** (z - 1)), int((1 - y / half) * 2 ** (z - 1))


def template(source):
    match = re.search(r"(?:^|&)url=([^&]+)", source)
    return unquote(match.group(1)).split("?")[0] if match else ""


def ceiling(layer):
    match = re.search(r"(?:^|&)zmax=(\d+)", layer.source())
    return int(match.group(1)) if match else None


def limit(layer, z):
    old = layer.source()
    uri = re.sub(r"(^|&)zmax=\d+", lambda m: m[1]+"zmax="+str(z), old)
    if uri == old:
        return
    opacity = layer.opacity()
    layer.setDataSource(uri, layer.name(), layer.providerType())
    if not layer.isValid():
        layer.setDataSource(old, layer.name(), layer.providerType())
    layer.setOpacity(opacity)
    layer.triggerRepaint()


class ZoomGuard:
    def __init__(self, canvas, catalog):
        self.enabled = True
        self.canvas = canvas
        self.catalog = catalog
        self.gaps = {}
        self.timer = QTimer(canvas)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.refresh)
        self.network = QgsNetworkAccessManager.instance()
        self.network.finished.connect(self.finished)
        canvas.extentsChanged.connect(self.schedule)
        canvas.layersChanged.connect(self.schedule)
        self.schedule()

    def stop(self):
        self.network.finished.disconnect(self.finished)
        self.canvas.extentsChanged.disconnect(self.schedule)
        self.canvas.layersChanged.disconnect(self.schedule)
        self.timer.stop()
        self.timer.deleteLater()

    def schedule(self, *args):
        self.timer.start(220)

    def centre(self):
        settings = self.canvas.mapSettings()
        transform = QgsCoordinateTransform(settings.destinationCrs(),
                                          QgsCoordinateReferenceSystem("EPSG:3857"),
                                          QgsProject.instance())
        try:
            p = transform.transform(self.canvas.extent().center())
            return p.x(), p.y()
        except Exception:
            return None

    def bases(self):
        for layer in self.canvas.layers():
            if not isinstance(layer, QgsRasterLayer) or layer.customProperty(PROP_ROLE) != "base":
                continue
            bm = self.catalog.get(layer.customProperty(PROP_ID, ""))
            if not bm:
                continue
            for d in bm.layers:
                base_url = d.url.split("?")[0]
                if d.type == "xyz" and d.role == "base" and template(layer.source()) == base_url:
                    yield layer, d

    def finished(self, reply):
        if not self.enabled:
            return
        status = reply.attribute(
            enum_value(QNetworkRequest, "Attribute", "HttpStatusCodeAttribute")
        )
        if status not in (404, 410):
            return
        url = reply.request().url().toString().split("?")[0]
        for layer, d in self.bases():
            pattern = re.escape(d.url.split("?")[0])
            for axis in "xyz":
                pattern = pattern.replace(re.escape("{"+axis+"}"), "(?P<"+axis+">[0-9]+)")
            hit = re.fullmatch(pattern, url)
            if not hit or not all(k in hit.groupdict() for k in "xyz"):
                continue
            z, x, y = [int(hit[k]) for k in "zxy"]
            if not max(d.zmin, d.zmax - 6) < z <= d.zmax:
                continue
            if len(self.gaps) >= 512:
                self.gaps.pop(next(iter(self.gaps)))
            self.gaps[layer.id(), z, x, y] = monotonic() + 300
            self.schedule()

    def refresh(self):
        pos = self.centre()
        if not pos:
            return
        for layer, d in self.bases():
            manual = int(layer.customProperty("basemap/zoomLimit", 0))
            target = min(d.zmax, manual) if manual else d.zmax
            if not manual and self.enabled:
                for z in range(max(d.zmin, d.zmax - 6) + 1, d.zmax + 1):
                    if self.gaps.get((layer.id(), z, *tile(*pos, z)), 0) > monotonic():
                        target = z - 1
                        break
            if ceiling(layer) is not None and ceiling(layer) != target:
                limit(layer, target)
            if target != d.zmax and not manual:
                self.timer.start(300100)

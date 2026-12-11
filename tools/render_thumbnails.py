"""Render the gallery thumbnails (dev tool, not shipped in the plugin zip).

How to run: QGIS > Plugins > Python Console > Show Editor > open this file > Run.
Every thumbnail shows the whole world. PNGs are
written to basemap/data/thumbnails/<id>.png; the gallery uses them
automatically and falls back to a drawn placeholder when one is missing.

Keyed basemaps (CARTO) are rendered only if you have saved a key.
Only a handful of tiles are requested per basemap.
"""

import importlib
import os
import sys

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsMapRendererSequentialJob,
    QgsMapSettings,
    QgsRectangle,
)
from qgis.PyQt.QtCore import QEventLoop, QSize
from qgis.PyQt.QtGui import QColor

# Folder that contains the 'basemap' package. Change it if your repo lives elsewhere.
REPO_DIR = r"D:\PROJECTS & APPS\03 GeoTools\BASEMAP"
OUT_DIR = os.path.join(REPO_DIR, "basemap", "data", "thumbnails")

SIZE = (184, 120)  # 2x the gallery thumbnail (92 x 60) for sharp HiDPI icons
ONLY = []  # e.g. ["esri_imagery"] to render a subset


def load_plugin_modules():
    try:
        if not hasattr(importlib.import_module("basemap"), "classFactory"):
            raise ImportError
    except ImportError:
        sys.modules.pop("basemap", None)
        sys.path.insert(0, REPO_DIR)
    return (
        importlib.import_module("basemap.catalog"),
        importlib.import_module("basemap.layer_factory"),
        importlib.import_module("basemap.keys"),
    )


def extent_3857():
    """Same world view the plugin uses for its automatic thumbnails."""
    half_w = 20037508.342789244
    half_h = half_w * SIZE[1] / SIZE[0]
    return QgsRectangle(-half_w, 1500000.0 - half_h, half_w, 1500000.0 + half_h)


def render(layers, path):
    settings = QgsMapSettings()
    settings.setLayers(layers)  # topmost first, same as the catalog
    settings.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    settings.setExtent(extent_3857())
    settings.setOutputSize(QSize(*SIZE))
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    loop = QEventLoop()
    job.finished.connect(loop.quit)
    job.start()
    loop.exec()
    return job.renderedImage().save(path, "PNG")


def main():
    catalog_mod, factory, keys_mod = load_plugin_modules()
    catalog = catalog_mod.Catalog()
    store = keys_mod.KeyStore()
    os.makedirs(OUT_DIR, exist_ok=True)
    for basemap in catalog.basemaps:
        if ONLY and basemap.id not in ONLY:
            continue
        key = store.get(basemap.key) if basemap.key else ""
        if basemap.key and not key:
            print("skip {} (no {} key)".format(basemap.id, basemap.key))
            continue
        try:
            layers = factory.build_layers(basemap, key=key)
        except factory.BasemapError as exc:
            print("FAILED {}: {}".format(basemap.id, exc))
            continue
        path = os.path.join(OUT_DIR, basemap.id + ".png")
        ok = render(layers, path)
        print("{} {}".format("saved" if ok else "FAILED", path))
    print("Done. Reload the plugin to see the new thumbnails.")


main()

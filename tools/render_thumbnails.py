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

SIZE = (354, 222)  # 3x the gallery thumbnail (118 x 74) for sharp HiDPI icons
OUTPUT_DPI = 192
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
        importlib.import_module("basemap.thumbnails"),
    )


def render(basemap, layers, path, thumbs_mod):
    settings = QgsMapSettings()
    settings.setLayers(layers)  # topmost first, same as the catalog
    settings.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    settings.setExtent(thumbs_mod.extent_for(basemap))
    settings.setOutputSize(QSize(*SIZE))
    settings.setOutputDpi(OUTPUT_DPI)
    settings.setBackgroundColor(thumbs_mod._bg_color_for(basemap))
    job = QgsMapRendererSequentialJob(settings)
    loop = QEventLoop()
    job.finished.connect(loop.quit)
    job.start()
    loop.exec()
    return job.renderedImage().save(path, "PNG")


def main():
    catalog_mod, factory, keys_mod, thumbs_mod = load_plugin_modules()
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
        backdrop = thumbs_mod._backdrop_for(basemap)
        if backdrop is not None:
            layers.append(backdrop)
        path = os.path.join(OUT_DIR, basemap.id + ".png")
        ok = render(basemap, layers, path, thumbs_mod)
        print("{} {}".format("saved" if ok else "FAILED", path))
    print("Done. Reload the plugin to see the new thumbnails.")


main()

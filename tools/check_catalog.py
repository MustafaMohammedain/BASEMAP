"""Phase 0 check: open every catalog entry in QGIS and report problems.

How to run: QGIS > Plugins > Python Console > Show Editor > open this file > Run.
Run it once in QGIS 3.44 LTR and once in QGIS 4.x. Nothing is added to the project.

For each basemap it reports:
  * whether QGIS can open every layer (and the vector-tile style result),
  * the HTTP status of one tile at the catalog's max zoom near the test point,
  * for Esri services, whether the catalog attribution matches the live
    service "copyrightText".
"""

import importlib
import json
import math
import sys

from qgis.core import QgsBlockingNetworkRequest
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest

# Folder that contains the 'basemap' package. Change it if your repo lives elsewhere.
REPO_DIR = r"D:\PROJECTS & APPS\03 GeoTools\BASEMAP"
TEST_LON, TEST_LAT = 58.40, 23.59  # Muscat; change to test another area


def load_plugin_modules():
    """Use the installed plugin if QGIS has it, else the repo copy."""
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
        importlib.import_module("basemap.compat"),
    )


catalog_mod, factory, keys_mod, compat = load_plugin_modules()


def tile_xy(lon, lat, zoom):
    n = 2 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    y = int((1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n)
    return x, y


def http_get(url):
    request = QgsBlockingNetworkRequest()
    error = request.get(QNetworkRequest(QUrl(url)))
    reply = request.reply()
    status = reply.attribute(
        compat.enum_value(QNetworkRequest, "Attribute", "HttpStatusCodeAttribute")
    )
    return error, status, reply.content()


def esri_copyright(tile_url):
    service = tile_url.split("/tile/")[0] + "?f=json"
    error, status, content = http_get(service)
    if status != 200:
        return None
    try:
        return json.loads(compat.qbytes_to_str(content)).get("copyrightText", "")
    except ValueError:
        return None


def main():
    catalog = catalog_mod.Catalog()
    store = keys_mod.KeyStore()
    print("BASEMAP catalog check - {} entries".format(len(catalog.basemaps)))
    for warning in catalog.warnings:
        print("  CATALOG WARNING:", warning)
    problems = 0
    for basemap in catalog.basemaps:
        key = store.get(basemap.key) if basemap.key else ""
        print("\n[{}] {} ({})".format(basemap.id, basemap.name, basemap.provider_name))
        if basemap.key and not key:
            print("  SKIPPED: no {} key saved (BASEMAP > API keys...)".format(basemap.key))
            continue
        try:
            layers = factory.build_layers(basemap, key=key)
            print("  open: OK ({} layer(s))".format(len(layers)))
            for layer in layers:
                warning = layer.customProperty("basemap/style_warning")
                if warning:
                    print("  style warning:", warning)
        except factory.BasemapError as exc:
            problems += 1
            print("  open: FAILED -", exc)
            continue
        for layer_def in basemap.layers:
            if layer_def.type != "xyz":
                continue
            x, y = tile_xy(TEST_LON, TEST_LAT, layer_def.zmax)
            url = (
                factory.fill_key(layer_def.url, key)
                .replace("{z}", str(layer_def.zmax))
                .replace("{x}", str(x))
                .replace("{y}", str(y))
            )
            _, status, content = http_get(url)
            flag = "OK" if status == 200 and len(content) > 0 else "CHECK"
            if flag != "OK":
                problems += 1
            print("  tile z{} '{}': HTTP {} - {} bytes [{}]".format(
                layer_def.zmax, layer_def.title, status, len(content), flag))
            if "arcgisonline.com" in layer_def.url:
                live = esri_copyright(layer_def.url)
                ours = layer_def.attribution.replace("Powered by Esri. ", "")
                if live is None:
                    print("  esri copyrightText: could not read")
                elif live.strip() != ours.strip():
                    problems += 1
                    print("  esri copyrightText DIFFERS:\n    live: {}\n    ours: {}".format(live, ours))
                else:
                    print("  esri copyrightText: matches")
    print("\nDone - {} item(s) to look at.".format(problems))
    print("Note: Esri returns a 'Map data not yet available' image beyond its "
          "coverage, which still reports HTTP 200. Look at the map at max zoom too.")


main()

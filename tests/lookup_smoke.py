"""Exercise vector metadata requests against local files in QGIS Python."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from qgis.core import QgsApplication
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from basemap import layer_factory
from basemap.catalog import Catalog
from basemap.vector_lookup import Lookup


class Settings:
    values = {}

    def value(self, key, default):
        return self.values.get(key, default)

    def setValue(self, key, value):
        self.values[key] = value


def wait():
    start = time.monotonic()
    while not events and time.monotonic() - start < 5:
        app.processEvents()
        time.sleep(.005)


with TemporaryDirectory() as path:
    app = QgsApplication([], True, path)
    app.initQgis()
    layer_factory.QgsSettings = Settings
    cache = {}
    lookup = Lookup(cache)
    bm = Catalog().get("ofm_liberty")
    style = Path(path)/"style.json"
    tj = Path(path)/"tiles.json"
    tj.write_text(json.dumps({"tiles":["https://example.org/{z}/{x}/{y}.pbf"],"maxzoom":15}))
    style.write_text(json.dumps({"sources":{"s":{"type":"vector","url":tj.as_uri()}}}))
    bm.layers[0].style_url = style.as_uri()
    events = []
    lookup.prepare(bm, lambda: events.append("cancelled"), events.append)
    lookup.cancel()
    lookup.prepare(bm, lambda: events.append("ready"), events.append)
    wait()
    assert events == ["ready"], events
    assert cache[style.as_uri()][1][2] == 15
    cache.clear()
    style.unlink()
    lookup.prepare(bm, lambda: events.append("cached"), events.append)
    assert events[-1] == "cached"
    events.clear()
    cache.clear()
    Settings.values.clear()
    style.write_text("bad data")
    lookup.prepare(bm, lambda: events.append("unexpected"), events.append)
    wait()
    assert events and events[0].startswith("Could not"), events
    print("Style, TileJSON, cancellation, disk cache and invalid JSON passed")
    app.exitQgis()

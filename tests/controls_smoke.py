"""Run in a standalone QGIS Python process with a temporary profile."""
import os
import sys
import tempfile
import time
from pathlib import Path
from statistics import median

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from qgis.core import QgsApplication, QgsProject, QgsCoordinateReferenceSystem, QgsRectangle
from qgis.gui import QgsMapCanvas
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest
from menu_smoke import Interface, ROOT
from basemap import plugin
from basemap.zoom import tile, ceiling
from basemap.layer_factory import build_layers, MissingKeyError

tmp = tempfile.TemporaryDirectory()
app = QgsApplication([], True, tmp.name)
app.initQgis()
from qgis.PyQt.QtGui import QFontDatabase, QFont
if os.environ.get("PREVIEW"):
    for fn in ("segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/"+fn)
    app.setFont(QFont("Segoe UI", 9))
app.setStyle("Fusion")
plugin.user_catalog_path = lambda: str(Path(tmp.name)/"empty.json")
iface = Interface()
canvas = QgsMapCanvas(iface.window)
iface.mapCanvas = lambda: canvas
canvas.setRenderFlag(False)
canvas.setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
canvas.setExtent(QgsRectangle(6481900,2704800,6482100,2705000))
obj = plugin.BasemapPlugin(iface)
obj._message = lambda *args: None
obj.initGui()
obj.renderer.start = lambda: None
g = obj.gallery
assert len(g.tiles)==37
for name in ("esri_ocean","esri_hillshade","maptiler_outdoor"):
    bm = obj.catalog.get(name)
    assert build_layers(bm,key="example")[0].isValid()
    if bm.key:
        try:
            build_layers(bm)
            raise AssertionError()
        except MissingKeyError:
            pass
obj._sync_gallery()
assert not g.opacity.isEnabled()
select = obj._on_basemap_clicked
select("esri_imagery_hybrid")
obj._sync_gallery()
assert g.labels.isEnabled() and g.labels.isChecked()
g.labels.click()
assert all(not n.itemVisibilityChecked() for n in obj._references())
g.percent.setValue(67)
assert all(abs(l.opacity()-.67)<.001 for l in obj._parts())
assert g.opacity.value()==67
ids = obj.manager._plugin_layer_ids()
select("esri_imagery_hybrid")
assert ids == obj.manager._plugin_layer_ids()
select("esri_hillshade")
obj._sync_gallery()
assert not g.labels.isEnabled()
g.opacity.setValue(72)
g.zoom.setValue(12)
layer=list(obj._parts())[0]
assert ceiling(layer)==12 and abs(layer.opacity()-.72)<.001
g.zoom.setValue(0)
assert ceiling(layer)==16
canvas.setLayers([layer])
guard=obj.guard
class Reply:
    def attribute(self,key):
        return self.status
    def request(self):
        return QNetworkRequest(QUrl(self.url))
reply=Reply()
for z in range(16,8,-1):
    x,y=tile(*guard.centre(),z)
    reply.url=obj.catalog.get("esri_hillshade").layers[0].url.format(z=z,x=x,y=y)
    for code in (403,429,503):
        reply.status=code
        guard.finished(reply)
        guard.refresh()
        assert ceiling(layer)==max(10,z)
    reply.status=404
    guard.finished(reply)
    guard.refresh()
    assert ceiling(layer)==max(10,z-1), (z,ceiling(layer))
canvas.setExtent(QgsRectangle(6100000,2200000,6100200,2200200))
guard.refresh()
assert ceiling(layer)==16
for fn in (lambda:select("esri_hillshade"),obj._sync_gallery,obj._sync_top_menu):
    times=[]
    for _ in range(50):
        t=time.perf_counter()
        fn()
        times.append((time.perf_counter()-t)*1000)
    print(fn.__name__,median(times))
g.resize(g.sizeHint())
g.ensurePolished()
g.show()
app.processEvents()
g.scroll.verticalScrollBar().setValue(0)
app.processEvents()
if os.environ.get("PREVIEW"):
    from basemap import thumbnails
    thumbnails.cache_dir = lambda: str(Path(os.environ["APPDATA"])/"QGIS/QGIS4/profiles/default/basemap/thumbnails_blend_hd")
    for tlist in g.tiles.values():
        for item in tlist:
            item.refresh_icon()
    g.grab().save(os.environ["PREVIEW"])
canvas.setLayers([])
obj.unload()
QgsProject.instance().clear()
iface.window.close()
app.exitQgis()
print("Controls and zoom passed")

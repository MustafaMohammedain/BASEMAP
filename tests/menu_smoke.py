"""Run with QGIS Python in a separate process. No network or profile changes."""
import json
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from qgis.core import QgsApplication, Qgis
from qgis.PyQt.QtCore import QSettings, Qt
from qgis.PyQt.QtWidgets import QMainWindow, QMenu

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import basemap.plugin as plugin
from basemap.compat import enum_value


class Interface:
    def __init__(self):
        self.window = QMainWindow()
        self.help = self.window.menuBar().addMenu("Help")

    def mainWindow(self):
        return self.window

    def helpMenu(self):
        return self.help

    def addToolBar(self, title):
        return self.window.addToolBar(title)


def run(app, directory):
    iface = Interface()
    catalog = directory / "catalog.json"
    plugin.user_catalog_path = lambda: str(catalog)
    settings = QSettings(str(directory / "settings.ini"), enum_value(QSettings, "Format", "IniFormat"))
    plugin.QgsSettings = lambda: settings
    plugin.ThumbnailRenderer.start = lambda self: None
    plugin.Lookup.prepare = lambda self, bm, ready, failed: ready()
    iface.window.resize(720, 550)
    iface.window.show()
    obj = plugin.BasemapPlugin(iface)
    obj.initGui()
    app.processEvents()
    assert iface.window.menuBar().actions()[0].menu() == obj.top_menu
    actions = obj.top_menu.actions()
    assert [a.text() for a in actions if not a.isSeparator()] == [
        "Open gallery\u2026", "Imagery", "Streets", "Terrain && Relief", "Canvas",
        "Toolbar layout", "Automatic zoom fallback", "API keys\u2026",
    ]
    assert all(not a.icon().isNull() for a in actions if not a.isSeparator() and not a.isCheckable())
    assert [len(a.menu().actions()) for a in actions[2:6]] == [4, 4, 5, 6]
    assert set(obj.basemap_actions) == set(obj.gallery.tiles)
    assert "nasa_blue_marble" not in obj.basemap_actions
    switched = []
    obj._apply = lambda b: switched.append(b.id)
    obj.manager.current_id = lambda: switched[-1] if switched else None
    for key, action in obj.basemap_actions.items():
        assert action.toolTip() and action.isCheckable() and action.icon().isNull()
        action.trigger()
        assert switched[-1] == key
        obj.top_menu.aboutToShow.emit()
        assert [k for k, a in obj.basemap_actions.items() if a.isChecked()] == [key]
    switched.clear()
    obj._sync_top_menu()
    assert not any(a.isChecked() for a in obj.basemap_actions.values())
    obj.gallery.tiles["ofm_dark"].click()
    assert switched == ["ofm_dark"]
    obj.toolbar.hide()
    app.processEvents()
    actions[0].trigger()
    app.processEvents()
    assert obj.menu.isVisible() and obj.gallery.isVisible()
    assert obj.gallery.tiles["ofm_dark"].isChecked()
    obj.menu.hide()
    layouts = actions[7].menu().actions()
    assert layouts[0].isChecked()
    layouts[1].trigger()
    assert settings.value(plugin.LAYOUT_KEY) == "below"
    assert obj.button.toolButtonStyle() == enum_value(Qt, "ToolButtonStyle", "ToolButtonTextUnderIcon")
    obj.unload()
    app.processEvents()
    assert len(iface.window.menuBar().actions()) == 1

    catalog.write_text(json.dumps({
        "categories": [{"id": "local", "name": "Local & regional"}, {"id": "empty"}],
        "basemaps": [
            {"id": "local_map", "name": "Survey & imagery", "category": "local", "provider": "esri",
             "layers": [{"type": "xyz", "url": "https://example.org/{z}/{x}/{y}.png", "attribution": "Test"}]},
            *[{"id": k, "hidden": True} for k in ("carto_voyager", "carto_positron", "carto_dark_matter", "maptiler_outdoor")],
        ]
    }), encoding="utf-8")
    obj = plugin.BasemapPlugin(iface)
    obj.initGui()
    titles = [a.text() for a in obj.top_menu.actions()]
    assert "Local && regional" in titles and "empty" not in titles
    assert obj.basemap_actions["local_map"].text() == "Survey && imagery"
    assert not any(title.startswith("API keys") for title in titles)
    layouts = obj.top_menu.findChild(QMenu, "BasemapToolbarLayout").actions()
    assert layouts[1].isChecked()
    layouts[0].trigger()
    assert settings.value(plugin.LAYOUT_KEY) == "beside"
    obj.unload()
    iface.window.close()
    print("QGIS", Qgis.QGIS_VERSION, "menu smoke test passed")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        application = QgsApplication([], True, tmp)
        run(application, Path(tmp))

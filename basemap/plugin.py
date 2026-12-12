"""BASEMAP: a one-click basemap gallery for QGIS."""

import os

from qgis.core import QgsApplication, QgsSettings, QgsProject, QgsRasterLayer
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QCursor, QIcon
from qgis.PyQt.QtWidgets import (
    QApplication,
    QInputDialog,
    QMenu,
    QMessageBox,
    QToolButton,
    QWidgetAction,
)

from .basemap_manager import BasemapManager
from .catalog import PLUGIN_DIR, Catalog, CatalogError
from .compat import QAction, QActionGroup, enum_value, message_level
from .gallery_popup import GalleryWidget
from .keys import KeyStore, ask_for_key
from .layer_factory import BasemapError, MissingKeyError
from .vector_lookup import Lookup
from .thumbnails import ThumbnailRenderer
from .zoom import ZoomGuard, ceiling, limit
from .layer_factory import PROP_ID, PROP_ROLE

TITLE = "BASEMAP"
LAYOUT_KEY = "basemap/toolbarLayout"
LAYOUTS = (("beside", "Wider gap"), ("below", "Label below"))


def menu_icon(name):
    return QIcon(os.path.join(PLUGIN_DIR, "icons", "menu", name + ".svg"))


def user_catalog_path():
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "basemap", "user_basemaps.json")


class BasemapPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.toolbar = None
        self.button = None
        self.menu = None  # popup behind the toolbar button
        self.top_menu = None  # "BASEMAP" in the main menu bar
        self.gallery = None
        self.catalog = None
        self.manager = None
        self.renderer = self.guard = self.lookup = None
        self._current, self._ids = None, []
        self.basemap_actions = {}
        self.key_store = KeyStore()

    # ---------------------------------------------------------------- setup
    def initGui(self):
        try:
            self.catalog = Catalog(user_path=user_catalog_path())
        except CatalogError as exc:
            self._message(str(exc), "Critical", 0)
            return
        for warning in self.catalog.warnings:
            self._message("Catalog: " + warning, "Warning", 8)
        self.manager = BasemapManager(self.catalog, self.key_store)
        self.lookup = Lookup(self.manager._vector_cache)
        if hasattr(self.iface, "mapCanvas"):
            self.guard = ZoomGuard(self.iface.mapCanvas(), self.catalog)
            self.guard.enabled = QgsSettings().value("basemap/fallback", True, type=bool)

        icon = QIcon(os.path.join(PLUGIN_DIR, "icons", "basemap.svg"))
        window = self.iface.mainWindow()

        # Toolbar button with the thumbnail gallery.
        self.gallery = GalleryWidget(self.catalog)
        self.renderer = ThumbnailRenderer(self.catalog, self.key_store, self.manager._vector_cache)
        self.renderer.thumbnailReady.connect(self.gallery.update_thumbnail)
        self.gallery.basemapClicked.connect(self._on_basemap_clicked)
        self.gallery.keysClicked.connect(self._on_keys)
        self.gallery.info.clicked.connect(self._provider_info)
        self.gallery.opacity.valueChanged.connect(self._opacity)
        self.gallery.labels.toggled.connect(self._labels)
        self.gallery.zoom.valueChanged.connect(self._zoom)

        self.menu = QMenu()
        widget_action = QWidgetAction(self.menu)
        widget_action.setDefaultWidget(self.gallery)
        self.menu.addAction(widget_action)
        self.menu.aboutToShow.connect(self._sync_gallery)

        self.button = QToolButton()
        self.button.setIcon(icon)
        self.button.setAccessibleName("Basemap")
        self.button.setToolTip("Choose a basemap")
        self.button.setPopupMode(enum_value(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        self.button.setMenu(self.menu)

        self.toolbar = self.iface.addToolBar(TITLE)
        self.toolbar.setObjectName("BasemapToolbar")
        self.button.setIconSize(self.toolbar.iconSize())
        self.toolbar.iconSizeChanged.connect(self.button.setIconSize)
        self.toolbar.addWidget(self.button)

        # "BASEMAP" menu in the main menu bar, before Help.
        self.top_menu = QMenu(TITLE, window)
        self.top_menu.setObjectName("BasemapMenu")
        self.top_menu.setStyleSheet("""
            QMenu { padding: 5px 9px; min-width: 175px; }
            QMenu::item { padding: 7px 41px 7px 8px; border-radius: 3px; }
            QMenu::item:checked { background: rgba(91, 133, 138, 26); }
            QMenu::indicator {
                subcontrol-position: right center;
                subcontrol-origin: padding;
                right: 8px;
                width: 13px;
                height: 13px;
            }
            QMenu::item:selected { background: rgba(91, 133, 138, 49); color: palette(text); }
            QMenu::separator { height: 1px; margin: 5px 7px; background: palette(midlight); }
        """)
        gallery_action = self.top_menu.addAction(menu_icon("gallery"), "Open gallery…")
        gallery_action.triggered.connect(self._open_gallery)
        self.top_menu.addSeparator()
        for cat_id, cat_name in self.catalog.categories:
            items = self.catalog.in_category(cat_id)
            if not items:
                continue
            icon = cat_id if cat_id in ("imagery", "streets", "topographic", "canvas") else "layers"
            submenu = self.top_menu.addMenu(menu_icon(icon), cat_name.replace("&", "&&"))
            submenu.setToolTipsVisible(True)
            for basemap in items:
                action = QAction(basemap.name.replace("&", "&&"), submenu)
                action.setCheckable(True)
                action.setToolTip(basemap.tooltip())
                action.triggered.connect(lambda _checked=False, b=basemap.id: self._on_basemap_clicked(b))
                submenu.addAction(action)
                self.basemap_actions[basemap.id] = action
        self.top_menu.addSeparator()
        self._add_toolbar_layout_menu()
        fallback = self.top_menu.addAction("Automatic zoom fallback")
        fallback.setCheckable(True)
        fallback.setChecked(QgsSettings().value("basemap/fallback", True, type=bool))
        fallback.toggled.connect(self._fallback)
        if self.catalog.key_providers():
            keys_action = self.top_menu.addAction(menu_icon("key"), "API keys…")
            keys_action.triggered.connect(self._on_keys)
        self.top_menu.aboutToShow.connect(self._sync_top_menu)

        menubar = window.menuBar()
        help_menu = self.iface.helpMenu() if hasattr(self.iface, "helpMenu") else None
        if help_menu is not None:
            menubar.insertMenu(help_menu.menuAction(), self.top_menu)
        else:
            menubar.addMenu(self.top_menu)

    def _fallback(self, enabled):
        QgsSettings().setValue("basemap/fallback", enabled)
        if self.guard:
            self.guard.enabled = enabled
            self.guard.schedule()

    def _add_toolbar_layout_menu(self):
        menu = self.top_menu.addMenu(menu_icon("layout"), "Toolbar layout")
        menu.setObjectName("BasemapToolbarLayout")
        group = QActionGroup(menu)
        group.setExclusive(True)
        current = QgsSettings().value(LAYOUT_KEY, "beside")
        if current not in dict(LAYOUTS):
            current = "beside"
        for key, label in LAYOUTS:
            action = menu.addAction(label)
            action.setData(key)
            action.setCheckable(True)
            group.addAction(action)
            action.setChecked(key == current)
        group.triggered.connect(self._select_toolbar_layout)
        self._apply_toolbar_layout(current)

    def _select_toolbar_layout(self, action):
        key = action.data()
        self._apply_toolbar_layout(key)
        QgsSettings().setValue(LAYOUT_KEY, key)

    def _apply_toolbar_layout(self, key):
        below = key == "below"
        style = "ToolButtonTextUnderIcon" if below else "ToolButtonTextBesideIcon"
        self.button.setToolButtonStyle(enum_value(Qt, "ToolButtonStyle", style))
        # An en space scales with the UI font and preserves Qt's native menu arrow.
        self.button.setText("Basemap" if below else "\u2002Basemap")
        self.button.updateGeometry()

    def unload(self):
        if self.renderer:
            self.renderer.stop()
            self.renderer = None
        if self.lookup:
            self.lookup.cancel()
        if self.guard:
            self.guard.stop()
            self.guard = None
        if self.top_menu is not None:
            self.iface.mainWindow().menuBar().removeAction(self.top_menu.menuAction())
            self.top_menu.deleteLater()
            self.top_menu = None
        if self.toolbar is not None:
            self.toolbar.deleteLater()
            self.toolbar = None
        if self.menu is not None:
            self.menu.deleteLater()
            self.menu = None
        self.basemap_actions = {}
        self.button = None
        self.gallery = None

    # -------------------------------------------------------------- helpers
    def _message(self, text, level="Info", duration=5):
        self.iface.messageBar().pushMessage(TITLE, text, message_level(level), duration)

    def _open_gallery(self):
        # Anchor at the menu bar even when the toolbar is hidden.
        bar = self.iface.mainWindow().menuBar()
        rect = bar.actionGeometry(self.top_menu.menuAction())
        pos = bar.mapToGlobal(rect.bottomLeft()) if rect.isValid() else QCursor.pos()
        self.menu.popup(pos)

    def _parts(self):
        project = QgsProject.instance()
        for layer_id in self._ids:
            layer = project.mapLayer(layer_id)
            if layer and layer.customProperty(PROP_ID) == self._current:
                yield layer

    def _sync_gallery(self):
        self.renderer.start()
        g = self.gallery
        self._current = self.manager.current_id()
        self._ids = self.manager._plugin_layer_ids()
        bm = self.catalog.get(self._current)
        g.set_current(self._current)
        g.active.setText(g.fontMetrics().elidedText(bm.name if bm else "No active basemap",
                         enum_value(Qt, "TextElideMode", "ElideRight"), 210))
        g.info.setEnabled(bool(bm))
        parts = list(self._parts())
        base = next((l for l in parts if l.customProperty(PROP_ROLE) == "base"), None)
        refs = self._references()
        raster = isinstance(base, QgsRasterLayer) and ceiling(base) is not None
        for w in (g.opacity, g.percent, g.labels, g.zoom):
            w.blockSignals(True)
        value = round(base.opacity()*100) if base else 100
        for w in (g.opacity, g.percent):
            w.setEnabled(bool(base))
            w.setValue(value)
        g.labels.setEnabled(bool(refs))
        g.labels.setChecked(any(r.itemVisibilityChecked() for r in refs))
        g.zoom.setEnabled(bool(raster and bm))
        g.zoom.setRange(0, max((l.zmax for l in bm.layers if l.role == "base"), default=0) if bm else 0)
        g.zoom.setValue(int(base.customProperty("basemap/zoomLimit", 0)) if raster else 0)
        for w in (g.opacity, g.percent, g.labels, g.zoom):
            w.blockSignals(False)

    def _references(self):
        root = QgsProject.instance().layerTreeRoot()
        nodes = [root.findLayer(l.id()) for l in self._parts() if l.customProperty(PROP_ROLE) == "reference"]
        return [n for n in nodes if n is not None]

    def _labels(self, visible):
        for node in self._references():
            node.setItemVisibilityChecked(visible)

    def _opacity(self, value):
        for layer in self._parts():
            layer.setOpacity(value / 100.0)
            layer.triggerRepaint()

    def _zoom(self, value):
        for layer in self._parts():
            if isinstance(layer, QgsRasterLayer) and layer.customProperty(PROP_ROLE) == "base":
                layer.setCustomProperty("basemap/zoomLimit", value)
                limit(layer, value or self.gallery.zoom.maximum())
        if self.guard:
            self.guard.schedule()

    def _provider_info(self):
        bm = self.catalog.get(self._current)
        if bm:
            self.menu.hide()
            QMessageBox.information(self.iface.mainWindow(), "Provider information", bm.tooltip())

    def _sync_top_menu(self):
        current = self.manager.current_id() if self.manager else None
        for basemap_id, action in self.basemap_actions.items():
            action.setChecked(basemap_id == current)

    def _on_basemap_clicked(self, basemap_id):
        if self.menu is not None:
            self.menu.hide()
        basemap = self.catalog.get(basemap_id)
        if basemap is None:
            return
        self.lookup.cancel()
        if self.manager.current_id() == basemap_id and not basemap.key:
            project = QgsProject.instance()
            live = [project.mapLayer(i) for i in self.manager._plugin_layer_ids()]
            if len(live) == len(basemap.layers) and all(
                l and l.isValid() and l.customProperty(PROP_ID) == basemap_id
                and not l.customProperty("basemap/style_warning") for l in live
            ):
                for layer in live:
                    node = project.layerTreeRoot().findLayer(layer.id())
                    if node and layer.customProperty(PROP_ROLE) == "base":
                        node.setItemVisibilityCheckedParentRecursive(True)
                return
        self.lookup.prepare(basemap, lambda: self._apply(basemap),
                            lambda msg: self._message(msg, "Warning", 7))

    def _apply(self, basemap, asked_for_key=False):
        QApplication.setOverrideCursor(enum_value(Qt, "CursorShape", "WaitCursor"))
        try:
            try:
                layers = self.manager.apply(basemap)
            finally:
                QApplication.restoreOverrideCursor()
        except MissingKeyError as exc:
            if asked_for_key:
                return
            provider = self.catalog.providers.get(exc.provider_id, {})
            if ask_for_key(exc.provider_id, provider, self.key_store, self.iface.mainWindow()):
                self._apply(basemap, asked_for_key=True)
            return
        except BasemapError as exc:
            self._message("Could not load '{}': {}".format(basemap.name, exc), "Warning", 8)
            return

        warnings = [
            layer.customProperty("basemap/style_warning")
            for layer in layers
            if layer.customProperty("basemap/style_warning")
        ]
        if warnings:
            self._message("Style loaded with warnings: " + warnings[0], "Warning", 6)
        else:
            self._message("{} - {}".format(basemap.name, basemap.attribution), "Info", 4)

    def _on_keys(self):
        if self.menu is not None:
            self.menu.hide()
        providers = self.catalog.key_providers() if self.catalog else []
        if not providers:
            QMessageBox.information(self.iface.mainWindow(), TITLE, "No basemap needs an API key.")
            return
        provider_id = providers[0]
        if len(providers) > 1:
            names = [self.catalog.providers.get(p, {}).get("name", p) for p in providers]
            choice, ok = QInputDialog.getItem(
                self.iface.mainWindow(), TITLE, "Provider:", names, 0, False
            )
            if not ok:
                return
            provider_id = providers[names.index(choice)]
        ask_for_key(provider_id, self.catalog.providers.get(provider_id, {}),
                    self.key_store, self.iface.mainWindow())

"""BASEMAP: a one-click basemap gallery for QGIS (Favorites, Overlays, Live DEM)."""

import os

from qgis.core import QgsApplication, QgsProject, QgsRasterLayer, QgsSettings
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
from .favorites import FavoriteStore
from .gallery_popup import GalleryWidget
from .keys import KeyStore, ask_for_key
from .layer_factory import PROP_ID, PROP_ROLE, BasemapError, MissingKeyError
from .thumbnails import ThumbnailRenderer
from .vector_lookup import Lookup
from .zoom import ZoomGuard, ceiling, limit

TITLE = "BASEMAP"
LAYOUT_KEY = "basemap/toolbarLayout"
LAYOUTS = (("beside", "Wider gap"), ("below", "Label below"))


def menu_icon(name):
    path = os.path.join(PLUGIN_DIR, "icons", "menu", name + ".svg")
    if not os.path.exists(path):
        path = os.path.join(PLUGIN_DIR, "icons", "menu", "layers.svg")
    return QIcon(path)


def user_catalog_path():
    return os.path.join(QgsApplication.qgisSettingsDirPath(), "basemap", "user_basemaps.json")


class BasemapPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.toolbar = None
        self.button = None
        self.menu = None  # popup behind the toolbar button
        self.top_menu = None  # "BASEMAP" in the main menu bar
        self.fav_menu = None
        self.gallery = None
        self.catalog = None
        self.manager = None
        self.renderer = self.guard = self.lookup = None
        self._current, self._ids = None, []
        self.basemap_actions = {}
        self.key_store = KeyStore()
        self.favorites = FavoriteStore()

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
        self.gallery = GalleryWidget(self.catalog, favorite_store=self.favorites)
        self.renderer = ThumbnailRenderer(self.catalog, self.key_store, self.manager._vector_cache)
        self.renderer.thumbnailReady.connect(self.gallery.update_thumbnail)
        self.gallery.basemapClicked.connect(self._on_basemap_clicked)
        self.gallery.favoriteToggled.connect(self._on_favorite_toggled)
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
        self.menu.aboutToHide.connect(self._pause_thumbnails)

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
        self.fav_menu = self.top_menu.addMenu(menu_icon("layers"), "Favorites")
        self.top_menu.addSeparator()
        for cat_id, cat_name in self.catalog.categories:
            items = self.catalog.in_category(cat_id)
            if not items:
                continue
            icon_name = (
                cat_id if cat_id in ("imagery", "streets", "topographic", "canvas") else "layers"
            )
            submenu = self.top_menu.addMenu(menu_icon(icon_name), cat_name.replace("&", "&&"))
            submenu.setToolTipsVisible(True)
            for basemap in items:
                action = QAction(basemap.name.replace("&", "&&"), submenu)
                action.setCheckable(True)
                action.setToolTip(basemap.tooltip())
                action.triggered.connect(
                    lambda _checked=False, b=basemap.id: self._on_basemap_clicked(b)
                )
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
        active_overlays = self.manager.active_overlay_ids()
        bm = self.catalog.get(self._current)
        g.set_state(self._current, active_overlays)
        g.active.setText(
            g.fontMetrics().elidedText(
                bm.name if bm else "No active basemap",
                enum_value(Qt, "TextElideMode", "ElideRight"),
                210,
            )
        )
        g.info.setEnabled(bool(bm))
        parts = list(self._parts())
        base = next((lyr for lyr in parts if lyr.customProperty(PROP_ROLE) == "base"), None)
        refs = self._references()
        raster = isinstance(base, QgsRasterLayer) and ceiling(base) is not None
        for w in (g.opacity, g.percent, g.labels, g.zoom):
            w.blockSignals(True)
        value = round(base.opacity() * 100) if base else 100
        for w in (g.opacity, g.percent):
            w.setEnabled(bool(base))
            w.setValue(value)
        g.labels.setEnabled(bool(refs))
        g.labels.setChecked(any(r.itemVisibilityChecked() for r in refs))
        g.zoom.setEnabled(bool(raster and bm))
        max_z = max((lyr.zmax for lyr in bm.layers if lyr.role == "base"), default=0) if bm else 0
        g.zoom.setRange(0, max_z)
        g.zoom.setValue(int(base.customProperty("basemap/zoomLimit", 0)) if raster else 0)
        for w in (g.opacity, g.percent, g.labels, g.zoom):
            w.blockSignals(False)

    def _references(self):
        root = QgsProject.instance().layerTreeRoot()
        nodes = [
            root.findLayer(lyr.id())
            for lyr in self._parts()
            if lyr.customProperty(PROP_ROLE) == "reference"
        ]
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
            body = (
                bm.tooltip()
                + "<br><br><small>BASEMAP does not host tiles or grant data rights. "
                "You are solely responsible for complying with the provider's terms, "
                "attribution, and any export, caching, or commercial-use restrictions.</small>"
            )
            QMessageBox.information(self.iface.mainWindow(), "Provider information", body)

    def _sync_top_menu(self):
        current = self.manager.current_id() if self.manager else None
        overlays = self.manager.active_overlay_ids() if self.manager else set()
        for basemap_id, action in self.basemap_actions.items():
            action.setChecked(basemap_id == current or basemap_id in overlays)
        if self.fav_menu is not None:
            self.fav_menu.clear()
            fav_ids = self.favorites.all()
            added = 0
            for fid in fav_ids:
                bm = self.catalog.get(fid)
                if bm is None:
                    continue
                act = QAction(bm.name.replace("&", "&&"), self.fav_menu)
                act.setCheckable(True)
                act.setChecked(fid == current or fid in overlays)
                act.triggered.connect(lambda _c=False, b=fid: self._on_basemap_clicked(b))
                self.fav_menu.addAction(act)
                added += 1
            if added == 0:
                empty = self.fav_menu.addAction("No favorites yet (click ★ in gallery)")
                empty.setEnabled(False)

    def _on_favorite_toggled(self, basemap_id):
        self.favorites.toggle(basemap_id)
        if self.gallery is not None:
            self.gallery.refresh_favorites()

    def _pause_thumbnails(self):
        if self.renderer is not None:
            self.renderer.stop()

    def _on_basemap_clicked(self, basemap_id):
        if self.menu is not None:
            self.menu.hide()
        self._pause_thumbnails()
        basemap = self.catalog.get(basemap_id)
        if basemap is None:
            return
        self.lookup.cancel()

        if basemap.is_overlay:
            self.lookup.prepare(
                basemap,
                lambda: self._toggle_overlay(basemap),
                lambda msg: self._message(msg, "Warning", 7),
            )
            return

        if self.manager.current_id() == basemap_id and not basemap.key:
            project = QgsProject.instance()
            live = [project.mapLayer(i) for i in self.manager._plugin_layer_ids()]
            if len(live) == len(basemap.layers) and all(
                lyr
                and lyr.isValid()
                and lyr.customProperty(PROP_ID) == basemap_id
                and not lyr.customProperty("basemap/style_warning")
                for lyr in live
            ):
                for layer in live:
                    node = project.layerTreeRoot().findLayer(layer.id())
                    if node and layer.customProperty(PROP_ROLE) == "base":
                        node.setItemVisibilityCheckedParentRecursive(True)
                return

        self.lookup.prepare(
            basemap,
            lambda: self._apply(basemap),
            lambda msg: self._message(msg, "Warning", 7),
        )

    def _toggle_overlay(self, overlay, asked_for_key=False):
        QApplication.setOverrideCursor(enum_value(Qt, "CursorShape", "WaitCursor"))
        try:
            try:
                added, _layers = self.manager.toggle_overlay(overlay)
            finally:
                QApplication.restoreOverrideCursor()
        except MissingKeyError as exc:
            if asked_for_key:
                return
            provider = self.catalog.providers.get(exc.provider_id, {})
            if ask_for_key(exc.provider_id, provider, self.key_store, self.iface.mainWindow()):
                self._toggle_overlay(overlay, asked_for_key=True)
            return
        except BasemapError as exc:
            self._message("Could not load overlay '{}': {}".format(overlay.name, exc), "Warning", 8)
            return

        if added:
            msg = "Overlay added: {} - {}".format(overlay.name, overlay.attribution)
            self._message(msg, "Info", 4)
        else:
            self._message("Overlay removed: {}".format(overlay.name), "Info", 3)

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
        notices = [
            layer.customProperty("basemap/notice")
            for layer in layers
            if layer.customProperty("basemap/notice")
        ]
        if warnings:
            self._message("Style loaded with warnings: " + warnings[0], "Warning", 6)
        elif notices:
            self._message("{} - {}".format(basemap.name, notices[0]), "Info", 6)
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
        ask_for_key(
            provider_id,
            self.catalog.providers.get(provider_id, {}),
            self.key_store,
            self.iface.mainWindow(),
        )

"""The gallery: a visual grid of basemaps, favorites, and overlays."""

import math
import os

from qgis.PyQt.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import (
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .catalog import PLUGIN_DIR
from .compat import enum_value
from .thumbnails import thumbnail_path

THUMB_W, THUMB_H = 118, 74
THUMB_SCALE = 3  # 3x physical pixmap (354x222) with devicePixelRatio=3 for crisp HiDPI rendering
COLUMNS = 5
TILE_W, TILE_H = 132, 129
RADIUS = 6

_E = enum_value  # short alias

BADGE_STYLES = {
    "nc": ("NC", QColor(196, 90, 0, 225)),
    "dem": ("DEM", QColor(15, 118, 110, 225)),
    "overlay": ("OVL", QColor(126, 34, 206, 225)),
}


_FALLBACK_CACHE = {}
_THUMB_CACHE = {}


# ---------------------------------------------------------------- thumbnails
def _fallback(basemap):
    specific = {"carto_voyager", "carto_positron", "carto_dark_matter", "maptiler_outdoor"}
    if basemap.id in specific:
        name = basemap.id
    elif basemap.id == "protomaps_light":
        name = "carto_voyager"
    elif any(k in basemap.id for k in ("dark", "black", "eclipse", "shadow", "fiord")):
        name = "carto_dark_matter"
    elif any(k in basemap.id for k in ("positron", "light", "white", "muted", "toner", "gray")):
        name = "carto_positron"
    elif basemap.category == "topographic" or any(
        k in basemap.id for k in ("outdoor", "topo", "terrain", "hillshade", "mapterhorn")
    ):
        name = "maptiler_outdoor"
    else:
        name = "world"
    if name not in _FALLBACK_CACHE:
        _FALLBACK_CACHE[name] = QPixmap(os.path.join(PLUGIN_DIR, "data", "world", name + ".png"))
    return _FALLBACK_CACHE[name]


def _draw_lock(painter, x, y):
    ring = QPen(QColor(255, 255, 255, 230))
    ring.setWidthF(1.2)
    painter.setPen(ring)
    painter.setBrush(QColor(0, 0, 0, 160))
    painter.drawEllipse(QRectF(x, y, 20, 20))
    pen = QPen(QColor("white"))
    pen.setWidthF(1.6)
    painter.setPen(pen)
    painter.setBrush(_E(Qt, "BrushStyle", "NoBrush"))
    painter.drawArc(QRectF(x + 6.5, y + 4, 7, 8), 0, 180 * 16)
    painter.setPen(_E(Qt, "PenStyle", "NoPen"))
    painter.setBrush(QColor("white"))
    painter.drawRoundedRect(QRectF(x + 5, y + 8.5, 10, 7.5), 1.5, 1.5)


def _draw_pill(painter, x, y, text, color):
    font = QFont()
    font.setPointSizeF(6.5)
    font.setBold(True)
    painter.setFont(font)
    w = max(24, len(text) * 6 + 10)
    painter.setPen(_E(Qt, "PenStyle", "NoPen"))
    painter.setBrush(color)
    painter.drawRoundedRect(QRectF(x, y, w, 14), 7, 7)
    painter.setPen(QColor("white"))
    painter.drawText(QRectF(x, y, w, 14), _E(Qt, "AlignmentFlag", "AlignCenter"), text)


def _star_polygon(cx, cy, outer_r, inner_r):
    pts = []
    for i in range(10):
        ang = math.radians(-90 + i * 36)
        r = outer_r if i % 2 == 0 else inner_r
        pts.append(QPointF(cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return QPolygonF(pts)


def _rounded(pixmap):
    dpr = pixmap.devicePixelRatio() or 1.0
    lw = pixmap.width() / dpr
    lh = pixmap.height() / dpr
    result = QPixmap(pixmap.size())
    result.setDevicePixelRatio(dpr)
    result.fill(QColor(0, 0, 0, 0))
    painter = QPainter(result)
    painter.setRenderHint(_E(QPainter, "RenderHint", "Antialiasing"))
    painter.setRenderHint(_E(QPainter, "RenderHint", "SmoothPixmapTransform"))
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, lw, lh), RADIUS, RADIUS)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, pixmap)
    painter.setClipping(False)
    pen = QPen(QColor(0, 0, 0, 40))
    pen.setWidthF(1.0)
    painter.setPen(pen)
    painter.drawRoundedRect(QRectF(0.5, 0.5, lw - 1, lh - 1), RADIUS, RADIUS)
    painter.end()
    return result


def thumbnail(basemap):
    path = thumbnail_path(basemap.id)
    cache_key = (basemap.id, path)
    if cache_key in _THUMB_CACHE:
        return _THUMB_CACHE[cache_key]
    pixmap = QPixmap(path) if path else QPixmap()
    if pixmap.isNull():
        pixmap = _fallback(basemap)
    phys_w, phys_h = THUMB_W * THUMB_SCALE, THUMB_H * THUMB_SCALE
    if not pixmap.isNull():
        pixmap.setDevicePixelRatio(1.0)
        pixmap = pixmap.scaled(
            phys_w,
            phys_h,
            _E(Qt, "AspectRatioMode", "KeepAspectRatioByExpanding"),
            _E(Qt, "TransformationMode", "SmoothTransformation"),
        ).copy(0, 0, phys_w, phys_h)
        pixmap.setDevicePixelRatio(THUMB_SCALE)
    else:
        pixmap = QPixmap(phys_w, phys_h)
        pixmap.fill(QColor(225, 228, 232))
        pixmap.setDevicePixelRatio(THUMB_SCALE)

    badge_key = basemap.badge or ("overlay" if basemap.is_overlay else None)
    if basemap.key or badge_key:
        painter = QPainter(pixmap)
        painter.setRenderHint(_E(QPainter, "RenderHint", "Antialiasing"))
        painter.setRenderHint(_E(QPainter, "RenderHint", "TextAntialiasing"))
        if basemap.key:
            _draw_lock(painter, THUMB_W - 23, 3)
        if badge_key and badge_key in BADGE_STYLES:
            label, color = BADGE_STYLES[badge_key]
            _draw_pill(painter, 4, 4, label, color)
        painter.end()
    result = _rounded(pixmap)
    _THUMB_CACHE[cache_key] = result
    return result


# -------------------------------------------------------------------- widgets
class TileButton(QToolButton):
    favoriteToggled = pyqtSignal(str)

    # Clickable star hit rectangle (bottom-right corner of the thumbnail)
    STAR_RECT = QRectF(7 + THUMB_W - 22, 6 + THUMB_H - 22, 20, 20)

    def __init__(self, basemap, is_favorite=False, parent=None):
        super().__init__(parent)
        self.basemap_id = basemap.id
        self.basemap = basemap
        self._favorite = is_favorite
        self._hovered = False
        font = self.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        self.setFont(font)
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.setMouseTracking(True)
        self.setToolButtonStyle(_E(Qt, "ToolButtonStyle", "ToolButtonTextUnderIcon"))
        self.refresh_icon()
        self.setIconSize(QSize(THUMB_W, THUMB_H))
        self.setAccessibleName(basemap.name)
        self.setFixedSize(TILE_W, TILE_H)
        self.setStyleSheet(
            "QToolButton { border: 2px solid transparent; border-radius: 8px; padding: 2px; }"
            "QToolButton:hover { border-color: palette(mid); }"
            "QToolButton:checked { border-color: transparent;"
            " background: rgba(91,133,138,26); }"
        )

    def set_favorite(self, fav):
        if self._favorite != fav:
            self._favorite = fav
            self.update()

    def refresh_icon(self):
        self.preview = thumbnail(self.basemap)
        tip = self.basemap.tooltip()
        if not thumbnail_path(self.basemap.id):
            tip += "<br><small>Click ★ on tile to favorite.</small>"
        self.setToolTip(tip)
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        pos = event.position() if hasattr(event, "position") else QPointF(event.pos())
        if self.STAR_RECT.contains(pos):
            self.favoriteToggled.emit(self.basemap_id)
            event.accept()
            return
        super().mousePressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(_E(QPainter, "RenderHint", "SmoothPixmapTransform"))
        p.drawPixmap(7, 6, self.preview)

        # Favorite star on thumbnail bottom-right (always visible if favorited, else on hover)
        if self._favorite or self._hovered:
            p.setRenderHint(_E(QPainter, "RenderHint", "Antialiasing"))
            p.setPen(_E(Qt, "PenStyle", "NoPen"))
            p.setBrush(QColor(0, 0, 0, 145))
            p.drawEllipse(self.STAR_RECT)
            star = _star_polygon(
                self.STAR_RECT.center().x(),
                self.STAR_RECT.center().y(),
                6.5,
                2.8,
            )
            if self._favorite:
                p.setBrush(QColor("#f5b700"))
                p.setPen(QPen(QColor("#ffffff"), 0.7))
            else:
                p.setBrush(_E(Qt, "BrushStyle", "NoBrush"))
                p.setPen(QPen(QColor(255, 255, 255, 220), 1.2))
            p.drawPolygon(star)

        p.setPen(self.palette().buttonText().color())
        f = self.font()
        f.setBold(True)
        p.setFont(f)
        elide = _E(Qt, "TextElideMode", "ElideRight")
        title_y = THUMB_H + 25
        sub_y = THUMB_H + 44
        p.drawText(7, title_y, p.fontMetrics().elidedText(self.basemap.name, elide, TILE_W - 14))
        p.setFont(self.font())
        color = self.palette().buttonText().color()
        color.setAlpha(185)
        p.setPen(color)
        sub = self.basemap.provider_name
        p.drawText(7, sub_y, p.fontMetrics().elidedText(sub, elide, TILE_W - 32))
        if self.isChecked():
            p.setRenderHint(_E(QPainter, "RenderHint", "Antialiasing"))
            check_color = QColor("#7e22ce") if self.basemap.is_overlay else color
            p.setPen(QPen(check_color, 2))
            cx = TILE_W - 18
            cy = sub_y - 5
            p.drawLine(cx, cy, cx + 3, cy + 3)
            p.drawLine(cx + 3, cy + 3, cx + 10, cy - 4)
        p.end()


class GalleryWidget(QWidget):
    basemapClicked = pyqtSignal(str)
    favoriteToggled = pyqtSignal(str)
    keysClicked = pyqtSignal()

    def __init__(self, catalog, favorite_store=None, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.favorite_store = favorite_store
        self.tiles = {}  # basemap_id -> list[TileButton] (may also appear in Favorites section)
        self._current_id = None
        self._active_overlays = set()

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 6)
        outer.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("Basemap")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        header.addWidget(title)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter maps…")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(220)
        self.search.textChanged.connect(self._apply_filter)
        header.addWidget(self.search)

        header.addStretch(1)
        self.filter = QComboBox()
        self.filter.addItem("All", "__all__")
        self.filter.addItem("★ Favorites", "__favorites__")
        for cat_id, cat_name in catalog.categories:
            if catalog.in_category(cat_id):
                self.filter.addItem(cat_name, cat_id)
        self.filter.currentIndexChanged.connect(self._apply_filter)
        header.addWidget(self.filter)
        outer.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(_E(QFrame, "Shape", "NoFrame"))
        self.scroll.setHorizontalScrollBarPolicy(_E(Qt, "ScrollBarPolicy", "ScrollBarAlwaysOff"))

        self._content = QWidget()
        self.sections_layout = QVBoxLayout(self._content)
        self.sections_layout.setContentsMargins(0, 0, 0, 0)
        self.sections_layout.setSpacing(4)
        self.scroll.setWidget(self._content)
        outer.addWidget(self.scroll, 1)

        self.sections = {}
        self.fav_section = None
        self._rebuild_sections()

        footer = QHBoxLayout()
        self.active = QLabel("No active basemap")
        self.active.setTextFormat(_E(Qt, "TextFormat", "PlainText"))
        footer.addWidget(self.active)
        self.info = QPushButton("Provider info")
        self.info.setFlat(True)
        footer.addWidget(self.info)
        footer.addStretch(1)
        if catalog.key_providers():
            keys = QPushButton("API keys...")
            keys.setFlat(True)
            keys.clicked.connect(self.keysClicked.emit)
            footer.addWidget(keys)
        outer.addLayout(footer)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Opacity"))
        self.opacity = QSlider(_E(Qt, "Orientation", "Horizontal"))
        self.percent = QSpinBox()
        self.percent.setSuffix("%")
        for widget in (self.opacity, self.percent):
            widget.setRange(0, 100)
            widget.setAccessibleName("Basemap opacity")
            controls.addWidget(widget)
        self.opacity.valueChanged.connect(self.percent.setValue)
        self.percent.valueChanged.connect(self.opacity.setValue)
        self.labels = QCheckBox("Labels")
        self.labels.setToolTip("Toggle separate reference layers when available.")
        controls.addWidget(self.labels)
        self.zoom = QSpinBox()
        self.zoom.setSpecialValueText("Auto")
        self.zoom.setToolTip("Maximum XYZ zoom. Auto uses source limits and missing-tile fallback.")
        self.zoom.setAccessibleName("Maximum raster zoom")
        controls.addWidget(QLabel("Max zoom"))
        controls.addWidget(self.zoom)
        outer.addLayout(controls)

        width = COLUMNS * TILE_W + (COLUMNS - 1) * 4 + 16 + 18
        self.setFixedWidth(width)
        self.setMinimumHeight(320)
        self.setMaximumHeight(590)
        self.setSizePolicy(
            _E(QSizePolicy, "Policy", "Fixed"), _E(QSizePolicy, "Policy", "Preferred")
        )

    def sizeHint(self):
        return QSize(self.width(), 570)

    def _is_fav(self, basemap_id):
        return self.favorite_store.is_favorite(basemap_id) if self.favorite_store else False

    def _clear_layout(self, layout):
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _make_section(self, title_text, items):
        section = QWidget()
        section_layout = QVBoxLayout(section)
        section_layout.setContentsMargins(0, 4, 0, 4)
        label = QLabel(title_text)
        label_font = label.font()
        label_font.setBold(True)
        label.setFont(label_font)
        section_layout.addWidget(label)
        grid = QGridLayout()
        grid.setHorizontalSpacing(4)
        grid.setVerticalSpacing(4)
        tile_list = []
        for index, basemap in enumerate(items):
            tile = TileButton(basemap, is_favorite=self._is_fav(basemap.id))
            tile.clicked.connect(lambda _checked=False, b=basemap.id: self.basemapClicked.emit(b))
            tile.favoriteToggled.connect(self._on_star_clicked)
            self.tiles.setdefault(basemap.id, []).append(tile)
            tile_list.append(tile)
            grid.addWidget(tile, index // COLUMNS, index % COLUMNS)
        grid.setColumnStretch(COLUMNS, 1)
        section_layout.addLayout(grid)
        return section, grid, tile_list

    def _rebuild_sections(self):
        self._clear_layout(self.sections_layout)
        self.tiles = {}
        self.sections = {}

        # Favorites pinned section (shown at top when favorites exist)
        fav_ids = self.favorite_store.all() if self.favorite_store else []
        fav_items = [self.catalog.get(bid) for bid in fav_ids]
        fav_items = [b for b in fav_items if b is not None]
        self.fav_section, self.fav_grid, self.fav_tiles = self._make_section(
            "★ Favorites", fav_items
        )
        self.sections_layout.addWidget(self.fav_section)

        for cat_id, cat_name in self.catalog.categories:
            items = self.catalog.in_category(cat_id)
            if not items:
                continue
            sec, grid, tlist = self._make_section(cat_name, items)
            self.sections_layout.addWidget(sec)
            self.sections[cat_id] = (sec, grid, tlist)

        self.sections_layout.addStretch(1)
        self.set_state(self._current_id, self._active_overlays)
        self._apply_filter()

    def _on_star_clicked(self, basemap_id):
        self.favoriteToggled.emit(basemap_id)

    def refresh_favorites(self):
        """Incrementally update only the Favorites section & star states (no full rebuild)."""
        # Detach old favorite tiles from self.tiles index
        for old_tile in self.fav_tiles:
            tlist = self.tiles.get(old_tile.basemap_id)
            if tlist and old_tile in tlist:
                tlist.remove(old_tile)
            self.fav_grid.removeWidget(old_tile)
            old_tile.deleteLater()
        self.fav_tiles = []

        # Flip star icons in place on existing category tiles
        for bid, tlist in self.tiles.items():
            fav = self._is_fav(bid)
            for t in tlist:
                t.set_favorite(fav)

        # Populate only the small Favorites grid
        fav_ids = self.favorite_store.all() if self.favorite_store else []
        for idx, bid in enumerate(fav_ids):
            bm = self.catalog.get(bid)
            if bm is None:
                continue
            tile = TileButton(bm, is_favorite=True)
            tile.clicked.connect(lambda _checked=False, b=bm.id: self.basemapClicked.emit(b))
            tile.favoriteToggled.connect(self._on_star_clicked)
            self.tiles.setdefault(bm.id, []).append(tile)
            self.fav_tiles.append(tile)
            self.fav_grid.addWidget(tile, idx // COLUMNS, idx % COLUMNS)

        self.set_state(self._current_id, self._active_overlays)
        self._apply_filter()

    def _matches_query(self, basemap, query):
        if not query:
            return True
        hay = " ".join([
            basemap.name,
            basemap.provider_name,
            basemap.category,
            basemap.id,
        ]).lower()
        return all(tok in hay for tok in query.split())

    def _relayout_grid(self, grid, tile_list, query):
        visible = 0
        for tile in tile_list:
            grid.removeWidget(tile)
        for tile in tile_list:
            show = self._matches_query(tile.basemap, query)
            tile.setVisible(show)
            if show:
                grid.addWidget(tile, visible // COLUMNS, visible % COLUMNS)
                visible += 1
        return visible

    def _apply_filter(self):
        wanted = self.filter.currentData()
        query = self.search.text().strip().lower()

        fav_visible = self._relayout_grid(self.fav_grid, self.fav_tiles, query)
        if wanted == "__favorites__":
            self.fav_section.setVisible(True)
            for cat_id, (sec, _, _) in self.sections.items():
                sec.setVisible(False)
            return

        # Show Favorites at top in "All" mode when at least 1 favorite matches
        self.fav_section.setVisible(wanted == "__all__" and fav_visible > 0 and not query)

        for cat_id, (sec, grid, tlist) in self.sections.items():
            if wanted != "__all__" and cat_id != wanted:
                sec.setVisible(False)
                continue
            count = self._relayout_grid(grid, tlist, query)
            sec.setVisible(count > 0)

    def update_thumbnail(self, basemap_id):
        for k in [k for k in _THUMB_CACHE if k[0] == basemap_id]:
            _THUMB_CACHE.pop(k, None)
        for tile in self.tiles.get(basemap_id, []):
            tile.refresh_icon()

    def set_current(self, basemap_id):
        self.set_state(basemap_id, self._active_overlays)

    def set_state(self, current_id, active_overlays=None):
        self._current_id = current_id
        self._active_overlays = set(active_overlays or ())
        for tile_id, tlist in self.tiles.items():
            checked = (tile_id == current_id) or (tile_id in self._active_overlays)
            for tile in tlist:
                tile.setChecked(checked)

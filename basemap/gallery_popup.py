"""The gallery: a grid of basemap thumbnails shown from the toolbar button."""

from qgis.PyQt.QtCore import QRectF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .compat import enum_value
from .thumbnails import thumbnail_path

THUMB_W, THUMB_H = 92, 60
COLUMNS = 4
TILE_W, TILE_H = 108, 110
RADIUS = 6

_E = enum_value  # short alias


# ---------------------------------------------------------------- thumbnails
_PLACEHOLDER_COLORS = {
    "imagery": ("#4f5d3a", "#9b8a5f", "#c9b88f"),
    "streets": ("#f3efe7", "#f2efe9", "#f5b94f"),
    "topographic": ("#dfe8cf", "#cfdcb6", "#9fb57a"),
    "canvas": ("#ececec", "#dedede", "#bdbdbd"),
    "dark": ("#2a2c30", "#1f2124", "#5c6066"),
}


def _placeholder(basemap):
    """Simple drawn preview used until a real thumbnail PNG exists."""
    key = "dark" if "dark" in basemap.id else basemap.category
    top, bottom, accent = _PLACEHOLDER_COLORS.get(key, _PLACEHOLDER_COLORS["canvas"])
    pixmap = QPixmap(THUMB_W, THUMB_H)
    painter = QPainter(pixmap)
    painter.setRenderHint(_E(QPainter, "RenderHint", "Antialiasing"))
    gradient = QLinearGradient(0, 0, 0, THUMB_H)
    gradient.setColorAt(0, QColor(top))
    gradient.setColorAt(1, QColor(bottom))
    painter.fillRect(0, 0, THUMB_W, THUMB_H, QBrush(gradient))

    pen = QPen(QColor(accent))
    pen.setWidthF(2.0)
    painter.setPen(pen)
    for i, (y0, y1) in enumerate(((20, 60), (50, 30), (70, 75))):
        path = QPainterPath()
        path.moveTo(-5, y0)
        path.cubicTo(40, y0 - 18 + i * 9, 80, y1 + 20, THUMB_W + 5, y1)
        painter.drawPath(path)

    painter.setPen(QColor(255, 255, 255, 200) if key in ("imagery", "dark") else QColor(0, 0, 0, 140))
    font = QFont()
    font.setPointSizeF(6.5)
    painter.setFont(font)
    painter.drawText(6, THUMB_H - 6, basemap.provider_name)
    painter.end()
    return pixmap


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


def _draw_pill(painter, x, y, text):
    font = QFont()
    font.setPointSizeF(6.5)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(_E(Qt, "PenStyle", "NoPen"))
    painter.setBrush(QColor(196, 90, 0, 220))
    painter.drawRoundedRect(QRectF(x, y, 24, 14), 7, 7)
    painter.setPen(QColor("white"))
    painter.drawText(QRectF(x, y, 24, 14), _E(Qt, "AlignmentFlag", "AlignCenter"), text)


def _rounded(pixmap):
    result = QPixmap(pixmap.size())
    result.fill(QColor(0, 0, 0, 0))
    painter = QPainter(result)
    painter.setRenderHint(_E(QPainter, "RenderHint", "Antialiasing"))
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, pixmap.width(), pixmap.height()), RADIUS, RADIUS)
    painter.setClipPath(path)
    painter.drawPixmap(0, 0, pixmap)
    painter.setClipping(False)
    pen = QPen(QColor(0, 0, 0, 40))
    pen.setWidthF(1.0)
    painter.setPen(pen)
    painter.drawRoundedRect(QRectF(0.5, 0.5, pixmap.width() - 1, pixmap.height() - 1), RADIUS, RADIUS)
    painter.end()
    return result


def thumbnail(basemap):
    path = thumbnail_path(basemap.id)
    pixmap = QPixmap(path) if path else QPixmap()
    if pixmap.isNull():
        pixmap = _placeholder(basemap)
    else:
        pixmap = pixmap.scaled(
            THUMB_W,
            THUMB_H,
            _E(Qt, "AspectRatioMode", "KeepAspectRatioByExpanding"),
            _E(Qt, "TransformationMode", "SmoothTransformation"),
        ).copy(0, 0, THUMB_W, THUMB_H)

    if basemap.key or basemap.badge:
        painter = QPainter(pixmap)
        painter.setRenderHint(_E(QPainter, "RenderHint", "Antialiasing"))
        if basemap.key:
            _draw_lock(painter, THUMB_W - 23, 3)
        if basemap.badge == "nc":
            _draw_pill(painter, 4, 4, "NC")
        painter.end()
    return _rounded(pixmap)


# -------------------------------------------------------------------- widgets
class TileButton(QToolButton):
    def __init__(self, basemap, parent=None):
        super().__init__(parent)
        self.basemap_id = basemap.id
        self.basemap = basemap
        font = self.font()
        font.setPointSizeF(max(7.0, font.pointSizeF() - 1.5))
        self.setFont(font)
        self.setCheckable(True)
        self.setAutoRaise(True)
        self.setToolButtonStyle(_E(Qt, "ToolButtonStyle", "ToolButtonTextUnderIcon"))
        self.refresh_icon()
        self.setIconSize(QSize(THUMB_W, THUMB_H))
        self.setText(self._wrap(basemap.name))
        self.setToolTip(basemap.tooltip())
        self.setFixedSize(TILE_W, TILE_H)
        self.setStyleSheet(
            "QToolButton { border: 2px solid transparent; border-radius: 8px; padding: 2px; }"
            "QToolButton:hover { border-color: palette(mid); }"
            "QToolButton:checked { border-color: palette(highlight);"
            " background: palette(alternate-base); }"
        )


    def refresh_icon(self):
        self.setIcon(QIcon(thumbnail(self.basemap)))

    def _wrap(self, text):
        """Break long names over two lines (QToolButton does not word-wrap)."""
        metrics = self.fontMetrics()
        if metrics.boundingRect(text).width() <= TILE_W - 12 or " " not in text:
            return text
        words = text.split(" ")
        best = min(
            range(1, len(words)),
            key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))),
        )
        return " ".join(words[:best]) + "\n" + " ".join(words[best:])


class GalleryWidget(QWidget):
    basemapClicked = pyqtSignal(str)
    keysClicked = pyqtSignal()

    def __init__(self, catalog, parent=None):
        super().__init__(parent)
        self.catalog = catalog
        self.tiles = {}

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 6)
        outer.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("Basemap")
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        header.addWidget(title)
        header.addStretch(1)
        self.filter = QComboBox()
        self.filter.addItem("All", "")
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
        content = QWidget()
        self.sections_layout = QVBoxLayout(content)
        self.sections_layout.setContentsMargins(0, 0, 0, 0)
        self.sections_layout.setSpacing(4)
        self.sections = {}
        for cat_id, cat_name in catalog.categories:
            items = catalog.in_category(cat_id)
            if not items:
                continue
            section = QWidget()
            section_layout = QVBoxLayout(section)
            section_layout.setContentsMargins(0, 4, 0, 4)
            label = QLabel(cat_name)
            label_font = label.font()
            label_font.setBold(True)
            label.setFont(label_font)
            section_layout.addWidget(label)
            grid = QGridLayout()
            grid.setHorizontalSpacing(4)
            grid.setVerticalSpacing(4)
            for index, basemap in enumerate(items):
                tile = TileButton(basemap)
                tile.clicked.connect(lambda _checked=False, b=basemap.id: self.basemapClicked.emit(b))
                self.tiles[basemap.id] = tile
                grid.addWidget(tile, index // COLUMNS, index % COLUMNS)
            grid.setColumnStretch(COLUMNS, 1)
            section_layout.addLayout(grid)
            self.sections_layout.addWidget(section)
            self.sections[cat_id] = section
        self.sections_layout.addStretch(1)
        self.scroll.setWidget(content)
        outer.addWidget(self.scroll, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        if catalog.key_providers():
            keys = QPushButton("API keys...")
            keys.setFlat(True)
            keys.clicked.connect(self.keysClicked.emit)
            footer.addWidget(keys)
        outer.addLayout(footer)

        width = COLUMNS * TILE_W + (COLUMNS - 1) * 4 + 16 + 18  # margins + scrollbar
        self.setFixedWidth(width)
        self.setMinimumHeight(300)
        self.setMaximumHeight(440)
        self.setSizePolicy(_E(QSizePolicy, "Policy", "Fixed"), _E(QSizePolicy, "Policy", "Preferred"))

    def sizeHint(self):
        return QSize(self.width(), 430)

    def _apply_filter(self):
        wanted = self.filter.currentData()
        for cat_id, section in self.sections.items():
            section.setVisible(not wanted or cat_id == wanted)

    def update_thumbnail(self, basemap_id):
        tile = self.tiles.get(basemap_id)
        if tile is not None:
            tile.refresh_icon()

    def set_current(self, basemap_id):
        for tile_id, tile in self.tiles.items():
            tile.setChecked(tile_id == basemap_id)

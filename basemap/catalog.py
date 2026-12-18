"""Basemap catalog: loads the bundled list and merges an optional user file.

The bundled catalog lives in ``data/basemaps.json``. Power users can add or
override entries in ``<QGIS profile>/basemap/user_basemaps.json`` using the
same structure; an entry with the same ``id`` replaces the bundled one, and
``"hidden": true`` removes it from the gallery.
"""

import json
import os

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLED_CATALOG = os.path.join(PLUGIN_DIR, "data", "basemaps.json")

LAYER_TYPES = ("xyz", "vectortile", "wms", "wmts", "arcgis_image")


class CatalogError(Exception):
    """Raised when a catalog file cannot be read at all."""


class BasemapLayerDef:
    """One map layer inside a basemap (a hybrid basemap has several)."""

    def __init__(self, data):
        self.type = data["type"]
        self.title = data.get("title", "")
        self.role = data.get("role", "base")
        self.url = data.get("url", "")
        self.style_url = data.get("style_url", "")
        self.zmin = int(data.get("zmin", 0))
        self.zmax = int(data.get("zmax", 19))
        self.attribution = data.get("attribution", "")
        # Elevation / Terrarium XYZ options
        self.interpretation = data.get("interpretation", "")
        self.renderer = data.get("renderer", "")
        self.tile_pixel_ratio = int(data.get("tile_pixel_ratio", 0))
        self.z_factor = float(data.get("z_factor", 1.5))
        # WMS / WMTS options
        self.layers = data.get("layers", "")
        self.styles = data.get("styles", "")
        self.format = data.get("format", "image/png")
        self.crs = data.get("crs", "EPSG:3857")
        self.tile_matrix_set = data.get("tile_matrix_set", "")

    def needs_key(self):
        return "{apikey}" in self.url or "{apikey}" in self.style_url


class Basemap:
    """A gallery entry: either a replaceable basemap or a toggleable overlay."""

    def __init__(self, data, provider):
        self.id = data["id"]
        self.name = data["name"]
        self.category = data["category"]
        self.provider_id = data["provider"]
        self.provider = provider or {}
        self.key = data.get("key")
        self.license = data.get("license", "")
        self.badge = data.get("badge")  # e.g. "nc", "dem", "overlay"
        self.kind = data.get("kind", "basemap")  # "basemap" or "overlay"
        self.layers = [BasemapLayerDef(layer) for layer in data["layers"]]

    @property
    def is_overlay(self):
        return self.kind == "overlay"

    @property
    def provider_name(self):
        return self.provider.get("name", self.provider_id)

    @property
    def terms_url(self):
        return self.provider.get("terms_url", "")

    @property
    def attribution(self):
        seen = []
        for layer in self.layers:
            if layer.attribution and layer.attribution not in seen:
                seen.append(layer.attribution)
        return " | ".join(seen)

    def tooltip(self):
        lines = [
            "<b>{}</b> &mdash; {}".format(_esc(self.name), _esc(self.provider_name)),
            "Mode: Overlay (stacks above active basemap)" if self.is_overlay else "",
            "License: {}".format(_esc(self.license)) if self.license else "",
            _esc(self.provider.get("note", "")),
            "<i>{}</i>".format(_esc(self.attribution)) if self.attribution else "",
        ]
        if self.key:
            lines.append("Requires your own API key.")
        return "<br>".join(line for line in lines if line)


def _esc(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _validate_entry(entry, categories, providers):
    """Return an error string, or '' if the entry is usable."""
    for field in ("id", "name", "category", "provider", "layers"):
        if field not in entry:
            return "missing '{}'".format(field)
    if entry["category"] not in categories:
        return "unknown category '{}'".format(entry["category"])
    if entry["provider"] not in providers:
        return "unknown provider '{}'".format(entry["provider"])
    if not entry["layers"]:
        return "no layers"
    for layer in entry["layers"]:
        layer_type = layer.get("type")
        if layer_type not in LAYER_TYPES:
            return "unsupported layer type '{}'".format(layer_type)
        if layer_type in ("xyz", "wms", "wmts", "arcgis_image") and not layer.get("url"):
            return "{} layer without 'url'".format(layer_type)
        if layer_type == "vectortile" and not layer.get("style_url"):
            return "vectortile layer without 'style_url'"
        if layer_type == "wms" and not layer.get("layers"):
            return "wms layer without 'layers'"
        if layer_type == "wmts" and (not layer.get("layers") or not layer.get("tile_matrix_set")):
            return "wmts layer without 'layers' or 'tile_matrix_set'"
    return ""


def _read_json(path):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError) as exc:
        raise CatalogError("{}: {}".format(path, exc))


class Catalog:
    def __init__(self, bundled_path=BUNDLED_CATALOG, user_path=None):
        self.bundled_path = bundled_path
        self.user_path = user_path
        self.categories = []  # list of (id, name)
        self.providers = {}
        self.basemaps = []
        self.warnings = []
        self.load()

    def load(self):
        data = _read_json(self.bundled_path)
        self.warnings = []
        categories = [(c["id"], c["name"]) for c in data.get("categories", [])]
        providers = dict(data.get("providers", {}))
        entries = list(data.get("basemaps", []))

        if self.user_path and os.path.exists(self.user_path):
            try:
                user = _read_json(self.user_path)
            except CatalogError as exc:
                self.warnings.append(str(exc))
                user = {}
            known = {cid for cid, _ in categories}
            for cat in user.get("categories", []):
                if cat.get("id") and cat["id"] not in known:
                    categories.append((cat["id"], cat.get("name", cat["id"])))
                    known.add(cat["id"])
            providers.update(user.get("providers", {}))
            index = {e.get("id"): i for i, e in enumerate(entries)}
            for entry in user.get("basemaps", []):
                entry_id = entry.get("id")
                if entry_id in index:
                    entries[index[entry_id]] = entry
                else:
                    index[entry_id] = len(entries)
                    entries.append(entry)

        category_ids = {cid for cid, _ in categories}
        basemaps = []
        for entry in entries:
            if entry.get("hidden"):
                continue
            error = _validate_entry(entry, category_ids, providers)
            if error:
                self.warnings.append("{}: {}".format(entry.get("id", "?"), error))
                continue
            basemaps.append(Basemap(entry, providers.get(entry["provider"])))

        self.categories = categories
        self.providers = providers
        self.basemaps = basemaps

    def get(self, basemap_id):
        for basemap in self.basemaps:
            if basemap.id == basemap_id:
                return basemap
        return None

    def in_category(self, category_id):
        """Entries of one category, keyless ones first (keeps the grid clean)."""
        items = [b for b in self.basemaps if b.category == category_id]
        return sorted(items, key=lambda b: 1 if b.key else 0)

    def key_providers(self):
        """Provider ids that need an API key, in catalog order."""
        result = []
        for basemap in self.basemaps:
            if basemap.key and basemap.key not in result:
                result.append(basemap.key)
        return result

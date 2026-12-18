"""Persistent favorite basemaps stored in QGIS user settings."""

import json

from qgis.core import QgsSettings

FAVORITES_KEY = "basemap/favorites"


class FavoriteStore:
    """Stores ordered favorite basemap/overlay IDs in the QGIS profile."""

    def __init__(self):
        self._ids = None

    def _load(self):
        if self._ids is not None:
            return self._ids
        raw = QgsSettings().value(FAVORITES_KEY, "") or "[]"
        try:
            data = json.loads(raw)
            if not isinstance(data, list):
                data = []
        except ValueError:
            data = []
        self._ids = [str(item) for item in data if item]
        return self._ids

    def _save(self):
        QgsSettings().setValue(FAVORITES_KEY, json.dumps(self._load()))

    def all(self):
        return list(self._load())

    def is_favorite(self, basemap_id):
        return basemap_id in self._load()

    def toggle(self, basemap_id):
        """Toggle favorite status and return the new boolean state."""
        items = self._load()
        if basemap_id in items:
            items.remove(basemap_id)
            self._save()
            return False
        items.append(basemap_id)
        self._save()
        return True

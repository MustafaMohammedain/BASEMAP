"""Keeps exactly one basemap in the project, plus optional stackable overlays.

A single-layer basemap is added as a plain layer at the bottom of the layer
list. A multi-layer basemap (Imagery Hybrid, gray canvases, Ocean) is
added as one small group so its layers move and toggle together. A new basemap
takes the place of the old one without touching user layers or active overlays.

Overlays (kind == "overlay") toggle on/off independently and stack right above
the active basemap (below user layers).
"""

from qgis.core import QgsLayerTreeGroup, QgsLayerTreeLayer, QgsProject

from .layer_factory import PROP_ID, PROP_KIND, build_layers

PROP_GROUP = "basemap/group"
PROP_OVERLAY_GROUP = "basemap/overlay_group"


def _walk(group):
    for child in group.children():
        yield child
        if isinstance(child, QgsLayerTreeGroup):
            yield from _walk(child)


def _is_overlay_layer(layer):
    return layer is not None and layer.customProperty(PROP_KIND) == "overlay"


def _is_basemap_layer(layer):
    return (
        layer is not None
        and bool(layer.customProperty(PROP_ID))
        and layer.customProperty(PROP_KIND) != "overlay"
    )


class BasemapManager:
    def __init__(self, catalog, key_store):
        self.catalog = catalog
        self.key_store = key_store
        self._vector_cache = {}

    # ---- lookup -----------------------------------------------------------
    @staticmethod
    def _root():
        return QgsProject.instance().layerTreeRoot()

    def _plugin_nodes(self):
        """Top-level basemap nodes owned by the plugin (excluding overlays)."""
        nodes = []
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeGroup):
                if node.customProperty(PROP_GROUP):
                    nodes.append(node)
            elif isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                parent = node.parent()
                in_own_group = (
                    isinstance(parent, QgsLayerTreeGroup) and parent.customProperty(PROP_GROUP)
                )
                if _is_basemap_layer(layer) and not in_own_group:
                    nodes.append(node)
        return nodes

    def _plugin_layer_ids(self):
        ids = []
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                if _is_basemap_layer(layer):
                    ids.append(layer.id())
        return ids

    def current_id(self):
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                if _is_basemap_layer(layer):
                    return layer.customProperty(PROP_ID)
        return None

    def active_overlay_ids(self):
        """Return set of currently loaded overlay catalog IDs."""
        active = set()
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                if _is_overlay_layer(layer):
                    active.add(layer.customProperty(PROP_ID))
        return active

    def _overlay_layer_ids(self, overlay_id):
        ids = []
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                if _is_overlay_layer(layer) and layer.customProperty(PROP_ID) == overlay_id:
                    ids.append(layer.id())
        return ids

    # ---- actions ----------------------------------------------------------
    def apply(self, basemap):
        """Swap the current basemap for ``basemap`` (overlays & user layers stay untouched)."""
        key = self.key_store.get(basemap.key) if basemap.key else ""
        layers = build_layers(basemap, key=key, vector_cache=self._vector_cache)

        root = self._root()
        old_nodes = self._plugin_nodes()
        if old_nodes:
            parent = old_nodes[0].parent()
            index = parent.children().index(old_nodes[0])
        else:
            parent, index = root, len(root.children())

        self._clear()
        index = min(index, len(parent.children()))

        project = QgsProject.instance()
        for layer in layers:
            project.addMapLayer(layer, False)
        if len(layers) == 1:
            parent.insertChildNode(index, QgsLayerTreeLayer(layers[0]))
        else:
            group = parent.insertGroup(index, basemap.name)
            group.setCustomProperty(PROP_GROUP, True)
            for layer in layers:  # topmost first
                group.insertChildNode(len(group.children()), QgsLayerTreeLayer(layer))
            group.setExpanded(False)
        return layers

    def toggle_overlay(self, overlay):
        """Toggle an overlay ON or OFF without replacing the active basemap.

        Returns (added: bool, layers: list).
        """
        existing = self._overlay_layer_ids(overlay.id)
        if existing:
            self.remove_overlay(overlay.id)
            return False, []

        key = self.key_store.get(overlay.key) if overlay.key else ""
        layers = build_layers(overlay, key=key, vector_cache=self._vector_cache)

        root = self._root()
        basemap_nodes = self._plugin_nodes()
        if basemap_nodes:
            parent = basemap_nodes[0].parent()
            index = parent.children().index(basemap_nodes[0])  # right above basemap
        else:
            parent, index = root, len(root.children())

        project = QgsProject.instance()
        for layer in layers:
            project.addMapLayer(layer, False)
        if len(layers) == 1:
            parent.insertChildNode(index, QgsLayerTreeLayer(layers[0]))
        else:
            group = parent.insertGroup(index, overlay.name)
            group.setCustomProperty(PROP_OVERLAY_GROUP, overlay.id)
            for layer in layers:
                group.insertChildNode(len(group.children()), QgsLayerTreeLayer(layer))
            group.setExpanded(False)
        return True, layers

    def remove_overlay(self, overlay_id):
        ids = self._overlay_layer_ids(overlay_id)
        if ids:
            QgsProject.instance().removeMapLayers(ids)
        for node in list(_walk(self._root())):
            if (
                isinstance(node, QgsLayerTreeGroup)
                and node.customProperty(PROP_OVERLAY_GROUP) == overlay_id
            ):
                if not node.children():
                    node.parent().removeChildNode(node)
        return bool(ids)

    def _clear(self):
        ids = self._plugin_layer_ids()
        if ids:
            QgsProject.instance().removeMapLayers(ids)
        for node in list(_walk(self._root())):
            if isinstance(node, QgsLayerTreeGroup) and node.customProperty(PROP_GROUP):
                if not node.children():
                    node.parent().removeChildNode(node)
        return bool(ids)

    def remove(self):
        return self._clear()

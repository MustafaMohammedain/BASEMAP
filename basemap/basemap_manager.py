"""Keeps exactly one basemap in the project.

A single-layer basemap is added as a plain layer at the bottom of the layer
list. A multi-layer basemap (Imagery Hybrid, the gray canvases) is added as one
small group so its layers move and toggle together. A new basemap takes the
place of the old one, so if the user moved the basemap it stays where they put it.

Only layers the plugin created (tagged with ``basemap/id``) are ever removed.
"""

from qgis.core import QgsLayerTreeGroup, QgsLayerTreeLayer, QgsProject

from .layer_factory import PROP_ID, build_layers

PROP_GROUP = "basemap/group"


def _walk(group):
    for child in group.children():
        yield child
        if isinstance(child, QgsLayerTreeGroup):
            yield from _walk(child)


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
        """Top-level nodes owned by the plugin: tagged groups and tagged layers."""
        nodes = []
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeGroup):
                if node.customProperty(PROP_GROUP):
                    nodes.append(node)
            elif isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                parent = node.parent()
                in_own_group = isinstance(parent, QgsLayerTreeGroup) and parent.customProperty(PROP_GROUP)
                if layer is not None and layer.customProperty(PROP_ID) and not in_own_group:
                    nodes.append(node)
        return nodes

    def _plugin_layer_ids(self):
        ids = []
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                if layer is not None and layer.customProperty(PROP_ID):
                    ids.append(layer.id())
        return ids

    def current_id(self):
        for node in _walk(self._root()):
            if isinstance(node, QgsLayerTreeLayer):
                layer = node.layer()
                if layer is not None and layer.customProperty(PROP_ID):
                    return layer.customProperty(PROP_ID)
        return None

    # ---- actions ----------------------------------------------------------
    def apply(self, basemap):
        """Swap the current basemap for ``basemap``.

        Layers are built first, so a network or key error leaves the
        current basemap untouched. Raises MissingKeyError / BasemapError.
        """
        key = self.key_store.get(basemap.key) if basemap.key else ""
        layers = build_layers(basemap, key=key, vector_cache=self._vector_cache)

        # Where does the new basemap go? Where the old one was, else the bottom.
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

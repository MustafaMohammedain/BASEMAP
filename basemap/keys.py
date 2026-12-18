"""API keys for providers that need one (CARTO, MapTiler, Protomaps).

Keys are kept in the QGIS user settings. They are not put in the QGIS
authentication database on purpose: that would force a master-password
prompt, and the key ends up in the layer URL of any saved project anyway.
"""

from qgis.core import QgsSettings
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from .compat import enum_value

SETTINGS_PREFIX = "basemap/keys/"


class KeyStore:
    def get(self, provider_id):
        if not provider_id:
            return ""
        value = QgsSettings().value(SETTINGS_PREFIX + provider_id, "")
        return (value or "").strip()

    def set(self, provider_id, key):
        settings = QgsSettings()
        key = (key or "").strip()
        if key:
            settings.setValue(SETTINGS_PREFIX + provider_id, key)
        else:
            settings.remove(SETTINGS_PREFIX + provider_id)


class KeyDialog(QDialog):
    """Asks once for a provider's key, with a link to get a free one."""

    def __init__(self, provider_id, provider, current_key="", parent=None):
        super().__init__(parent)
        name = provider.get("name", provider_id)
        self.setWindowTitle("BASEMAP - {} API key".format(name))
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        intro = QLabel(
            "{name} basemaps need your own API key.<br>"
            "Get a key at <a href='{url}'>{url}</a> "
            "and paste it below.".format(
                name=name, url=provider.get("key_url", "")
            )
        )
        intro.setWordWrap(True)
        intro.setTextFormat(enum_value(Qt, "TextFormat", "RichText"))
        intro.setOpenExternalLinks(True)
        layout.addWidget(intro)

        if provider.get("key_hint"):
            hint = QLabel("<small>{}</small>".format(provider["key_hint"]))
            hint.setWordWrap(True)
            hint.setTextFormat(enum_value(Qt, "TextFormat", "RichText"))
            layout.addWidget(hint)

        self.edit = QLineEdit(current_key)
        self.edit.setPlaceholderText("Paste your {} API key".format(name))
        self.edit.setEchoMode(enum_value(QLineEdit, "EchoMode", "Password"))
        layout.addWidget(self.edit)

        show = QCheckBox("Show key")
        show.toggled.connect(self._toggle_echo)
        layout.addWidget(show)

        note = QLabel(
            "<small>The key is stored in your QGIS profile. QGIS also saves it "
            "inside the layer source of any project that uses this basemap, so "
            "remove the basemap before sharing a project file.</small>"
        )
        note.setWordWrap(True)
        note.setTextFormat(enum_value(Qt, "TextFormat", "RichText"))
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            enum_value(QDialogButtonBox, "StandardButton", "Save")
            | enum_value(QDialogButtonBox, "StandardButton", "Cancel")
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _toggle_echo(self, checked):
        mode = "Normal" if checked else "Password"
        self.edit.setEchoMode(enum_value(QLineEdit, "EchoMode", mode))

    def key(self):
        return self.edit.text().strip()


def ask_for_key(provider_id, provider, key_store, parent=None):
    """Show the dialog; save and return the key, or '' if cancelled."""
    dialog = KeyDialog(provider_id, provider, key_store.get(provider_id), parent)
    if dialog.exec():
        key_store.set(provider_id, dialog.key())
        return dialog.key()
    return ""

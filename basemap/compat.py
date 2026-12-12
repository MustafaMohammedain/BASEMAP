"""Small helpers so the same code runs on QGIS 3 (Qt5) and QGIS 4 (Qt6)."""

from qgis.core import Qgis

try:  # Qt6 / QGIS 4
    from qgis.PyQt.QtGui import QAction, QActionGroup  # noqa: F401
except ImportError:  # Qt5 / QGIS 3
    from qgis.PyQt.QtWidgets import QAction, QActionGroup  # noqa: F401


def enum_value(owner, enum_name, member):
    """Return ``owner.enum_name.member``, falling back to ``owner.member``."""
    scoped = getattr(owner, enum_name, None)
    if scoped is not None and hasattr(scoped, member):
        return getattr(scoped, member)
    return getattr(owner, member)


def message_level(name):
    """Qgis.MessageLevel.<name> on both QGIS 3 and 4."""
    return enum_value(Qgis, "MessageLevel", name)


def qbytes_to_str(data):
    """Decode a QByteArray (PyQt5 or PyQt6) to str."""
    try:
        raw = data.data()
    except AttributeError:
        raw = bytes(data)
    return raw.decode("utf-8")

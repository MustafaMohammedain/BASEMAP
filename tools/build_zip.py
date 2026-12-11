"""Build the installable plugin zip: python tools/build_zip.py

Creates dist/basemap-<version>.zip containing the 'basemap' folder,
ready for Plugins > Install from ZIP or upload to plugins.qgis.org.
"""

import configparser
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACKAGE = os.path.join(ROOT, "basemap")
SKIP_DIRS = {"__pycache__", ".git", ".pytest_cache"}
SKIP_EXT = {".pyc", ".pyo"}


def main():
    meta = configparser.ConfigParser()
    meta.read(os.path.join(PACKAGE, "metadata.txt"), encoding="utf-8")
    version = meta["general"]["version"]
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    target = os.path.join(ROOT, "dist", "basemap-{}.zip".format(version))
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for folder, dirs, files in os.walk(PACKAGE):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in files:
                if os.path.splitext(name)[1] in SKIP_EXT:
                    continue
                path = os.path.join(folder, name)
                archive.write(path, os.path.relpath(path, ROOT))
        archive.write(os.path.join(ROOT, "LICENSE"), os.path.join("basemap", "LICENSE"))
    print(target)


if __name__ == "__main__":
    main()

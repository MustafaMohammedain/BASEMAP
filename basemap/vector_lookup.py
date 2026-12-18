"""Resolve public vector styles without blocking the event loop."""
import json
from urllib.parse import urljoin

from qgis.core import QgsNetworkAccessManager
from qgis.PyQt.QtCore import QTimer, QUrl
from qgis.PyQt.QtNetwork import QNetworkRequest

from .layer_factory import cached_vector_source, parse_vector_source, store_vector_source


class Lookup:
    def __init__(self, cache):
        self.cache = cache
        self.reply = None
        self.generation = 0

    def cancel(self):
        self.generation += 1
        old, self.reply = self.reply, None
        if old is not None:
            old.abort()

    def prepare(self, basemap, ready, failed):
        self.cancel()
        token = self.generation
        urls = [
            d.style_url
            for d in basemap.layers
            if d.type == "vectortile"
            and not d.needs_key()
            and not cached_vector_source(d.style_url, self.cache)
        ]

        def get(url, callback):
            reply = QgsNetworkAccessManager.instance().get(QNetworkRequest(QUrl(url)))
            self.reply = reply
            timer = QTimer(reply)
            timer.setSingleShot(True)
            timer.timeout.connect(reply.abort)

            def finished():
                timer.stop()
                reply.deleteLater()
                if token != self.generation:
                    return
                self.reply = None
                try:
                    data = json.loads(bytes(reply.readAll()))
                    if not isinstance(data, dict):
                        raise ValueError()
                    callback(data)
                except (ValueError, TypeError, KeyError, AttributeError, IndexError):
                    failed("Could not read the vector style. Check your connection and try again.")

            reply.finished.connect(finished)
            timer.start(15000)

        def advance():
            if not urls:
                ready()
                return
            url = urls.pop()

            def style_loaded(style):
                def resolve(tilejson):
                    source = parse_vector_source(style, lambda _: tilejson, base_url=url)
                    if not source:
                        raise ValueError()
                    store_vector_source(url, source, self.cache)
                    advance()

                for source in style.get("sources", {}).values():
                    if source.get("type") == "vector":
                        if "url" in source and "tiles" not in source:
                            get(urljoin(url, source["url"]), resolve)
                            return
                        break
                resolve({})

            get(url, style_loaded)

        advance()

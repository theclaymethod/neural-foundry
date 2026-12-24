"""Loopback only. Compile a bounded selection of bundled recipes in memory."""

import base64, json, mimetypes, tempfile, threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .compiler import build, ASSETS
from .recipes import ALL, recipe
from .primitives.word_rules import STYLES

WEB = Path(__file__).parent / "web"
lock = threading.Lock()


@lru_cache(maxsize=24)
def compile_mix(base, keys, words, style):
    with tempfile.TemporaryDirectory() as tmp:
        meta = build([recipe(k, words, style) for k in keys], base=base, out=tmp)
        files = {p.suffix: p.read_bytes() for p in Path(tmp).iterdir()}
    return {
        "woff2": meta["woff2"],
        "lookups": meta["lookups"],
        "sets": meta["sets"],
        "palette": meta["palette"],
        "css": files[".css"].decode(),
        "fonts": {
            k: base64.b64encode(files["." + k]).decode() for k in ["woff2", "ttf"]
        },
    }


class Handler(BaseHTTPRequestHandler):
    def reply(self, data, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = {
            "/": WEB / "index.html",
            "/architecture": WEB / "architecture.html",
            "/sans.ttf": ASSETS / "geist.ttf",
            "/mono.ttf": ASSETS / "geistmono.ttf",
            "/components.js": WEB / "components.js",
            "/app.js": WEB / "app.js",
            "/style.css": WEB / "style.css",
        }.get(self.path)
        if not path:
            return self.send_error(404)
        self.reply(path.read_bytes(), mimetypes.guess_type(str(path))[0])

    def do_POST(self):
        if (
            self.path != "/compile"
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(400)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 4096:
                raise ValueError("Request too large")
            data = json.loads(self.rfile.read(length))
            base, keys, words, style = (
                data["base"],
                tuple(data["mix"]),
                tuple(data["words"]),
                data["style"],
            )
            if (
                base not in ("sans", "mono")
                or not set(keys) <= set(ALL)
                or len(keys) > 6
                or style not in STYLES
            ):
                raise ValueError("Invalid recipe")
            if len(words) > 16 or any(
                not isinstance(w, str)
                or not w.isascii()
                or not w.isprintable()
                or len(w) > 40
                for w in words
            ):
                raise ValueError("Use up to 16 ASCII phrases of at most 40 characters")
            with lock:
                result = compile_mix(base, keys, words, style)
        except (ValueError, TypeError, KeyError) as e:
            return self.reply(json.dumps({"error": str(e)}).encode(), status=400)
        self.reply(json.dumps(result).encode())


def serve(port):
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

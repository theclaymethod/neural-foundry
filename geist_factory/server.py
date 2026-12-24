"""Loopback compiler. Only explicit font configuration and integer models enter."""

import base64, json, mimetypes, re, tempfile, threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from fontTools.ttLib import TTLibError, TTFont
from .compiler import build, ASSETS
from .recipes import ALL, recipe
from .primitives.neural_fsm import neural_fsm
from .primitives.word_rules import STYLES

WEB = Path(__file__).parent / "web"
lock = threading.Lock()


def exported(model):
    if (
        not isinstance(model, dict)
        or not re.fullmatch("[A-Za-z0-9_-]{1,48}", model.get("name", ""))
        or model["name"] in ALL
    ):
        raise ValueError("Use a unique model name")
    v = model.get("version")
    if v not in (1, 2) or set(model) != {
        "name",
        "version",
        "head",
        "transition",
        "style" if v == 1 else "classes",
    }:
        raise ValueError("Unexpected plugin schema")
    if v == 2 and not model["classes"]:
        raise ValueError("Missing classes")
    return neural_fsm(model)


@lru_cache(maxsize=16)
def compile_mix(base, keys, words, style, plugin=None, custom=None):
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        if custom:
            base = folder / "custom.font"
            base.write_bytes(custom)
        plugins = [recipe(k, words, style) for k in keys]
        if plugin:
            plugins.append(exported(json.loads(plugin)))
        meta = build(plugins, base=base, out=tmp)
        files = {p.suffix: p.read_bytes() for p in folder.glob("geist-mega.*")}
        neural = next((p for p in plugins if p.model), None)
        glyphs = {}
        if neural:
            font = TTFont(folder / "geist-mega.woff2")
            info = meta["plugins"][neural.name]
            forms = (
                info["classes"] if "classes" in info else {"positive": info["styled"]}
            )
            glyphs = {
                k: {x: font.getGlyphID(g) for x, g in chars.items()}
                for k, chars in forms.items()
            }
    return {
        **{k: meta[k] for k in ("woff2", "lookups", "sets", "palette")},
        "glyphs": glyphs,
        "model": neural.model if neural else None,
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
        }.get(self.path)
        if not path and re.fullmatch(
            r"/[a-z]+\.(js|mjs|wasm|wgsl|css|json)", self.path
        ):
            path = WEB / self.path[1:]
        if not path or not path.is_file():
            return self.send_error(404)
        self.reply(
            path.read_bytes(), mimetypes.guess_type(str(path))[0] or "text/plain"
        )

    def do_POST(self):
        if (
            self.path != "/compile"
            or self.headers.get_content_type() != "application/json"
        ):
            return self.send_error(400)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 12 * 1024 * 1024:
                raise ValueError("Request too large")
            data = json.loads(self.rfile.read(length))
            if set(data) - {"base", "mix", "words", "style", "plugin", "font"}:
                raise ValueError("Unexpected fields")
            base, keys, words, style = (
                data["base"],
                tuple(data["mix"]),
                tuple(data["words"]),
                data["style"],
            )
            if (
                base not in ("sans", "mono", "custom")
                or not set(keys) <= set(ALL)
                or len(keys) != len(set(keys))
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
            custom = None
            if base == "custom":
                custom = base64.b64decode(data["font"], validate=True)
                if (
                    custom[:4] not in (b"OTTO", b"wOF2", b"\x00\x01\x00\x00")
                    or len(custom) > 8 * 1024 * 1024
                ):
                    raise ValueError("Choose a TTF, OTF or WOFF2 file up to 8 MiB")
            plugin = None
            if "plugin" in data:
                if "neural_slop" in keys:
                    raise ValueError("Choose a single neural model")
                plugin = json.dumps(data["plugin"], sort_keys=True)
                if len(plugin) > 32768:
                    raise ValueError("Plugin too large")
            with lock:
                result = compile_mix(base, keys, words, style, plugin, custom)
        except (ValueError, TypeError, KeyError, TTLibError, IndexError) as e:
            return self.reply(json.dumps({"error": str(e)}).encode(), status=400)
        except Exception:
            return self.reply(
                b'{"error":"Cannot compile this base font and mix"}', status=400
            )
        self.reply(json.dumps(result).encode())


def serve(port):
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()

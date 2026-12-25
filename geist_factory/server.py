"""Serve an immutable snapshot of the static app. No uploads or build endpoint."""

import hashlib
import json
import mimetypes
import re
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import distribution
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

import fontTools

ROOT = Path(__file__).parent
WEB = ROOT / "web"


def compiler_archive():
    """Ship the installed pure Python compiler sources to the browser."""
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:

        def add(name, data):
            z.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)

        ft = Path(fontTools.__file__).parent
        for f in sorted(ft.rglob("*.py")):
            add("fontTools/" + f.relative_to(ft).as_posix(), f.read_bytes())
        dist = distribution("fonttools")
        for f in dist.files or ():
            if "licenses/" in str(f):
                add("fontTools/" + f.name, dist.locate_file(f).read_bytes())
        for pattern in (
            "__init__.py",
            "compiler.py",
            "browser.py",
            "recipes/*.py",
            "primitives/*.py",
            "assets/neural_slop.json",
            "assets/tokens.json",
        ):
            for f in sorted(ROOT.glob(pattern)):
                add("geist_factory/" + f.relative_to(ROOT).as_posix(), f.read_bytes())
    return buf.getvalue()


def snapshot(base=""):
    """Map each URL path under a base such as /geist-foundry to its bytes."""
    files = {
        "/" + f.name: f.read_bytes()
        for f in WEB.iterdir()
        if f.is_file() and not f.name.startswith(".")
    }
    files["/"] = files.pop("/index.html")
    files["/architecture"] = files.pop("/architecture.html")
    files["/compiler.zip"] = compiler_archive()
    for name, model in (("scope", "scope"), ("jargon", "corporate")):
        exported = json.loads((ROOT / f"assets/{model}-webgpu.json").read_text())
        files[f"/{name}.json"] = json.dumps({**exported, "name": name}).encode()
    files["/sans.ttf"] = (ROOT / "assets/geist.ttf").read_bytes()
    files["/mono.ttf"] = (ROOT / "assets/geistmono.ttf").read_bytes()
    version = hashlib.sha256()
    for name, data in sorted(files.items()):
        version.update(name.encode())
        version.update(data)
    sw = files.pop("/sw.js")
    files = {base + name: data for name, data in files.items()}
    files[base + "/sw.js"] = (
        f'const CACHE="geist-foundry-{version.hexdigest()[:16]}";\nconst BASE={json.dumps(base + "/")};\nconst FILES={json.dumps(sorted(files))};\n'.encode()
        + sw
    )
    return files


def export(base, out):
    """Write the app under a web root for any static host. Return its folder."""
    if not re.fullmatch(r"(/[a-zA-Z0-9_-]+)*", base):
        raise ValueError("Use a base path such as /geist-foundry")
    pages = {base + "/": "/index.html", base + "/architecture": "/architecture.html"}
    folder = Path(out) / base.lstrip("/")
    folder.mkdir(parents=True, exist_ok=True)
    for path, data in snapshot(base).items():
        name = pages.get(path, path.removeprefix(base))
        (folder / name.lstrip("/")).write_bytes(data)
    return folder


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        path = urlsplit(self.path).path
        data = self.server.files.get(path)
        if data is None and path + "/" in self.server.files:
            self.send_response(307)
            self.send_header("Location", self.path.replace(path, path + "/", 1))
            self.send_header("Content-Length", "0")
            return self.end_headers()
        if data is None:
            return self.send_error(404)
        mime = (
            "text/html"
            if path.endswith(("/", "/architecture"))
            else mimetypes.guess_type(path)[0]
        )
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Cache-Control", "no-cache")
        if path.endswith("/sw.js"):
            self.send_header(
                "Service-Worker-Allowed", path.removesuffix("/sw.js") or "/"
            )
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_HEAD = do_GET


class StaticServer(ThreadingHTTPServer):
    request_queue_size = 128


def serve(port):
    server = StaticServer(("127.0.0.1", port), Handler)
    server.files = snapshot()
    server.serve_forever()

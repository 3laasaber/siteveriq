"""Serves the web app that local/web_static.py built as plain files, so that no Node.js runs on the customer's computer.

Like web/proxy.ts on a server, each page gets a number for the scripts written into it, and a policy that runs only those and the
files of the app. ('strict-dynamic' would stop files that React asks for later, because a plain file cannot hand it the number.)
"""

from __future__ import annotations

import mimetypes
import re
import secrets
from pathlib import Path

from fastapi import FastAPI, Request, Response

ANY = "iye-any-id"  # the same word as in local/web_static.py
ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
TYPES = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".txt": "text/x-component", ".webmanifest": "application/manifest+json"}


class Pages:
    def __init__(self, folder: Path):
        self.files = {"/" + f.relative_to(folder).as_posix(): f for f in folder.rglob("*") if f.is_file()}
        if "/index.html" not in self.files:
            raise FileNotFoundError(f"{folder} holds no web app")

    def find(self, path: str) -> tuple[Path, str | None] | None:
        """The file for an address, and the id in it when one page serves many."""
        path = path.rstrip("/") or "/index"
        for name in (path, path + ".html"):
            if f := self.files.get(name):
                return f, None
        parts = path.split("/")
        for i, part in enumerate(parts):
            if i and ID.fullmatch(bare := part.removesuffix(".txt")):
                name = "/".join([*parts[:i], ANY + part[len(bare):], *parts[i + 1:]])
                if f := self.files.get(name) or self.files.get(name + ".html"):
                    return f, bare
        return None

    def answer(self, path: str) -> Response:
        found = self.find(path)
        file, one = found or (self.files.get("/404.html"), None)
        if file is None:
            return Response("Not found", 404, media_type="text/plain")
        kind = TYPES.get(file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
        body, head = file.read_bytes(), {"Cache-Control": "public, max-age=31536000, immutable" if path.startswith(("/_next/static/", "/fonts/")) else "no-store"}
        if file.suffix in (".html", ".txt"):
            if one:
                body = body.replace(ANY.encode(), one.encode())
            if file.suffix == ".html":
                nonce = secrets.token_urlsafe(18)
                body = body.replace(b"<script", b'<script nonce="%s"' % nonce.encode())
                head["Content-Security-Policy"] = (
                    f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
                    "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
        return Response(body, 200 if found else 404, headers=head, media_type=kind)


def register_pages(app: FastAPI, folder: Path) -> Pages:
    """Call this last: it takes every address that nothing else answers."""
    pages = Pages(folder)

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def page(path: str, request: Request):
        if path.startswith("api/"):
            return Response('{"detail":"Not Found"}', 404, media_type="application/json")
        return pages.answer("/" + path)

    return pages

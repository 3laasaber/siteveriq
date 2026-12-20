"""Organization logo upload: byte-sniffed formats, limits, roles and tenant scoping."""

import struct
import zlib

import pytest

from siteveriq import images

from .conftest import CSRF, mailed_token, tenant_client


def png(w=64, h=32) -> bytes:
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b"".join(b"\x00" + b"\x00\x00\x00" * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def jpeg(w=40, h=20) -> bytes:
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    sof = b"\xff\xc0" + struct.pack(">HBHHB", 11, 8, h, w, 1) + b"\x01\x11\x00"
    return b"\xff\xd8" + app0 + sof + b"\xff\xd9"


def webp(w=100, h=50) -> bytes:
    body = b"VP8X" + struct.pack("<I", 10) + b"\x00\x00\x00\x00" + (w - 1).to_bytes(3, "little") + (h - 1).to_bytes(3, "little")
    return b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WEBP" + body


def test_identify_accepts_real_formats_and_reads_sizes():
    assert images.identify(png(64, 32)) == images.ImageInfo("png", 64, 32)
    assert images.identify(jpeg(40, 20)) == images.ImageInfo("jpeg", 40, 20)
    assert images.identify(webp(100, 50)) == images.ImageInfo("webp", 100, 50)


@pytest.mark.parametrize("data", [
    b"",
    b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
    b"<html><script>alert(1)</script></html>",
    b"GIF89a" + b"\x00" * 20,
    b"\x89PNG\r\n\x1a\n" + b"\x00" * 4,  # truncated
    png(8, 8),  # too small
    png(4000, 16),  # too wide
])
def test_identify_rejects(data):
    with pytest.raises(images.ImageError):
        images.identify(data)


def put_logo(c, data):
    return c.put("/api/org/logo", content=data, headers=CSRF | {"Content-Type": "application/octet-stream"})


def test_upload_serve_replace_and_delete(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    assert a.get("/api/org/logo").status_code == 404
    r = put_logo(a, png())
    assert r.status_code == 200 and r.json()["logo"] and r.json()["logo_size"] == [64, 32]
    got = a.get("/api/org/logo")
    assert got.status_code == 200 and got.content == png()
    assert got.headers["content-type"] == "image/png" and got.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in got.headers["content-security-policy"]
    # Replacing with another format removes the old file.
    assert put_logo(a, webp()).status_code == 200
    files = sorted(p.name for p in (app.state.settings.data_dir / "logos").iterdir())
    assert len(files) == 1 and files[0].endswith(".webp")
    assert a.get("/api/org/logo").headers["content-type"] == "image/webp"
    assert a.delete("/api/org/logo").json()["logo"] is None
    assert a.get("/api/org/logo").status_code == 404


def test_upload_limits(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    assert put_logo(a, b"\x89PNG\r\n\x1a\n" + b"\x00" * (images.MAX_BYTES + 10)).status_code == 413
    r = put_logo(a, b'<svg onload="alert(1)"/>')
    assert r.status_code == 400 and "SVG" in r.json()["detail"]


def test_logo_is_per_org_and_admin_only(app):
    a = tenant_client(app, "owner@a.test", "A Org")
    b = tenant_client(app, "owner@b.test", "B Org")
    assert put_logo(a, png()).status_code == 200
    assert b.get("/api/org/logo").status_code == 404
    assert b.get("/api/auth/me").json()["org"]["logo"] is None
    # A member of A can see the logo but not change it.
    m = tenant_client(app, "mem@a.test", "M Org")
    a.post("/api/org/invitations", json={"email": "mem@a.test", "role": "member"})
    m.post("/api/invitations/accept", json={"token": mailed_token(app, "mem@a.test", "invite")})
    assert m.get("/api/org/logo").status_code == 200
    assert put_logo(m, png()).status_code == 403
    assert m.delete("/api/org/logo").status_code == 403
    assert TestClientAnon(app).get("/api/org/logo").status_code == 401


def TestClientAnon(app):
    from fastapi.testclient import TestClient

    return TestClient(app)

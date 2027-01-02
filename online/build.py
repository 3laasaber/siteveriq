"""Puts the static pages together: a page for downloading IronEye, and the optional online list. Plain files, no server code.

    python online/build.py --out DIR [--project https://xxxx.supabase.co --key sb_publishable_…] [--files build.json …] [--from https://…/]

Without --project the online list says that it is not set up. --files are the build.json files of local/build.py; --from is where the
finished downloads are. They are larger than what Cloudflare Pages takes in one file (25 MiB), so they have to lie elsewhere.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
from siteveriq.local.online import Trouble, read_line  # noqa: E402

PUBLIC = HERE.parent / "web" / "public"
TAKEN = ["fonts/baloo-bhaijaan-2-arabic-wght-normal.woff2", "fonts/baloo-bhaijaan-2-latin-wght-normal.woff2", "fonts/OFL.txt", "owl/w_look.webp", "owl/w_idle.webp"]


def build(out: Path, project: str = "", key: str = "", files: list[Path] | None = None, source: str = "") -> dict:
    if project:
        try:
            project, key, _ = read_line(f"{project} {key} 0000-0000-0000")  # the same rules as on the customer's computer: https, and no key that may do everything
        except Trouble as exc:
            raise SystemExit(f"This project or key cannot be used: {exc.code}") from exc
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty.")
    shutil.copytree(HERE / "site", out, dirs_exist_ok=True)
    for name in TAKEN:
        (out / name).parent.mkdir(exist_ok=True)
        shutil.copy2(PUBLIC / name, out / name)
    downloads = []
    for f in files or []:
        d = json.loads(f.read_text("utf-8"))
        if not source.startswith("https://"):
            raise SystemExit("--from must begin with https://")
        downloads.append({"system": "windows" if "Windows" in d["file"] else "linux", "url": source.rstrip("/") + "/" + d["file"], "mb": round(d["file_mb"]), "sha256": d["sha256"]})
    config = {"project": project, "key": key, "downloads": downloads}
    (out / "config.js").write_text(f"window.IRONEYE = {json.dumps(config, indent=1)};\n", "utf-8")
    head = (out / "_headers").read_text("utf-8")
    (out / "_headers").write_text(head.replace("PROJECT", project).replace("  ;", " ;"), "utf-8")
    return config


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--project", default="")
    ap.add_argument("--key", default="")
    ap.add_argument("--files", type=Path, nargs="*")
    ap.add_argument("--from", dest="source", default="")
    a = ap.parse_args()
    build(a.out, a.project, a.key, a.files, a.source)
    print(f"{sum(f.is_file() for f in a.out.rglob('*'))} files in {a.out}")

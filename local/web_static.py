"""Builds the web app as plain files (no Node.js needed to serve them) for the edition that runs on the customer's computer.

    python local/web_static.py OUT        # needs Node.js 22 and `npm ci` in web/ (or a node_modules folder there)

Works on a copy: what a static build cannot have is taken out there, and the app itself stays as it is.
* `proxy.ts` and the number for scripts: backend/siteveriq/local/pages.py puts both on each page when it serves it.
* Pages whose address holds an id are built once for the id ANY, which the same file replaces.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANY = "iye-any-id"  # the same word as in backend/siteveriq/local/pages.py
NONCE = '(await headers()).get("content-security-policy")?.match(/\'nonce-([^\']+)\'/)?.[1]'
CONFIG = """import type { NextConfig } from "next";
export default { output: "export", reactStrictMode: true, images: { unoptimized: true } } satisfies NextConfig;
"""
ONE_PAGE = f"""import type {{ ReactNode }} from "react";
export const dynamicParams = false;
export function generateStaticParams() {{
  return [{{ id: "{ANY}" }}];
}}
export default function Layout({{ children }}: {{ children: ReactNode }}) {{
  return children;
}}
"""


def build(out: Path, web: Path = ROOT / "web") -> Path:
    npm = shutil.which("npm") or sys.exit("Node.js is missing (it is needed to build, not to use the program).")
    with tempfile.TemporaryDirectory(dir=web.parent, prefix=".static-") as tmp:
        copy = Path(tmp) / "web"
        skip = shutil.ignore_patterns("node_modules", ".next", "out", "e2e", "playwright.config.ts", "test-results", "playwright-report", "*.tsbuildinfo")
        shutil.copytree(web, copy, ignore=skip)
        if (web / "node_modules").is_dir():
            shutil.copytree(web / "node_modules", copy / "node_modules", copy_function=_link, symlinks=True)
        else:
            subprocess.run([npm, "ci", "--no-audit", "--no-fund"], cwd=copy, check=True)
        (copy / "proxy.ts").unlink()
        (copy / "next.config.ts").write_text(CONFIG, encoding="utf-8")
        layout = copy / "app" / "layout.tsx"
        text = layout.read_text(encoding="utf-8")
        for old, new in ((NONCE, "undefined"), ('import { headers } from "next/headers";\n', "")):
            if text.count(old) != 1:
                sys.exit(f"web/app/layout.tsx changed: cannot find {old!r}")
            text = text.replace(old, new)
        layout.write_text(text, encoding="utf-8")
        for page in (copy / "app").rglob("[[]id[]]"):
            (page / "layout.tsx").write_text(ONE_PAGE, encoding="utf-8")
        subprocess.run([npm, "run", "build"], cwd=copy, check=True, env={**os.environ, "NEXT_TELEMETRY_DISABLED": "1"})
        shutil.rmtree(out, ignore_errors=True)
        shutil.copytree(copy / "out", out)
    same_names(out)
    return out


def same_names(out: Path) -> None:
    """The app asks for `__next.runs.new.__PAGE__.txt`. Built on Windows, Next.js leaves folders in such a name; here they become dots."""
    for folder in [d for d in out.rglob("__next.*") if d.is_dir()]:
        for f in [f for f in folder.rglob("*") if f.is_file()]:
            f.rename(folder.parent / ".".join([folder.name, *f.relative_to(folder).parts]))
        shutil.rmtree(folder)
    without = [p for p in out.rglob("*.html") if p.stem not in ("404", "_not-found", "index") and not list(p.with_suffix("").glob("__next.*__PAGE__.txt"))]
    if without:
        sys.exit(f"These pages have no data for moving to them: {[p.relative_to(out).as_posix() for p in without]}")


def _link(src, dst):
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


if __name__ == "__main__":
    made = build(Path(sys.argv[1]).resolve())
    files = [f for f in made.rglob("*") if f.is_file()]
    print(f"{len(files)} files, {sum(f.stat().st_size for f in files) / 1e6:.1f} MB in {made}")

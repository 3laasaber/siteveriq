"""Puts everything that the edition for one computer needs into one folder, and that folder into one file to download.

    python local/build.py --out DIR [--browser DIR]      for the system it runs on: Windows or Linux, 64-bit Intel/AMD

The person who gets it needs no Python, Node.js, Docker or installer, and nothing is downloaded at their computer.
Python and every package are checked against checksums in this repository; the browser comes from the Playwright version that is
pinned there. --browser takes the browser from a folder (for a build without access to Playwright's download server).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
RELEASE = "https://github.com/astral-sh/python-build-standalone/releases/download/20261201/"
PYTHON = {
    "Windows": ("cpython-3.13.18+20261201-x86_64-pc-windows-msvc-install_only_stripped.tar.gz", "cf57a88854708ab4db73fbc025cad94bc690edf199302e64c6dcad5723417382"),
    "Linux": ("cpython-3.13.18+20261201-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz", "6b9a3ca15bd1a14613d89ad374d7bd2e020e7a5ac7df2ad0159fd10d8605a182"),
}
# Parts of Python that the program never uses.
SPARE = ("tcl", "include", "libs", "share", "Scripts", "Lib/test", "Lib/idlelib", "Lib/tkinter", "Lib/turtledemo", "Lib/ensurepip", "Lib/site-packages/pip", "Lib/site-packages/pip-*",
         "DLLs/tcl86t.dll", "DLLs/tk86t.dll", "DLLs/_tkinter.pyd", "lib/tcl8.6", "lib/tk8.6", "lib/itcl4*", "lib/thread2*", "lib/pkgconfig", "lib/python3.13/test",
         "lib/python3.13/idlelib", "lib/python3.13/tkinter", "lib/python3.13/turtledemo", "lib/python3.13/ensurepip", "lib/python3.13/config-*",
         "lib/python3.13/site-packages/pip", "lib/python3.13/site-packages/pip-*", "bin/pip*", "bin/idle*", "bin/pydoc*", "bin/2to3*", "bin/*-config")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while part := f.read(1 << 20):
            h.update(part)
    return h.hexdigest()


def mb(folder: Path) -> float:
    return round(sum(f.stat().st_size for f in folder.rglob("*") if f.is_file() and not f.is_symlink()) / 1e6, 1)


def python_into(app: Path, cache: Path) -> Path:
    name, want = PYTHON[platform.system()]
    file = cache / name
    if not file.exists() or sha256(file) != want:
        cache.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(RELEASE + name.replace("+", "%2B"), file)
    if (got := sha256(file)) != want:
        file.unlink()
        sys.exit(f"{name} is not the file that was expected (sha256 {got}).")
    with tarfile.open(file) as t:
        t.extractall(app, filter="data")  # into app/python
    return app / "python" / ("python.exe" if WINDOWS else "bin/python3")


def clean_env(app: Path) -> dict[str, str]:
    return {**{k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "VIRTUAL_ENV"))}, "PLAYWRIGHT_BROWSERS_PATH": str(app / "browser"), "PYTHONNOUSERSITE": "1"}


def packages_into(python: Path, app: Path) -> Path:
    env = clean_env(app)
    subprocess.run([python, "-m", "pip", "install", "--no-cache-dir", "--disable-pip-version-check", "--require-hashes", "--only-binary", ":all:", "--no-compile", "-q",
                    "-r", ROOT / "local" / "requirements.lock"], check=True, env=env)
    site = Path(subprocess.run([python, "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"], check=True, env=env, capture_output=True, text=True).stdout.strip())
    for name in ("siteveriq", "demo_shop"):
        shutil.copytree(ROOT / "backend" / name, site / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "web"))
    return site


def browser_into(python: Path, app: Path, given: Path | None) -> None:
    if given is None:
        subprocess.run([python, "-m", "playwright", "install", "--only-shell", "chromium"], check=True, env=clean_env(app))
        return
    for folder in (*given.glob("chromium_headless_shell-*"), *given.glob("ffmpeg-*")):
        shutil.copytree(folder, app / "browser" / folder.name, symlinks=True)


def pages_into(folder: Path) -> None:
    spec = importlib.util.spec_from_file_location("web_static", ROOT / "local" / "web_static.py")
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    made.build(folder)


def without(python_home: Path) -> None:
    for pattern in SPARE:
        for path in python_home.glob(pattern):
            shutil.rmtree(path) if path.is_dir() and not path.is_symlink() else path.unlink(missing_ok=True)
    for path in list(python_home.rglob("__pycache__")):
        shutil.rmtree(path)


def outside(app: Path, folder: Path) -> None:
    """What the person sees when they open the folder."""
    mine = ROOT / "local" / ("windows" if WINDOWS else "linux")
    for f in mine.iterdir():
        # Windows reads .cmd files with Windows line ends only.
        text = f.read_text(encoding="utf-8").replace("\r\n", "\n")
        (folder / f.name).write_text(text, encoding="utf-8", newline="\r\n" if WINDOWS else "\n")
        if not WINDOWS:
            (folder / f.name).chmod(0o755)
    for f in ("START HERE.txt", "ابدأ من هنا.txt"):
        (folder / f).write_text((ROOT / "local" / f).read_text(encoding="utf-8"), encoding="utf-8-sig" if WINDOWS else "utf-8", newline="\r\n" if WINDOWS else "\n")
    shutil.copy2(ROOT / "local" / "LICENCES.md", app / "LICENCES.md")


def commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def manifest(app: Path, python: Path, folder: Path) -> dict:
    """What is in it, and how to see that nothing was changed."""
    env = clean_env(app)
    said = subprocess.run([python, "-c", "import json, importlib.metadata as m, platform; print(json.dumps([platform.python_version(), {d.metadata['Name']: d.version for d in m.distributions()}]))"],
                          check=True, env=env, capture_output=True, text=True).stdout
    version, packages = json.loads(said)
    files = {f.relative_to(folder).as_posix(): sha256(f) for f in sorted(folder.rglob("*")) if f.is_file() and not f.is_symlink()}
    got = {"program": "IronEye, edition for one computer", "version": next(line.split('"')[1] for line in (ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8").splitlines() if line.startswith("version")),
           "commit": commit(), "system": platform.system(), "python": version, "packages": packages, "browser": sorted(p.name for p in (app / "browser").iterdir() if not p.name.startswith(".")),
           "signed": False, "size_mb": {"python and packages": mb(app / "python"), "browser": mb(app / "browser"), "pages": mb(next((app / "python").rglob("siteveriq/local/web"))), "all": mb(folder)}, "files": files}
    (app / "manifest.json").write_text(json.dumps(got, indent=1, ensure_ascii=False), encoding="utf-8")
    return got


def packed(folder: Path) -> Path:
    if WINDOWS:
        out = folder.parent / "IronEye-Windows.zip"
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f in sorted(folder.rglob("*")):
                if f.is_file():
                    z.write(f, Path(folder.name) / f.relative_to(folder))
        return out
    out = folder.parent / "IronEye-Linux.tar.gz"
    with tarfile.open(out, "w:gz", compresslevel=9) as t:
        t.add(folder, folder.name, filter=lambda i: i.replace(uid=0, gid=0, uname="", gname="", deep=False))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--browser", type=Path)
    ap.add_argument("--cache", type=Path, default=ROOT / ".local-preview" / "downloads")
    a = ap.parse_args()
    if platform.system() not in PYTHON or platform.machine().lower() not in ("amd64", "x86_64"):
        sys.exit("This builds on Windows or Linux with a 64-bit Intel or AMD processor.")
    folder = a.out.resolve() / "IronEye"
    shutil.rmtree(folder, ignore_errors=True)
    app = folder / "app"
    app.mkdir(parents=True)
    python = python_into(app, a.cache)
    site = packages_into(python, app)
    browser_into(python, app, a.browser)
    pages_into(site / "siteveriq" / "local" / "web")
    without(app / "python")
    outside(app, folder)
    got = manifest(app, python, folder)
    # The run that wrote the manifest left compiled files behind, which the manifest does not name.
    for path in list(app.rglob("__pycache__")):
        shutil.rmtree(path)
    file = packed(folder)
    got = {k: v for k, v in got.items() if k != "files"} | {"file": file.name, "file_mb": round(file.stat().st_size / 1e6, 1), "sha256": sha256(file), "files": len(got["files"])}
    (a.out / "build.json").write_text(json.dumps(got, indent=1), encoding="utf-8")
    print(json.dumps(got, indent=1))


if __name__ == "__main__":
    main()

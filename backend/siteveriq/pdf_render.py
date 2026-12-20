"""Print a trusted, self-contained HTML document to PDF with the bundled Chromium.

The document is ours, but it quotes site text, so it is printed in a separate process with a minimal environment,
with JavaScript off and every request refused.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

from .worker_client import IS_WINDOWS, _limits, browsers_path

_one = threading.Lock()  # one Chromium for printing at a time
FOOTER = ('<div style="font-size:8px;width:100%;text-align:center;color:#55655d">'
          '<span class="pageNumber"></span> / <span class="totalPages"></span></div>')


class PdfError(RuntimeError):
    pass


def render_pdf(html: str, timeout_s: float = 90.0) -> bytes:
    if not _one.acquire(timeout=timeout_s):
        raise PdfError("busy")
    try:
        with tempfile.TemporaryDirectory(prefix="ironeye-pdf-") as home:
            env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": home, "TMPDIR": home, "LANG": "C.UTF-8",
                   "PYTHONPATH": str(Path(__file__).resolve().parent.parent),
                   "PLAYWRIGHT_BROWSERS_PATH": browsers_path()}
            extra = {} if IS_WINDOWS else {"preexec_fn": _limits(0)}
            if IS_WINDOWS:
                env |= {k: os.environ.get(k, "") for k in ("SYSTEMROOT", "LOCALAPPDATA", "TEMP", "TMP")}
            try:
                p = subprocess.run([sys.executable, "-m", "siteveriq.pdf_render"], input=html.encode(),
                                   capture_output=True, cwd=home, env=env, timeout=timeout_s, check=False, **extra)
            except subprocess.TimeoutExpired as exc:
                raise PdfError("timeout") from exc
    finally:
        _one.release()
    if p.returncode or not p.stdout.startswith(b"%PDF"):
        raise PdfError(p.stderr.decode("utf-8", "replace")[-300:] or "no output")
    return p.stdout


def main() -> int:
    from playwright.sync_api import sync_playwright

    from .worker.main import CHROMIUM_ARGS

    html = sys.stdin.buffer.read().decode()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=CHROMIUM_ARGS)
        page = browser.new_context(java_script_enabled=False, offline=True).new_page()
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith("data:") else r.abort())
        page.set_content(html, wait_until="load")
        pdf = page.pdf(format="A4", print_background=True, display_header_footer=True, header_template="<span></span>",
                       footer_template=FOOTER, margin={"top": "14mm", "bottom": "16mm", "left": "13mm", "right": "13mm"},
                       tagged=True, outline=True)
        browser.close()
    sys.stdout.buffer.write(pdf)
    return 0


if __name__ == "__main__":
    sys.exit(main())

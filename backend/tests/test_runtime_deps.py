"""Every third-party module the shipped packages import must be a declared runtime dependency.

Found by the preview image: billing_api imported httpx, which was only a dev dependency, so a production install
could not start the API while the test environment (which has dev dependencies) passed.
"""

import ast
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# import name -> distribution name, where they differ
DIST = {"multipart": "python-multipart", "dns": "dnspython"}
LOCAL = {"siteveriq", "demo_shop"}


def imported_top_level(package: Path) -> set[str]:
    names: set[str] = set()
    for f in package.rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    return names


def test_shipped_imports_are_declared_runtime_dependencies():
    declared = {d.split(">")[0].split("=")[0].split("<")[0].strip().lower()
                for d in tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]}
    used = imported_top_level(ROOT / "siteveriq") | imported_top_level(ROOT / "demo_shop")
    third_party = {n for n in used if n not in sys.stdlib_module_names and n not in LOCAL and n != "__future__"}
    missing = sorted(n for n in third_party if DIST.get(n, n).lower() not in declared)
    assert missing == [], f"imported but not declared in [project.dependencies]: {missing}"


def test_page_audit_script_ships_with_the_installed_package():
    """A normal install copies only declared data files; without this one every page check would fail."""
    import tomllib
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["setuptools"]["package-data"]
    scripts = [p.name for p in (root / "siteveriq" / "worker").glob("*.js")]
    assert scripts and "*.js" in data["siteveriq.worker"]

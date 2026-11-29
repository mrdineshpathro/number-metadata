"""Guardrails: the application must not grow network-dependent code."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "phone_metadata"

FORBIDDEN_MODULES = {
    "aiohttp",
    "http",
    "http.client",
    "httplib",
    "requests",
    "urllib",
    "urllib.error",
    "urllib.parse",
    "urllib.request",
    "urllib3",
    "socket",
    "ssl",
    "httpx",
}

# webbrowser is allowed only in the isolated launcher, imported after confirm.
BROWSER_ONLY = "browser_launch.py"


def _iter_python_files() -> list[Path]:
    return sorted(SRC.glob("*.py"))


def test_source_has_no_network_imports() -> None:
    offenders: list[str] = []
    for path in _iter_python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                root = name.split(".")[0]
                if name in FORBIDDEN_MODULES or root in FORBIDDEN_MODULES:
                    offenders.append(f"{path.name}: {name}")
                if (name == "webbrowser" or root == "webbrowser") and path.name != BROWSER_ONLY:
                    offenders.append(f"{path.name}: webbrowser")
    assert offenders == []


def test_source_does_not_call_url_openers() -> None:
    needles = ("urlopen", "requests.get", "httpx.", "socket.socket")
    hits: list[str] = []
    for path in _iter_python_files():
        text = path.read_text(encoding="utf-8")
        for needle in needles:
            if needle in text:
                hits.append(f"{path.name}: {needle}")
        if "webbrowser.open" in text and path.name != BROWSER_ONLY:
            hits.append(f"{path.name}: webbrowser.open")
    assert hits == []


def test_weblinks_module_has_no_network_imports() -> None:
    path = SRC / "weblinks.py"
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = []
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif node.module:
                modules = [node.module]
            for name in modules:
                root = name.split(".")[0]
                assert root not in FORBIDDEN_MODULES | {"webbrowser"}

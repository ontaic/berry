"""Unified, hardened installer backends (APT, Flatpak, vetted scripts) for Berry Store."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SYSTEM_CATALOG_PATH = Path("/etc/berry/store/apps.json")
LOCAL_CATALOG_PATH = Path(__file__).resolve().parents[1] / "catalog" / "apps.json"
CATALOG_PATH = SYSTEM_CATALOG_PATH if SYSTEM_CATALOG_PATH.exists() else LOCAL_CATALOG_PATH

# Strict ref allowlists to prevent command or flag injection
_APT_PKG_RE = re.compile(r"^[a-z0-9][a-z0-9+\-.]{1,63}$")
_FLATPAK_REF_RE = re.compile(r"^[A-Za-z0-9_]+(\.[A-Za-z0-9_-]+){2,}$")
_SCRIPT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


@dataclass(frozen=True)
class StoreApp:
    id: str
    name: str
    summary: str
    category: str
    backend: str
    ref: str
    compatibility: dict[str, str]


def validate_package_ref(backend: str, ref: str) -> None:
    if backend == "apt" and not _APT_PKG_RE.match(ref):
        raise ValueError(f"Invalid APT package name: {ref!r}")
    if backend == "flatpak" and not _FLATPAK_REF_RE.match(ref):
        raise ValueError(f"Invalid Flatpak app ID: {ref!r}")
    if backend == "script" and not _SCRIPT_ID_RE.match(ref):
        raise ValueError(f"Invalid vetted script ID: {ref!r}")
    if backend not in ("apt", "flatpak", "script"):
        raise ValueError(f"Unsupported backend: {backend!r}")


def load_catalog(path: Path = CATALOG_PATH) -> list[StoreApp]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    apps: list[StoreApp] = []
    for item in data.get("apps", []):
        backend = item["source"]["backend"]
        ref = item["source"]["ref"]
        validate_package_ref(backend, ref)
        apps.append(
            StoreApp(
                id=item["id"],
                name=item["name"],
                summary=item["summary"],
                category=item["category"],
                backend=backend,
                ref=ref,
                compatibility=item["compatibility"],
            )
        )
    return apps


def build_install_command(app: StoreApp) -> list[str]:
    validate_package_ref(app.backend, app.ref)
    if app.backend == "apt":
        return ["pkexec", "apt-get", "install", "-y", "--", app.ref]
    if app.backend == "flatpak":
        return ["flatpak", "install", "-y", "flathub", app.ref]
    return ["pkexec", "/usr/local/libexec/berry-script-runner", app.ref]


def install_app(app: StoreApp, dry_run: bool = False) -> bool:
    cmd = build_install_command(app)
    if dry_run:
        print(f"[berry-store] dry-run: {' '.join(cmd)}")
        return True
    res = subprocess.run(cmd, check=False)
    return res.returncode == 0

"""Unified, hardened installer & removal backends (APT, Flatpak, vetted scripts) for Berry Store."""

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
MODEL_PATH = Path("/proc/device-tree/model")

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


def detect_host_board_key() -> tuple[str, str]:
    """Return (board_key, display_name), e.g. ('pi4', 'Pi 4')."""
    raw = ""
    if MODEL_PATH.exists():
        raw = MODEL_PATH.read_text(encoding="utf-8", errors="ignore").strip("\x00\n ")
    low = raw.lower()
    if "pi 5" in low or "pi 500" in low:
        return ("pi5", "Pi 5")
    if "zero 2" in low:
        return ("zero2w", "Zero 2 W")
    if "pi 3" in low:
        return ("pi3", "Pi 3")
    return ("pi4", "Pi 4")


def validate_package_ref(backend: str, ref: str) -> None:
    if backend == "apt" and not _APT_PKG_RE.match(ref):
        raise ValueError(f"Invalid APT package name: {ref!r}")
    if backend == "flatpak" and not _FLATPAK_REF_RE.match(ref):
        raise ValueError(f"Invalid Flatpak app ID: {ref!r}")
    if backend == "script" and not _SCRIPT_ID_RE.match(ref):
        raise ValueError(f"Invalid vetted script ID: {ref!r}")
    if backend not in ("apt", "flatpak", "script"):
        raise ValueError(f"Unsupported backend: {backend!r}")


def load_catalog(path: Path | None = None) -> list[StoreApp]:
    target = path or (SYSTEM_CATALOG_PATH if SYSTEM_CATALOG_PATH.exists() else LOCAL_CATALOG_PATH)
    data: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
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


def query_installed_refs() -> set[str]:
    """Return set of installed APT package names and Flatpak application IDs."""
    installed: set[str] = set()
    try:
        res = subprocess.run(
            ["dpkg-query", "-W", "-f=${Package}\t${db:Status-Abbrev}\n"],
            capture_output=True,
            text=True,
            check=False,
            timeout=4,
        )
        for line in res.stdout.splitlines():
            parts = line.split("\t")
            if len(parts) == 2 and parts[1].startswith("ii"):
                installed.add(parts[0].strip())
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    try:
        res_fp = subprocess.run(
            ["flatpak", "list", "--app", "--columns=application"],
            capture_output=True,
            text=True,
            check=False,
            timeout=4,
        )
        for line in res_fp.stdout.splitlines():
            s = line.strip()
            if s:
                installed.add(s)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return installed


def build_install_command(app: StoreApp) -> list[str]:
    validate_package_ref(app.backend, app.ref)
    if app.backend == "apt":
        return [
            "pkexec",
            "env",
            "DEBIAN_FRONTEND=noninteractive",
            "apt-get",
            "install",
            "-y",
            "--",
            app.ref,
        ]
    if app.backend == "flatpak":
        return ["flatpak", "install", "-y", "--noninteractive", "flathub", app.ref]
    return ["pkexec", "/usr/local/libexec/berry-script-runner", app.ref]


def build_remove_command(app: StoreApp) -> list[str]:
    validate_package_ref(app.backend, app.ref)
    if app.backend == "apt":
        return [
            "pkexec",
            "env",
            "DEBIAN_FRONTEND=noninteractive",
            "apt-get",
            "remove",
            "-y",
            "--",
            app.ref,
        ]
    if app.backend == "flatpak":
        return ["flatpak", "uninstall", "-y", "--noninteractive", app.ref]
    raise ValueError("Script removals are not automated")


def install_app(app: StoreApp, dry_run: bool = False) -> tuple[bool, str]:
    cmd = build_install_command(app)
    if dry_run:
        return (True, f"dry-run: {' '.join(cmd)}")
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode == 0:
            return (True, f"Installed {app.name}")
        err = (res.stderr or res.stdout).strip().splitlines()
        msg = err[-1] if err else "Install cancelled or failed"
        return (False, f"{app.name}: {msg}")
    except FileNotFoundError as exc:
        return (False, str(exc))


def remove_app(app: StoreApp, dry_run: bool = False) -> tuple[bool, str]:
    cmd = build_remove_command(app)
    if dry_run:
        return (True, f"dry-run: {' '.join(cmd)}")
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode == 0:
            return (True, f"Removed {app.name}")
        err = (res.stderr or res.stdout).strip().splitlines()
        msg = err[-1] if err else "Removal cancelled or failed"
        return (False, f"{app.name}: {msg}")
    except FileNotFoundError as exc:
        return (False, str(exc))

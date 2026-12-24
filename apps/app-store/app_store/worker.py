"""Hardened APT + Flatpak (Flathub ARM64) background worker for Berry 1-Click App Store."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_APT_RE = re.compile(r"^[a-z0-9][a-z0-9+\-.]{1,63}$")
_FLATPAK_RE = re.compile(r"^[A-Za-z0-9_]+(\.[A-Za-z0-9_-]+){2,}$")


@dataclass(frozen=True)
class CatalogApp:
    id: str
    name: str
    summary: str
    category: str
    backend: str
    ref: str


def resolve_catalog_path() -> Path:
    candidates = (
        Path(__file__).resolve().parents[1] / "catalog" / "apps.json",
        Path("/etc/berry/repo/apps/app-store/catalog/apps.json"),
    )
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def validate_ref(backend: str, ref: str) -> None:
    if backend == "apt" and not _APT_RE.match(ref):
        raise ValueError(f"Invalid APT package ref: {ref!r}")
    if backend == "flatpak" and not _FLATPAK_RE.match(ref):
        raise ValueError(f"Invalid Flatpak ID: {ref!r}")
    if backend not in ("apt", "flatpak"):
        raise ValueError(f"Unsupported store backend (Snap forbidden): {backend!r}")


def load_catalog(path: Path | None = None) -> list[CatalogApp]:
    target = path or resolve_catalog_path()
    data: dict[str, Any] = json.loads(target.read_text(encoding="utf-8"))
    out: list[CatalogApp] = []
    for item in data.get("apps", []):
        validate_ref(item["backend"], item["ref"])
        out.append(
            CatalogApp(
                id=item["id"],
                name=item["name"],
                summary=item["summary"],
                category=item["category"],
                backend=item["backend"],
                ref=item["ref"],
            )
        )
    return out


def get_installed_refs() -> set[str]:
    installed: set[str] = set()
    try:
        out = subprocess.run(
            ["dpkg-query", "-W", "-f=${Package}\t${db:Status-Abbrev}\n"],
            capture_output=True,
            text=True,
            check=False,
            timeout=4,
        ).stdout
        for ln in out.splitlines():
            parts = ln.split("\t")
            if len(parts) == 2 and parts[1].startswith("ii"):
                installed.add(parts[0].strip())
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass

    try:
        fp = subprocess.run(
            ["flatpak", "list", "--app", "--columns=application"],
            capture_output=True,
            text=True,
            check=False,
            timeout=4,
        ).stdout
        for ln in fp.splitlines():
            if ln.strip():
                installed.add(ln.strip())
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return installed


def build_action_command(app: CatalogApp, action: str) -> list[str]:
    """Build safe argument vector for action in ('install', 'remove', 'update')."""
    validate_ref(app.backend, app.ref)
    if action not in ("install", "remove", "update"):
        raise ValueError(f"Invalid store action: {action}")

    if app.backend == "apt":
        if action in ("install", "update"):
            flag = ["--only-upgrade"] if action == "update" else []
            return ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "install", "-y", *flag, "--", app.ref]
        return ["pkexec", "env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "remove", "-y", "--", app.ref]

    # Flatpak (Flathub ARM64)
    if action == "install":
        return ["flatpak", "install", "-y", "--noninteractive", "flathub", app.ref]
    if action == "update":
        return ["flatpak", "update", "-y", "--noninteractive", app.ref]
    return ["flatpak", "uninstall", "-y", "--noninteractive", app.ref]


def run_package_action(app: CatalogApp, action: str) -> tuple[bool, str]:
    cmd = build_action_command(app, action)
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if res.returncode == 0:
            past = {"install": "Installed", "remove": "Removed", "update": "Updated"}[action]
            return (True, f"{past} {app.name}")
        lines = (res.stderr or res.stdout).strip().splitlines()
        reason = lines[-1] if lines else "Operation cancelled"
        return (False, f"{app.name}: {reason}")
    except FileNotFoundError as exc:
        return (False, str(exc))

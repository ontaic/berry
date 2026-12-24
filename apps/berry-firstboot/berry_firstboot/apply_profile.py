"""Apply a Berry persona profile (Beginner / Desktop / Maker) and reload the shell."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

SYSTEM_PROFILES_DIR = Path("/etc/berry/profiles")
LOCAL_PROFILES_DIR = Path(__file__).resolve().parents[3] / "os" / "profiles"
USER_BERRY_DIR = Path.home() / ".config" / "berry"
USER_WAYBAR_CFG = Path.home() / ".config" / "waybar" / "config.jsonc"


def _resolve_profiles_dir() -> Path:
    if SYSTEM_PROFILES_DIR.exists():
        return SYSTEM_PROFILES_DIR
    return LOCAL_PROFILES_DIR


def load_persona(persona_id: str) -> dict[str, Any]:
    if persona_id not in ("beginner", "desktop", "maker"):
        raise ValueError(f"Unknown Berry persona: {persona_id}")
    profile_path = _resolve_profiles_dir() / f"{persona_id}.json"
    if not profile_path.exists():
        raise FileNotFoundError(f"Missing persona profile: {profile_path}")
    return json.loads(profile_path.read_text(encoding="utf-8"))


def get_active_persona() -> str:
    marker = USER_BERRY_DIR / "persona"
    if marker.exists():
        val = marker.read_text(encoding="utf-8").strip()
        if val in ("beginner", "desktop", "maker"):
            return val
    return "desktop"


def _sync_waybar_height(panel_height: int) -> None:
    if not USER_WAYBAR_CFG.exists():
        return
    try:
        cfg = json.loads(USER_WAYBAR_CFG.read_text(encoding="utf-8"))
        cfg["height"] = int(panel_height)
        USER_WAYBAR_CFG.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
    except (OSError, ValueError):
        return


def _apply_live_desktop_settings(profile: dict[str, Any]) -> None:
    ui = profile.get("ui", {})
    panel_height = int(ui.get("panelHeight", 34))
    _sync_waybar_height(panel_height)

    animations = ui.get("animations", "auto")
    if animations == "off":
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "false"],
            check=False,
        )
    elif animations == "on":
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "true"],
            check=False,
        )

    # Reload Waybar cleanly if running
    subprocess.run(["pkill", "-SIGUSR2", "waybar"], check=False)


def apply_persona(persona_id: str, reload_shell: bool = True) -> dict[str, Any]:
    profile = load_persona(persona_id)
    USER_BERRY_DIR.mkdir(parents=True, exist_ok=True)
    (USER_BERRY_DIR / "persona").write_text(f"{persona_id}\n", encoding="utf-8")
    (USER_BERRY_DIR / "persona.json").write_text(
        json.dumps(profile, indent=2) + "\n",
        encoding="utf-8",
    )
    if reload_shell:
        try:
            _apply_live_desktop_settings(profile)
        except FileNotFoundError:
            pass
    return profile

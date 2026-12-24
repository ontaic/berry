"""Apply a Berry persona profile (Beginner / Desktop / Maker) and hot-swap the Waybar + Dock layout."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

SYSTEM_PROFILES_DIR = Path("/etc/berry/profiles")
LOCAL_PROFILES_DIR = Path(__file__).resolve().parents[3] / "os" / "profiles"

SYSTEM_WAYBAR_DIR = Path("/etc/berry/waybar")
LOCAL_WAYBAR_DIR = Path(__file__).resolve().parents[3] / "os" / "waybar"

USER_BERRY_DIR = Path.home() / ".config" / "berry"
USER_WAYBAR_DIR = Path.home() / ".config" / "waybar"


def _resolve_profiles_dir() -> Path:
    return SYSTEM_PROFILES_DIR if SYSTEM_PROFILES_DIR.exists() else LOCAL_PROFILES_DIR


def _resolve_waybar_dir() -> Path:
    return SYSTEM_WAYBAR_DIR if SYSTEM_WAYBAR_DIR.exists() else LOCAL_WAYBAR_DIR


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


def _swap_waybar_template(persona_id: str) -> Path:
    wb_src_dir = _resolve_waybar_dir()
    template_map = {
        "beginner": "config-beginner.jsonc",
        "desktop": "config.jsonc",
        "maker": "config-maker.jsonc",
    }
    src = wb_src_dir / template_map[persona_id]
    USER_WAYBAR_DIR.mkdir(parents=True, exist_ok=True)
    dst = USER_WAYBAR_DIR / "config.jsonc"
    if src.exists():
        shutil.copyfile(src, dst)
    style_src = wb_src_dir / "style.css"
    style_dst = USER_WAYBAR_DIR / "style.css"
    if style_src.exists() and not style_dst.exists():
        shutil.copyfile(style_src, style_dst)
    return dst


def _apply_live_desktop_settings(persona_id: str, profile: dict[str, Any]) -> None:
    cfg_path = _swap_waybar_template(persona_id)
    style_path = USER_WAYBAR_DIR / "style.css"

    animations = profile.get("ui", {}).get("animations", "auto")
    if animations == "off":
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "false"],
            check=False,
        )
    else:
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.interface", "enable-animations", "true"],
            check=False,
        )

    if os.environ.get("WAYLAND_DISPLAY"):
        subprocess.run(["pkill", "-x", "waybar"], check=False)
        time.sleep(0.15)
        subprocess.Popen(
            ["waybar", "-c", str(cfg_path), "-s", str(style_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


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
            _apply_live_desktop_settings(persona_id, profile)
        except OSError:
            pass
    return profile

#!/usr/bin/env python3
"""Live Theme, Accent, Panel Position, Density & Telemetry Module Customizer.

Updates `theme/tokens.css` (Single Source of Truth) and propagates the palette
and layout to Waybar, labwc, fuzzel, mako, and foot live without rebooting.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

PRESETS: dict[str, dict[str, str]] = {
    "dark": {
        "bg_canvas": "#0A0A0A",
        "bg_primary": "#121212",
        "bg_secondary": "#181818",
        "bg_elevated": "#222222",
        "border_subtle": "#262626",
        "border_active": "#525252",
        "text_primary": "#F1F1F1",
        "text_secondary": "#9A9A9A",
        "text_muted": "#555555",
    },
    "oled": {
        "bg_canvas": "#000000",
        "bg_primary": "#050505",
        "bg_secondary": "#0C0C0C",
        "bg_elevated": "#161616",
        "border_subtle": "#1F1F1F",
        "border_active": "#454545",
        "text_primary": "#FFFFFF",
        "text_secondary": "#A0A0A0",
        "text_muted": "#505050",
    },
    "light": {
        "bg_canvas": "#EAEAEA",
        "bg_primary": "#F7F7F7",
        "bg_secondary": "#EFEFEF",
        "bg_elevated": "#FFFFFF",
        "border_subtle": "#D4D4D4",
        "border_active": "#8A8A8A",
        "text_primary": "#141414",
        "text_secondary": "#525252",
        "text_muted": "#8A8A8A",
    },
}


def resolve_repo_root() -> Path:
    local = Path(__file__).resolve().parents[1]
    if (local / "theme" / "tokens.css").exists():
        return local
    etc_link = Path("/etc/berry/repo")
    if etc_link.exists():
        return etc_link.resolve()
    return local


def parse_current_tokens(tokens_path: Path) -> tuple[dict[str, str], dict[str, str]]:
    colors: dict[str, str] = dict(PRESETS["dark"])
    colors["accent_color"] = "#FF3600"
    colors["status_ok"] = "#22C55E"
    colors["status_warn"] = "#EAB308"
    colors["status_crit"] = "#EF4444"
    meta = {
        "preset": "dark",
        "panel_position": "top",
        "panel_height": "32",
    }
    if not tokens_path.exists():
        return (colors, meta)

    for line in tokens_path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("* @meta ") and "=" in s:
            k, v = s.replace("* @meta ", "", 1).split("=", 1)
            meta[k.strip()] = v.strip()
        elif s.startswith("@define-color "):
            parts = s.rstrip(";").split()
            if len(parts) == 3:
                colors[parts[1]] = parts[2]
    return (colors, meta)


def apply_customization(
    repo_root: Path | None = None,
    preset: str | None = None,
    accent: str | None = None,
    panel_pos: str | None = None,
    density: str | None = None,
    visible_modules: dict[str, bool] | None = None,
    reload_live: bool = True,
) -> None:
    root = repo_root or resolve_repo_root()
    tokens_path = root / "theme" / "tokens.css"
    colors, meta = parse_current_tokens(tokens_path)

    if preset in PRESETS:
        meta["preset"] = preset
        colors.update(PRESETS[preset])

    if accent and HEX_RE.match(accent):
        colors["accent_color"] = accent.upper()

    if panel_pos in ("top", "bottom"):
        meta["panel_position"] = panel_pos

    if density == "touch":
        meta["panel_height"] = "38"
    elif density == "compact":
        meta["panel_height"] = "30"
    elif density == "default":
        meta["panel_height"] = "32"

    # 1. Write Single Source of Truth theme/tokens.css
    lines = [
        "/* Berry OS — Single Source of Truth Design Tokens (GTK3 + GTK4 Compatible)",
        f" * @meta preset={meta['preset']}",
        f" * @meta panel_position={meta['panel_position']}",
        f" * @meta panel_height={meta['panel_height']}",
        " */",
        "",
    ]
    for key in (
        "bg_canvas",
        "bg_primary",
        "bg_secondary",
        "bg_elevated",
        "border_subtle",
        "border_active",
        "text_primary",
        "text_secondary",
        "text_muted",
        "accent_color",
        "status_ok",
        "status_warn",
        "status_crit",
    ):
        lines.append(f"@define-color {key} {colors[key]};")
    tokens_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Sync copy/link into config dirs so GTK3/GTK4 relative @import "tokens.css" always resolves
    for sub in ("waybar", "gtk-3.0", "gtk-4.0"):
        dst = root / "config" / sub / "tokens.css"
        if not dst.is_symlink():
            dst.write_text(tokens_path.read_text(encoding="utf-8"), encoding="utf-8")

    # 2. Update Waybar config.jsonc (position, height, modular telemetry toggles)
    wb_path = root / "config" / "waybar" / "config.jsonc"
    if wb_path.exists():
        wb = json.loads(wb_path.read_text(encoding="utf-8"))
        wb["position"] = meta["panel_position"]
        wb["height"] = int(meta["panel_height"])
        if visible_modules is not None:
            ordered = [
                ("cpu", "custom/cpu_temp"),
                ("ram", "custom/ram"),
                ("net", "custom/net"),
                ("bat", "custom/bat"),
                ("audio", "pulseaudio"),
                ("osk", "custom/osk"),
            ]
            mods_r = [m_id for key, m_id in ordered if visible_modules.get(key, True)]
            mods_r.extend(["clock", "custom/quick"])
            wb["modules-right"] = mods_r
        wb_path.write_text(json.dumps(wb, indent=2) + "\n", encoding="utf-8")

    # 3. Sync labwc/themerc
    themerc = root / "config" / "labwc" / "themerc"
    themerc.write_text(
        f"border.width: 1\npadding.width: 8\npadding.height: 6\nwindow.handle.width: 0\n"
        f"window.active.border.color: {colors['accent_color']}\n"
        f"window.inactive.border.color: {colors['border_subtle']}\n"
        f"window.active.title.bg: flat solid\n"
        f"window.active.title.bg.color: {colors['bg_secondary']}\n"
        f"window.active.label.text.color: {colors['text_primary']}\n"
        f"window.inactive.title.bg: flat solid\n"
        f"window.inactive.title.bg.color: {colors['bg_primary']}\n"
        f"window.inactive.label.text.color: {colors['text_muted']}\n"
        f"window.active.button.unpressed.image.color: {colors['text_secondary']}\n"
        f"window.active.button.hover.image.color: {colors['accent_color']}\n"
        f"window.inactive.button.unpressed.image.color: {colors['text_muted']}\n"
        f"menu.border.width: 1\nmenu.border.color: {colors['border_subtle']}\n"
        f"menu.items.bg: flat solid\nmenu.items.bg.color: {colors['bg_secondary']}\n"
        f"menu.items.text.color: {colors['text_primary']}\n"
        f"menu.items.active.bg: flat solid\nmenu.items.active.bg.color: {colors['bg_elevated']}\n"
        f"menu.items.active.text.color: {colors['accent_color']}\n"
        f"menu.separator.color: {colors['border_subtle']}\n",
        encoding="utf-8",
    )

    # 4. Sync fuzzel.ini & mako & foot.ini
    def _h(c: str) -> str:
        return c.lstrip("#").lower()

    (root / "config" / "fuzzel" / "fuzzel.ini").write_text(
        f"[main]\nfont=Inter:size=11\nprompt=\"> \"\nicons-enabled=yes\nicon-theme=Papirus-Dark\n"
        f"width=44\nhorizontal-pad=12\nvertical-pad=8\ninner-pad=4\nlines=10\n\n"
        f"[colors]\nbackground={_h(colors['bg_primary'])}ff\ntext={_h(colors['text_primary'])}ff\n"
        f"match={_h(colors['accent_color'])}ff\nselection={_h(colors['bg_elevated'])}ff\n"
        f"selection-text={_h(colors['text_primary'])}ff\nselection-match={_h(colors['accent_color'])}ff\n"
        f"border={_h(colors['accent_color'])}ff\n\n[border]\nwidth=1\nradius=2\n",
        encoding="utf-8",
    )

    (root / "config" / "mako" / "config").write_text(
        f"font=Inter 10.5\nbackground-color={colors['bg_secondary']}\ntext-color={colors['text_primary']}\n"
        f"border-color={colors['border_subtle']}\nborder-size=1\nborder-radius=2\npadding=8\nmargin=8\n"
        f"width=300\ndefault-timeout=4000\non-button-left=dismiss\n\n"
        f"[urgency=high]\nborder-color={colors['accent_color']}\ndefault-timeout=0\n",
        encoding="utf-8",
    )

    (root / "config" / "foot" / "foot.ini").write_text(
        f"font=JetBrains Mono:size=10.5\npad=6x6\ninitial-window-size-pixels=740x460\n\n"
        f"[cursor]\nstyle=block\ncolor={_h(colors['bg_primary'])} {_h(colors['accent_color'])}\n\n"
        f"[colors]\nalpha=1.0\nbackground={_h(colors['bg_primary'])}\nforeground={_h(colors['text_primary'])}\n"
        f"regular0=181818\nregular1=ef4444\nregular2=22c55e\nregular3=eab308\n"
        f"regular4=38bdf8\nregular5={_h(colors['accent_color'])}\nregular6=14b8a6\nregular7=d4d4d4\n"
        f"bright0=555555\nbright1=f87171\nbright2=4ade80\nbright3=facc15\n"
        f"bright4=7dd3fc\nbright5=ff5c33\nbright6=2dd4bf\nbright7=ffffff\n",
        encoding="utf-8",
    )

    if reload_live and os.environ.get("WAYLAND_DISPLAY"):
        gscheme = "prefer-light" if meta["preset"] == "light" else "prefer-dark"
        subprocess.run(["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", gscheme], check=False)
        subprocess.run(["labwc", "--reconfigure"], check=False)
        subprocess.run(["makoctl", "reload"], check=False)
        subprocess.run(["pkill", "-x", "waybar"], check=False)
        time.sleep(0.15)
        subprocess.Popen(
            ["waybar", "-c", str(wb_path), "-s", str(root / "config" / "waybar" / "style.css")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply Berry theme/panel settings live")
    parser.add_argument("--preset", choices=("dark", "oled", "light"), default=None)
    parser.add_argument("--accent", default=None, help="Hex color like #FF3600")
    parser.add_argument("--position", choices=("top", "bottom"), default=None)
    parser.add_argument("--density", choices=("compact", "default", "touch"), default=None)
    parser.add_argument("--no-reload", action="store_true")
    args = parser.parse_args()
    apply_customization(
        preset=args.preset,
        accent=args.accent,
        panel_pos=args.position,
        density=args.density,
        reload_live=not args.no_reload,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

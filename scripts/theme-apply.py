#!/usr/bin/env python3
"""Live Theme & Accent Switcher for Berry Desktop (`berry-customize`).

Updates `theme/tokens.css` (Single Source of Truth), syncs `tokens.css` into
Waybar, Wofi, nwg-panel, GTK3, and GTK4, updates labwc/mako/foot, and reloads live.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

HEX_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")

PRESETS: dict[str, dict[str, str]] = {
    "dark": {
        "bg_desktop": "#0F1115",
        "bg_window": "#14161A",
        "bg_panel": "#1B1E24",
        "bg_elevated": "#232730",
        "bg_active": "#2C323E",
        "border_subtle": "#2A2F3A",
        "border_focus": "#4C566A",
        "text_primary": "#F1F3F5",
        "text_secondary": "#9AA4B2",
        "text_disabled": "#565E6D",
    },
    "oled": {
        "bg_desktop": "#000000",
        "bg_window": "#08090C",
        "bg_panel": "#101217",
        "bg_elevated": "#181B22",
        "bg_active": "#222630",
        "border_subtle": "#222630",
        "border_focus": "#434C5E",
        "text_primary": "#F8FAFC",
        "text_secondary": "#94A3B8",
        "text_disabled": "#475569",
    },
    "light": {
        "bg_desktop": "#E5E9F0",
        "bg_window": "#F8FAFC",
        "bg_panel": "#EEF2F6",
        "bg_elevated": "#FFFFFF",
        "bg_active": "#E2E8F0",
        "border_subtle": "#CBD5E1",
        "border_focus": "#64748B",
        "text_primary": "#0F172A",
        "text_secondary": "#475569",
        "text_disabled": "#94A3B8",
    },
}

ACCENTS: tuple[tuple[str, str, str], ...] = (
    ("Blue (Default)", "#3B82F6", "#2563EB"),
    ("Emerald", "#10B981", "#059669"),
    ("Indigo", "#6366F1", "#4F46E5"),
    ("Amber", "#F59E0B", "#D97706"),
    ("Crimson", "#EF4444", "#DC2626"),
)


def resolve_repo() -> Path:
    local = Path(__file__).resolve().parents[1]
    if (local / "theme" / "tokens.css").exists():
        return local
    etc_repo = Path("/etc/berry/repo")
    if etc_repo.exists():
        return etc_repo.resolve()
    return local


def read_tokens(tokens_path: Path) -> dict[str, str]:
    vals = dict(PRESETS["dark"])
    vals.update(
        {
            "accent": "#3B82F6",
            "accent_hover": "#2563EB",
            "status_ok": "#22C55E",
            "status_warn": "#EAB308",
            "status_err": "#EF4444",
        }
    )
    if tokens_path.exists():
        for line in tokens_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s.startswith("@define-color "):
                parts = s.rstrip(";").split()
                if len(parts) == 3:
                    vals[parts[1]] = parts[2]
    return vals


def apply_tokens(
    repo: Path | None = None,
    preset: str | None = None,
    accent: str | None = None,
    accent_hover: str | None = None,
    reload_live: bool = True,
) -> None:
    root = repo or resolve_repo()
    t_path = root / "theme" / "tokens.css"
    vals = read_tokens(t_path)

    if preset in PRESETS:
        vals.update(PRESETS[preset])
    if accent and HEX_RE.match(accent):
        vals["accent"] = accent.upper()
        vals["accent_hover"] = (accent_hover or accent).upper()

    ordered_keys = (
        "bg_desktop",
        "bg_window",
        "bg_panel",
        "bg_elevated",
        "bg_active",
        "border_subtle",
        "border_focus",
        "text_primary",
        "text_secondary",
        "text_disabled",
        "accent",
        "accent_hover",
        "status_ok",
        "status_warn",
        "status_err",
    )
    content = "/* Single Source of Truth Design Tokens (GTK3 & GTK4 Compatible) */\n" + "\n".join(
        f"@define-color {k} {vals[k]};" for k in ordered_keys
    ) + "\n"
    t_path.write_text(content, encoding="utf-8")

    # Sync tokens.css next to every GTK3/GTK4 stylesheet that @imports "tokens.css"
    for sub in ("waybar", "wofi", "nwg-panel", "gtk-3.0", "gtk-4.0"):
        dst = root / "config" / sub / "tokens.css"
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.is_symlink():
            dst.write_text(content, encoding="utf-8")

    # Sync labwc/themerc
    (root / "config" / "labwc" / "themerc").write_text(
        f"border.width: 1\npadding.width: 10\npadding.height: 7\nwindow.handle.width: 0\nosd.border.width: 1\n"
        f"window.active.border.color: {vals['border_focus']}\n"
        f"window.inactive.border.color: {vals['border_subtle']}\n"
        f"window.active.title.bg: flat solid\nwindow.active.title.bg.color: {vals['bg_panel']}\n"
        f"window.active.label.text.color: {vals['text_primary']}\n"
        f"window.inactive.title.bg: flat solid\nwindow.inactive.title.bg.color: {vals['bg_window']}\n"
        f"window.inactive.label.text.color: {vals['text_disabled']}\n"
        f"window.active.button.unpressed.image.color: {vals['text_secondary']}\n"
        f"window.active.button.hover.image.color: {vals['text_primary']}\n"
        f"window.button.hover.bg.color: {vals['bg_elevated']}\n"
        f"window.inactive.button.unpressed.image.color: {vals['text_disabled']}\n"
        f"window.active.button.close.unpressed.image.color: {vals['text_secondary']}\n"
        f"window.active.button.close.hover.image.color: #FFFFFF\n"
        f"window.active.button.close.hover.bg.color: {vals['status_err']}\n"
        f"window.active.button.close.pressed.image.color: #FFFFFF\n"
        f"menu.border.width: 1\nmenu.border.color: {vals['border_subtle']}\n"
        f"menu.items.bg: flat solid\nmenu.items.bg.color: {vals['bg_panel']}\n"
        f"menu.items.text.color: {vals['text_primary']}\n"
        f"menu.items.active.bg: flat solid\nmenu.items.active.bg.color: {vals['bg_active']}\n"
        f"menu.items.active.text.color: {vals['accent']}\n"
        f"menu.separator.color: {vals['border_subtle']}\n",
        encoding="utf-8",
    )

    # Sync mako/config
    (root / "config" / "mako" / "config").write_text(
        f"font=Inter 10\nanchor=bottom-right\nouter-margin=0,12,52,0\nmargin=8\n"
        f"width=320\npadding=12\nbackground-color={vals['bg_panel']}\n"
        f"text-color={vals['text_primary']}\nborder-color={vals['border_subtle']}\n"
        f"border-size=1\nborder-radius=4\ndefault-timeout=5000\n"
        f"on-button-left=invoke-default-action\non-button-right=dismiss\n\n"
        f"[urgency=high]\nborder-size=2\nborder-color={vals['status_err']}\ndefault-timeout=0\n\n"
        f"[urgency=critical]\nborder-size=2\nborder-color={vals['status_err']}\ndefault-timeout=0\n",
        encoding="utf-8",
    )

    if reload_live and os.environ.get("WAYLAND_DISPLAY"):
        is_light = preset == "light"
        subprocess.run(
            ["gsettings", "set", "org.gnome.desktop.interface", "color-scheme", "prefer-light" if is_light else "prefer-dark"],
            check=False,
        )
        subprocess.run(["labwc", "--reconfigure"], check=False)
        subprocess.run(["makoctl", "reload"], check=False)
        subprocess.run(["pkill", "-SIGUSR2", "waybar"], check=False)


def _run_gui() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk

    class CustomizeWin(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Customize Theme & Accent")
            self.set_default_size(460, 250)
            self.set_resizable(False)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            box.append(Gtk.Label(label="Theme Mode", xalign=0))
            p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, homogeneous=True)
            for pid, label in (("dark", "Slate Dark"), ("oled", "OLED Black"), ("light", "Clean Light")):
                b = Gtk.Button(label=label)
                b.connect("clicked", lambda _b, p=pid: apply_tokens(preset=p))
                p_row.append(b)
            box.append(p_row)

            box.append(Gtk.Label(label="Accent Color", xalign=0))
            a_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, homogeneous=True)
            for label, hx, hov in ACCENTS:
                ab = Gtk.Button(label=label.split()[0])
                ab.connect("clicked", lambda _b, c=hx, h=hov: apply_tokens(accent=c, accent_hover=h))
                a_row.append(ab)
            box.append(a_row)

            self.set_child(box)

    class CustomizeApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.customize")

        def do_activate(self) -> None:
            CustomizeWin(self).present()

    return CustomizeApp().run([])


def main() -> int:
    parser = argparse.ArgumentParser(description="Berry Live Theme & Accent Switcher")
    parser.add_argument("--preset", choices=("dark", "oled", "light"), default=None)
    parser.add_argument("--accent", default=None)
    parser.add_argument("--sync-only", action="store_true")
    args = parser.parse_args()

    if args.sync_only or args.preset or args.accent:
        apply_tokens(preset=args.preset, accent=args.accent, reload_live=not args.sync_only)
        return 0

    try:
        return _run_gui()
    except ImportError as exc:
        print(f"GTK4 unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Verification suite for Raspberry Pi OS — Windows-Familiar Modern Redesign."""

from __future__ import annotations

import configparser
import importlib.util
import json
import pathlib
import py_compile
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _load_theme_applier():
    spec = importlib.util.spec_from_file_location("theme_apply", ROOT / "scripts/theme-apply.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestWindowsFamiliarRedesign(unittest.TestCase):
    def test_golden_rule_no_custom_app_rewrites_and_no_x11_bloat(self) -> None:
        self.assertFalse((ROOT / "apps").exists(), "Golden Rule violated: custom apps/ rewrites must not exist!")

        inst = (ROOT / "install.sh").read_text(encoding="utf-8")
        for forbidden_x11 in ("picom", "polybar", "rofi-x11", "feh", "xrandr", "nitrogen"):
            self.assertNotIn(forbidden_x11, inst)

        required_pkgs = (
            "labwc",
            "waybar",
            "wofi",
            "mako-notifier",
            "pcmanfm",
            "network-manager-gnome",
            "blueman",
            "pavucontrol",
            "gnome-software",
            "gnome-software-plugin-flatpak",
            "flatpak",
            "papirus-icon-theme",
            "fonts-inter",
            "fonts-jetbrains-mono",
            "wlr-randr",
            "squeekboard",
            "swaybg",
            "swaylock",
        )
        for pkg in required_pkgs:
            self.assertIn(pkg, inst, f"Missing required package {pkg} in install.sh")

        # Permanent Wi-Fi power-saving fix
        self.assertIn("/etc/NetworkManager/conf.d/wifi-powersave-off.conf", inst)
        self.assertIn("wifi.powersave = 2", inst)

    def test_exact_design_tokens_and_matte_wallpaper(self) -> None:
        tokens = (ROOT / "theme/tokens.css").read_text(encoding="utf-8")
        expected = {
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
            "accent": "#3B82F6",
            "accent_hover": "#2563EB",
            "status_ok": "#22C55E",
            "status_warn": "#EAB308",
            "status_err": "#EF4444",
        }
        for name, hex_val in expected.items():
            self.assertIn(f"@define-color {name} {hex_val};", tokens)

        wp = Image.open(ROOT / "theme/wallpaper.png").convert("RGB")
        palette = wp.getcolors(maxcolors=8)
        self.assertEqual(palette, [(1920 * 1080, (15, 17, 21))])

    def test_40px_bottom_waybar_and_gtk3_css_safety(self) -> None:
        wb = json.loads((ROOT / "config/waybar/config.jsonc").read_text(encoding="utf-8"))
        self.assertEqual(wb["position"], "bottom")
        self.assertEqual(wb["height"], 40)
        self.assertEqual(wb["wlr/taskbar"]["on-click"], "minimize-raise")
        self.assertEqual(wb["pulseaudio"]["on-click"], "pavucontrol")
        for mod in (
            "custom/start",
            "custom/ql_files",
            "custom/ql_browser",
            "custom/ql_store",
            "custom/ql_term",
            "custom/ql_settings",
            "wlr/taskbar",
        ):
            self.assertIn(mod, wb["modules-left"])
        for mod in ("tray", "pulseaudio", "custom/health", "custom/osk", "clock", "custom/showdesktop"):
            self.assertIn(mod, wb["modules-right"])

        forbidden_gtk3 = (
            "font-feature-settings",
            "font-variant-numeric",
            "backdrop-filter",
            "outline-offset",
            ":root",
            "var(--",
            "linear-gradient",
            "radial-gradient",
            "0ms",
        )
        for css_rel in (
            "config/waybar/style.css",
            "config/wofi/style.css",
            "config/nwg-panel/menu-start.css",
            "config/gtk-3.0/gtk.css",
        ):
            css = (ROOT / css_rel).read_text(encoding="utf-8")
            self.assertIn('@import "tokens.css";', css)
            self.assertIn("box-shadow: none;", css)
            self.assertIn("background-image: none;", css)
            for bad in forbidden_gtk3:
                self.assertNotIn(bad, css, f"GTK3-crashing property {bad!r} in {css_rel}")
            for rad in [int(x) for x in re.findall(r"border-radius:\s*(\d+)px", css)]:
                self.assertLessEqual(rad, 4)

    def test_labwc_windows_chrome_and_mandatory_keybinds(self) -> None:
        rc = ET.parse(ROOT / "config/labwc/rc.xml").getroot()
        ET.parse(ROOT / "config/labwc/menu.xml")

        layout = rc.findtext("./theme/titlebar/layout")
        self.assertEqual(layout, "icon:iconify,max,close")

        keybinds = {kb.attrib["key"]: kb for kb in rc.findall("./keyboard/keybind")}
        for required_key in (
            "Super_L",
            "A-Tab",
            "A-S-Tab",
            "W-Left",
            "W-Right",
            "W-Up",
            "W-Down",
            "W-d",
            "W-e",
            "W-l",
            "C-A-t",
            "A-F4",
            "Print",
        ):
            self.assertIn(required_key, keybinds, f"Missing mandatory keybind {required_key}")
        self.assertEqual(keybinds["Super_L"].attrib.get("onRelease"), "yes")

        themerc = (ROOT / "config/labwc/themerc").read_text(encoding="utf-8")
        self.assertIn("window.active.button.close.hover.bg.color: #EF4444", themerc)

    def test_start_menu_mako_health_and_theme_switcher(self) -> None:
        wofi_cfg = (ROOT / "config/wofi/config").read_text(encoding="utf-8")
        self.assertIn("location=bottom_left", wofi_cfg)
        self.assertIn("width=540", wofi_cfg)
        self.assertIn("height=480", wofi_cfg)
        self.assertIn("image_size=24", wofi_cfg)

        mako_cfg = (ROOT / "config/mako/config").read_text(encoding="utf-8")
        self.assertIn("anchor=bottom-right", mako_cfg)
        self.assertIn("outer-margin=0,12,52,0", mako_cfg)
        self.assertIn("default-timeout=5000", mako_cfg)

        # Verify hw-health JSON output
        out = subprocess.check_output([sys.executable, str(ROOT / "scripts/hw-health.py")], text=True).strip()
        self.assertIn("text", json.loads(out))

        # Verify live theme customizer round-trip
        applier = _load_theme_applier()
        try:
            applier.apply_tokens(ROOT, preset="oled", accent="#10B981", reload_live=False)
            self.assertIn("#000000", (ROOT / "theme/tokens.css").read_text(encoding="utf-8"))
        finally:
            applier.apply_tokens(ROOT, preset="dark", accent="#3B82F6", accent_hover="#2563EB", reload_live=False)

        for pf in ROOT.rglob("*.py"):
            py_compile.compile(str(pf), doraise=True)
        for df in (ROOT / "scripts/applications").glob("*.desktop"):
            cp = configparser.ConfigParser(interpolation=None)
            cp.read(df, encoding="utf-8")
            self.assertIn("Desktop Entry", cp)


if __name__ == "__main__":
    unittest.main()

"""Verification suite across all 6 phases of Berry OS (GTK3 Waybar CSS, labwc 0.8 XML, tokens, apps)."""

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
sys.path.insert(0, str(ROOT / "apps/control-center"))
sys.path.insert(0, str(ROOT / "apps/app-store"))

from app_store.worker import (  # noqa: E402
    build_action_command,
    load_catalog,
    validate_ref,
)
from control_center.backends import (  # noqa: E402
    GPIO_40_HEADER,
    set_fan_temp,
    set_pi_toggle,
    start_wifi_hotspot,
    validate_static_ip,
)


def _load_theme_applier():
    spec = importlib.util.spec_from_file_location("theme_apply", ROOT / "scripts/theme-apply.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestBerryModularPhases(unittest.TestCase):
    def test_phase1_structure_and_tokens_single_source_of_truth(self) -> None:
        required = [
            "theme/tokens.css",
            "theme/wallpaper.png",
            "install.sh",
            "config/labwc/rc.xml",
            "config/labwc/themerc",
            "config/labwc/autostart",
            "config/waybar/config.jsonc",
            "config/waybar/style.css",
            "config/fuzzel/fuzzel.ini",
            "config/mako/config",
            "config/foot/foot.ini",
            "config/gtk-3.0/gtk.css",
            "config/gtk-4.0/gtk.css",
            "apps/control-center/pyproject.toml",
            "apps/app-store/pyproject.toml",
        ]
        for rel in required:
            self.assertTrue((ROOT / rel).exists(), f"Missing mandatory file: {rel}")

        tokens = (ROOT / "theme/tokens.css").read_text(encoding="utf-8")
        for color_var in (
            "@define-color bg_canvas #0A0A0A;",
            "@define-color bg_primary #121212;",
            "@define-color bg_secondary #181818;",
            "@define-color bg_elevated #222222;",
            "@define-color border_subtle #262626;",
            "@define-color accent_color #FF3600;",
        ):
            self.assertIn(color_var, tokens)

        # No X11 or Snap bloat in install.sh
        inst = (ROOT / "install.sh").read_text(encoding="utf-8")
        for banned in ("polybar", "picom", "rofi", "feh", "snapd"):
            self.assertNotIn(banned, inst)

    def test_phase2_labwc_0_8_xml_schema_validity(self) -> None:
        rc = ET.parse(ROOT / "config/labwc/rc.xml").getroot()
        ET.parse(ROOT / "config/labwc/menu.xml")

        # Ensure <desktops> has no invalid number= attribute
        desktops = rc.find("desktops")
        self.assertIsNotNone(desktops)
        self.assertEqual(desktops.attrib, {})  # type: ignore[union-attr]

        # Ensure <snapping><range> uses inner/outer attributes
        snap_range = rc.find("./snapping/range")
        self.assertIsNotNone(snap_range)
        self.assertIn("inner", snap_range.attrib)  # type: ignore[union-attr]
        self.assertIn("outer", snap_range.attrib)  # type: ignore[union-attr]

        # Ensure every SnapToRegion references an existing <region name="...">
        defined_regions = {r.attrib["name"] for r in rc.findall("./regions/region")}
        for act in rc.findall(".//action[@name='SnapToRegion']"):
            self.assertIn(act.attrib["region"], defined_regions)

    def test_phase3_waybar_gtk3_css_safety_and_telemetry(self) -> None:
        """Prevent GTK3 CSS crash: forbid GTK4/web-only CSS properties in Waybar & GTK3 CSS."""
        forbidden_gtk3 = (
            "font-feature-settings",
            "font-variant-numeric",
            "backdrop-filter",
            "outline-offset",
            "-gtk-icon-shadow",
            ":root",
            "var(--",
            "linear-gradient",
            "radial-gradient",
            "0ms",
        )
        for css_rel in ("config/waybar/style.css", "config/gtk-3.0/gtk.css"):
            css = (ROOT / css_rel).read_text(encoding="utf-8")
            self.assertIn('@import "tokens.css";', css)
            for bad in forbidden_gtk3:
                self.assertNotIn(bad, css, f"GTK3-breaking syntax {bad!r} found in {css_rel}!")

        wb = json.loads((ROOT / "config/waybar/config.jsonc").read_text(encoding="utf-8"))
        self.assertEqual(wb["height"], 32)
        self.assertEqual(wb["position"], "top")

        for flag in ("--cpu-temp", "--ram", "--net", "--bat"):
            out = subprocess.check_output([sys.executable, str(ROOT / "scripts/telemetry.py"), flag], text=True).strip()
            self.assertIn("text", json.loads(out))

    def test_phase4_anti_slop_geometry_and_live_theme_sync(self) -> None:
        for css_rel in ("config/waybar/style.css", "config/gtk-3.0/gtk.css", "config/gtk-4.0/gtk.css"):
            css = (ROOT / css_rel).read_text(encoding="utf-8")
            self.assertIn("box-shadow: none;", css)
            self.assertIn("background-image: none;", css)
            for rad in [int(x) for x in re.findall(r"border-radius:\s*(\d+)px", css)]:
                self.assertLessEqual(rad, 4)

        wp = Image.open(ROOT / "theme/wallpaper.png").convert("RGB")
        palette = wp.getcolors(maxcolors=16)
        self.assertIsNotNone(palette)
        self.assertEqual({rgb for _cnt, rgb in palette}, {(10, 10, 10), (22, 22, 22)})  # type: ignore[union-attr]

        # Test live theme switching round-trip (OLED + Blue + Bottom -> restore Dark + #FF3600 + Top)
        applier = _load_theme_applier()
        try:
            applier.apply_customization(root := ROOT, preset="oled", accent="#2563EB", panel_pos="bottom", density="touch", reload_live=False)
            self.assertIn("#000000", (root / "theme/tokens.css").read_text(encoding="utf-8"))
            self.assertIn("#2563EB", (root / "config/labwc/themerc").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((root / "config/waybar/config.jsonc").read_text(encoding="utf-8"))["position"], "bottom")
        finally:
            applier.apply_customization(
                ROOT,
                preset="dark",
                accent="#FF3600",
                panel_pos="top",
                density="default",
                visible_modules={k: True for k in ("cpu", "ram", "net", "bat", "audio", "osk")},
                reload_live=False,
            )

    def test_phase5_control_center_backends_and_security(self) -> None:
        self.assertEqual(len(GPIO_40_HEADER), 40)
        self.assertTrue(validate_static_ip("192.168.1.50/24", "192.168.1.1", "1.1.1.1")[0])
        self.assertFalse(validate_static_ip("192.168.1.50", "192.168.1.1", "1.1.1.1")[0])
        self.assertFalse(start_wifi_hotspot("Pi", "short")[0])

        with self.assertRaises(ValueError):
            set_pi_toggle("ssh; reboot", True)
        with self.assertRaises(ValueError):
            set_fan_temp(99)

    def test_phase6_app_store_catalog_and_worker(self) -> None:
        apps = load_catalog()
        self.assertEqual(len(apps), 17)
        cats = {a.category for a in apps}
        self.assertEqual(cats, {"browsers", "dev", "media", "office", "system"})

        for app in apps:
            for act in ("install", "update", "remove"):
                cmd = build_action_command(app, act)
                self.assertIsInstance(cmd, list)

        with self.assertRaises(ValueError):
            validate_ref("snap", "firefox")
        with self.assertRaises(ValueError):
            validate_ref("apt", "vlc; rm -rf /")

    def test_all_python_svg_xml_and_desktop_files_compile(self) -> None:
        for pf in ROOT.rglob("*.py"):
            py_compile.compile(str(pf), doraise=True)
        for xf in list(ROOT.rglob("*.xml")) + list(ROOT.rglob("*.policy")) + list(ROOT.rglob("*.svg")):
            ET.parse(xf)
        for df in (ROOT / "scripts/applications").glob("*.desktop"):
            cp = configparser.ConfigParser(interpolation=None)
            cp.read(df, encoding="utf-8")
            icon = cp["Desktop Entry"]["Icon"]
            self.assertTrue((ROOT / "scripts/icons" / f"{icon}.svg").exists())


if __name__ == "__main__":
    unittest.main()

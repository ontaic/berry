"""Comprehensive verification & regression test suite for Berry by Ontaic v0.2."""

from __future__ import annotations

import ast
import configparser
import importlib.util
import json
import pathlib
import py_compile
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/berry-settings"))
sys.path.insert(0, str(ROOT / "apps/berry-firstboot"))
sys.path.insert(0, str(ROOT / "apps/berry-store"))

from berry_firstboot.apply_profile import load_persona  # noqa: E402
from berry_settings import hardware as hw_mod  # noqa: E402
from berry_settings.gpio import HEADER_40_PIN  # noqa: E402
from berry_settings.hardware import (  # noqa: E402
    detect_board_key,
    read_kiosk_url,
    save_kiosk_url,
    set_interface,
    update_labwc_input,
)
from berry_store.backends import (  # noqa: E402
    build_install_command,
    build_remove_command,
    load_catalog,
    validate_package_ref,
)

# Widgets introduced in libadwaita 1.4/1.5 that DO NOT exist on Debian 12 Bookworm (libadwaita 1.2)
FORBIDDEN_ADW_1_4_SYMBOLS = frozenset(
    {
        "NavigationSplitView",
        "NavigationView",
        "NavigationPage",
        "ToolbarView",
        "SwitchRow",
        "SpinRow",
        "AlertDialog",
        "OverlaySplitView",
    }
)


def _load_autoscale_module():
    spec = importlib.util.spec_from_file_location(
        "berry_autoscale", ROOT / "os/services/berry-autoscale.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestBerryV02(unittest.TestCase):
    def test_all_json_and_waybar_jsonc_valid(self) -> None:
        files = list(ROOT.rglob("*.json")) + list(ROOT.rglob("*.jsonc"))
        self.assertGreaterEqual(len(files), 9)
        for path in files:
            with self.subTest(file=str(path)):
                json.loads(path.read_text(encoding="utf-8"))

    def test_all_xml_polkit_and_svg_files_valid(self) -> None:
        xml_files = (
            list(ROOT.rglob("*.xml"))
            + list(ROOT.rglob("*.policy"))
            + list(ROOT.rglob("*.svg"))
        )
        self.assertGreaterEqual(len(xml_files), 7)
        for path in xml_files:
            with self.subTest(file=str(path)):
                ET.parse(path)

    def test_desktop_entries_and_icons_exist(self) -> None:
        desktop_files = list((ROOT / "os/applications").glob("*.desktop"))
        self.assertEqual(len(desktop_files), 4)
        for df in desktop_files:
            cp = configparser.ConfigParser(interpolation=None)
            cp.read(df, encoding="utf-8")
            self.assertIn("Desktop Entry", cp)
            entry = cp["Desktop Entry"]
            self.assertTrue(entry.get("Name"))
            self.assertTrue(entry.get("Exec"))
            icon_name = entry.get("Icon", "")
            self.assertTrue((ROOT / "os/icons" / f"{icon_name}.svg").exists(), f"Missing icon {icon_name}.svg")

    def test_wallpaper_and_plymouth_assets_exist(self) -> None:
        wp = ROOT / "os/wallpaper/berry-wallpaper.png"
        pm = ROOT / "os/plymouth/berry/berry-mark.png"
        self.assertTrue(wp.exists() and wp.stat().st_size > 10_000)
        self.assertTrue(pm.exists() and pm.stat().st_size > 500)

    def test_all_python_files_compile(self) -> None:
        py_files = list(ROOT.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 12)
        for path in py_files:
            with self.subTest(file=str(path)):
                py_compile.compile(str(path), doraise=True)

    def test_bookworm_libadwaita_1_2_ast_compatibility(self) -> None:
        """Guarantee no Adw 1.4+ widgets are referenced anywhere in apps/."""
        for path in (ROOT / "apps").rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                    if node.value.id == "Adw":
                        self.assertNotIn(
                            node.attr,
                            FORBIDDEN_ADW_1_4_SYMBOLS,
                            f"{path} uses Adw.{node.attr} which crashes on Debian Bookworm libadwaita 1.2!",
                        )

    def test_gpio_40_pin_header_and_css_classes(self) -> None:
        self.assertEqual(len(HEADER_40_PIN), 40)
        self.assertEqual([p.physical for p in HEADER_40_PIN], list(range(1, 41)))
        css_text = (ROOT / "os/theme/gtk4/berry-dark.css").read_text(encoding="utf-8")
        for pin in HEADER_40_PIN:
            self.assertIn(f".{pin.css_class}", css_text)
            self.assertTrue(pin.notes)

    def test_hardware_allowlist_and_board_detection(self) -> None:
        self.assertEqual(detect_board_key("Raspberry Pi 5 Model B Rev 1.0"), "pi5")
        self.assertEqual(detect_board_key("Raspberry Pi 4 Model B Rev 1.5"), "pi4")
        self.assertEqual(detect_board_key("Raspberry Pi 3 Model B Plus"), "pi3")
        self.assertEqual(detect_board_key("Raspberry Pi Zero 2 W Rev 1.0"), "zero2w")
        with self.assertRaises(ValueError):
            set_interface("ssh; rm -rf /", True)

    def test_autoscale_and_persistent_display_overrides(self) -> None:
        mod = _load_autoscale_module()
        self.assertEqual(mod.compute_scale(1024, 600, 154, 90), 1.25)
        self.assertEqual(mod.compute_scale(1920, 1080, 527, 296), 1.0)
        self.assertEqual(mod.compute_scale(3840, 2160, 600, 340), 2.0)

        with tempfile.TemporaryDirectory() as tmp:
            cfg = pathlib.Path(tmp) / "displays.json"
            mod.save_output_override("HDMI-A-1", 1.25, "180", path=cfg)
            loaded = mod.load_saved_overrides(cfg)
            self.assertEqual(loaded["HDMI-A-1"]["scale"], 1.25)
            self.assertEqual(loaded["HDMI-A-1"]["transform"], "180")
            with self.assertRaises(ValueError):
                mod.save_output_override("HDMI-A-1", 9.0, "normal", path=cfg)
            with self.assertRaises(ValueError):
                mod.save_output_override("HDMI-A-1", 1.0, "diagonal", path=cfg)

    def test_kiosk_url_validation_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            orig = hw_mod.USER_AUTOSTART_SH
            try:
                hw_mod.USER_AUTOSTART_SH = pathlib.Path(tmp) / "user-autostart.sh"
                ok, _ = save_kiosk_url("https://homeassistant.local:8123/lovelace")
                self.assertTrue(ok)
                self.assertEqual(read_kiosk_url(), "https://homeassistant.local:8123/lovelace")

                # Reject command injection attempts
                bad_ok, _ = save_kiosk_url("https://evil.test'; rm -rf /")
                self.assertFalse(bad_ok)

                # Clear kiosk
                clr_ok, _ = save_kiosk_url("")
                self.assertTrue(clr_ok)
                self.assertEqual(read_kiosk_url(), "")
            finally:
                hw_mod.USER_AUTOSTART_SH = orig

    def test_labwc_rc_xml_input_mutation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            rc_copy = pathlib.Path(tmp) / "rc.xml"
            shutil.copyfile(ROOT / "os/labwc/rc.xml", rc_copy)
            update_labwc_input(natural_scroll=True, accel_speed=0.35, path=rc_copy)
            tree = ET.parse(rc_copy)
            ns = tree.find("./libinput/device/naturalScroll")
            ac = tree.find("./libinput/device/accelSpeed")
            self.assertIsNotNone(ns)
            self.assertIsNotNone(ac)
            self.assertEqual(ns.text, "yes")  # type: ignore[union-attr]
            self.assertEqual(ac.text, "0.35")  # type: ignore[union-attr]

    def test_persona_profiles_and_16_app_store_catalog(self) -> None:
        for pid in ("beginner", "desktop", "maker"):
            profile = load_persona(pid)
            self.assertEqual(profile["id"], pid)
        with self.assertRaises(ValueError):
            load_persona("../etc/passwd")

        apps = load_catalog()
        self.assertEqual(len(apps), 16)
        for app in apps:
            self.assertIsInstance(build_install_command(app), list)
            self.assertIsInstance(build_remove_command(app), list)

        with self.assertRaises(ValueError):
            validate_package_ref("apt", "vim; cat /etc/shadow")
        with self.assertRaises(ValueError):
            validate_package_ref("flatpak", "--evil-flag")
        with self.assertRaises(ValueError):
            validate_package_ref("script", "../escape")


if __name__ == "__main__":
    unittest.main()

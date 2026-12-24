"""Comprehensive anti-slop, design-token, AST, XML/JSON, and functional test suite for Berry v1.0."""

from __future__ import annotations

import ast
import configparser
import importlib.util
import json
import pathlib
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/berry-settings"))
sys.path.insert(0, str(ROOT / "apps/berry-firstboot"))
sys.path.insert(0, str(ROOT / "apps/berry-store"))

from berry_settings import hardware as hw_mod  # noqa: E402
from berry_settings.files import format_size, list_directory_rows  # noqa: E402
from berry_settings.gpio import HEADER_40_PIN, parse_pinctrl_line  # noqa: E402
from berry_settings.hardware import (  # noqa: E402
    detect_board_key,
    read_kiosk_url,
    save_kiosk_url,
    set_fan_threshold,
    set_interface,
    update_labwc_input,
    validate_static_ip_inputs,
)
from berry_settings.launcher import SYSTEM_ACTIONS, filter_palette_items  # noqa: E402
from berry_settings.monitor import CpuCoreSampler, list_processes, sample_mem_and_swap  # noqa: E402
from berry_store.backends import (  # noqa: E402
    build_install_command,
    build_remove_command,
    load_catalog,
    validate_package_ref,
)


def _load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestBerryIndustrialOS(unittest.TestCase):
    def test_anti_slop_design_constraints(self) -> None:
        """Enforce zero drop-shadows, zero gradients, zero blur, <=2px border-radius, and exact color tokens."""
        tokens = json.loads((ROOT / "design/tokens.json").read_text(encoding="utf-8"))
        self.assertEqual(tokens["color"]["canvas"], "#0A0A0A")
        self.assertEqual(tokens["color"]["surface"]["primary"], "#121212")
        self.assertEqual(tokens["color"]["surface"]["secondary"], "#181818")
        self.assertEqual(tokens["color"]["surface"]["elevated"], "#222222")
        self.assertEqual(tokens["color"]["border"]["subtle"], "#262626")
        self.assertEqual(tokens["color"]["accent"]["primary"], "#FF3600")
        self.assertLessEqual(tokens["geometry"]["radiusMaxPx"], 2)

        for css_rel in ("os/theme/gtk4/berry-dark.css", "os/waybar/style.css"):
            css = (ROOT / css_rel).read_text(encoding="utf-8")
            self.assertIn("box-shadow: none;", css)
            self.assertIn("background-image: none;", css)
            self.assertNotIn("linear-gradient", css)
            self.assertNotIn("radial-gradient", css)
            self.assertNotIn("backdrop-filter", css)
            # Every border-radius declaration must be 0px, 1px, or 2px
            radii = [int(m) for m in re.findall(r"border-radius:\s*(\d+)px", css)]
            for rad in radii:
                self.assertLessEqual(rad, 2, f"{css_rel} has forbidden border-radius {rad}px (> 2px)")

        # Wallpaper must strictly contain only #0A0A0A (10,10,10) and #161616 (22,22,22) — zero gradients!
        img = Image.open(ROOT / "os/wallpaper/berry-wallpaper.png").convert("RGB")
        colors = set(img.getdata())
        self.assertEqual(colors, {(10, 10, 10), (22, 22, 22)})

        # Single 32px top Waybar only — NO macOS bottom dock
        wb = json.loads((ROOT / "os/waybar/config.jsonc").read_text(encoding="utf-8"))
        self.assertIsInstance(wb, dict)
        self.assertEqual(wb["position"], "top")
        self.assertEqual(wb["height"], 32)
        self.assertFalse((ROOT / "os/waybar/config-beginner.jsonc").exists())

    def test_zero_libadwaita_dependency_in_apps(self) -> None:
        """Pure GTK4 only — ensure Adw is never imported or referenced anywhere in apps/."""
        for path in (ROOT / "apps").rglob("*.py"):
            src = path.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Name):
                    self.assertNotEqual(node.id, "Adw", f"{path} still references Adw!")

    def test_all_json_xml_svg_and_desktop_files(self) -> None:
        for jf in list(ROOT.rglob("*.json")) + list(ROOT.rglob("*.jsonc")):
            with self.subTest(json=str(jf)):
                json.loads(jf.read_text(encoding="utf-8"))

        for xf in list(ROOT.rglob("*.xml")) + list(ROOT.rglob("*.policy")) + list(ROOT.rglob("*.svg")):
            with self.subTest(xml=str(xf)):
                ET.parse(xf)

        desktops = list((ROOT / "os/applications").glob("*.desktop"))
        self.assertEqual(len(desktops), 7)
        for df in desktops:
            cp = configparser.ConfigParser(interpolation=None)
            cp.read(df, encoding="utf-8")
            icon = cp["Desktop Entry"]["Icon"]
            self.assertTrue((ROOT / "os/icons" / f"{icon}.svg").exists(), f"Missing {icon}.svg")

    def test_all_python_files_compile(self) -> None:
        py_files = list(ROOT.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 15)
        for pf in py_files:
            py_compile.compile(str(pf), doraise=True)

    def test_telemetry_provider_json_outputs(self) -> None:
        script = str(ROOT / "os/services/berry-telemetry.py")
        for flag in ("--cpu-temp", "--ram", "--net", "--bat"):
            out = subprocess.check_output([sys.executable, script, flag], text=True).strip()
            payload = json.loads(out)
            self.assertIn("text", payload)

    def test_command_palette_fuzzy_and_shell_prefix(self) -> None:
        catalog = list(SYSTEM_ACTIONS)
        res = filter_palette_items("gpio", catalog)
        self.assertGreaterEqual(len(res), 1)
        self.assertIn("GPIO", res[0].title)

        shell_res = filter_palette_items("> sudo apt update", catalog)
        self.assertEqual(len(shell_res), 1)
        self.assertEqual(shell_res[0].command, ["berry-term", "-e", "sudo apt update"])

    def test_gpio_40_pin_and_pinctrl_parser(self) -> None:
        self.assertEqual(len(HEADER_40_PIN), 40)
        css = (ROOT / "os/theme/gtk4/berry-dark.css").read_text(encoding="utf-8")
        for pin in HEADER_40_PIN:
            self.assertIn(f".{pin.css_class}", css)

        st_in = parse_pinctrl_line("ip    pd | hi // GPIO17 = input")
        self.assertEqual((st_in.mode, st_in.level), ("IN", "HIGH"))
        st_out = parse_pinctrl_line("op dh pd | lo // GPIO27 = output")
        self.assertEqual((st_out.mode, st_out.level), ("OUT", "LOW"))
        st_pwm = parse_pinctrl_line("a5    pn | hi // GPIO18 = PWM0_0")
        self.assertEqual((st_pwm.mode, st_pwm.level), ("PWM", "HIGH"))

    def test_static_ip_kiosk_and_hardware_validation(self) -> None:
        ok, _ = validate_static_ip_inputs("192.168.1.50/24", "192.168.1.1", "1.1.1.1, 8.8.8.8")
        self.assertTrue(ok)
        bad_no_cidr, _ = validate_static_ip_inputs("192.168.1.50", "192.168.1.1", "1.1.1.1")
        self.assertFalse(bad_no_cidr)
        bad_ip, _ = validate_static_ip_inputs("999.1.1.1/24", "192.168.1.1", "1.1.1.1")
        self.assertFalse(bad_ip)

        self.assertEqual(detect_board_key("Raspberry Pi 5 Model B"), "pi5")
        with self.assertRaises(ValueError):
            set_interface("ssh; whoami", True)
        with self.assertRaises(ValueError):
            set_fan_threshold(45)

        with tempfile.TemporaryDirectory() as tmp:
            orig = hw_mod.USER_AUTOSTART_SH
            try:
                hw_mod.USER_AUTOSTART_SH = pathlib.Path(tmp) / "autostart.sh"
                self.assertTrue(save_kiosk_url("http://127.0.0.1:8080")[0])
                self.assertEqual(read_kiosk_url(), "http://127.0.0.1:8080")
                self.assertFalse(save_kiosk_url("http://x'; reboot")[0])
            finally:
                hw_mod.USER_AUTOSTART_SH = orig

            rc_copy = pathlib.Path(tmp) / "rc.xml"
            shutil.copyfile(ROOT / "os/labwc/rc.xml", rc_copy)
            update_labwc_input(True, 0.25, path=rc_copy)
            self.assertEqual(ET.parse(rc_copy).findtext("./libinput/device/naturalScroll"), "yes")

    def test_autoscale_1024x600_native_density(self) -> None:
        mod = _load_module("berry_autoscale", "os/services/berry-autoscale.py")
        self.assertEqual(mod.compute_scale(1024, 600, 154, 90), 1.0)
        self.assertEqual(mod.compute_scale(1920, 1080, 520, 290), 1.0)
        self.assertEqual(mod.compute_scale(2560, 1440, 600, 340), 1.5)
        self.assertEqual(mod.compute_scale(3840, 2160, 600, 340), 2.0)

    def test_file_manager_and_process_monitor_core(self) -> None:
        self.assertEqual(format_size(512), "512B")
        self.assertEqual(format_size(4096), "4.0K")
        rows = list_directory_rows(ROOT, show_hidden=False)
        self.assertGreater(len(rows), 3)
        # Directories sorted first
        self.assertTrue(rows[0].is_dir)
        self.assertEqual(len(rows[0].perms), 10)

        sampler = CpuCoreSampler()
        cores = sampler.sample_cores()
        self.assertGreaterEqual(len(cores), 4)
        mem_tuple = sample_mem_and_swap()
        self.assertEqual(len(mem_tuple), 4)
        self.assertIsInstance(list_processes(), list)

    def test_store_catalog_security(self) -> None:
        apps = load_catalog()
        self.assertEqual(len(apps), 16)
        for app in apps:
            self.assertIsInstance(build_install_command(app), list)
            self.assertIsInstance(build_remove_command(app), list)
        with self.assertRaises(ValueError):
            validate_package_ref("apt", "htop; id")


if __name__ == "__main__":
    unittest.main()

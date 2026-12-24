"""Unit tests for Berry by Ontaic core modules and configs."""

from __future__ import annotations

import importlib.util
import json
import pathlib
import py_compile
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps/berry-settings"))
sys.path.insert(0, str(ROOT / "apps/berry-firstboot"))
sys.path.insert(0, str(ROOT / "apps/berry-store"))

from berry_firstboot.apply_profile import load_persona  # noqa: E402
from berry_settings.gpio import HEADER_40_PIN  # noqa: E402
from berry_settings.hardware import set_interface  # noqa: E402
from berry_store.backends import (  # noqa: E402
    build_install_command,
    load_catalog,
    validate_package_ref,
)


def _load_autoscale_module():
    spec = importlib.util.spec_from_file_location(
        "berry_autoscale", ROOT / "os/services/berry-autoscale.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class TestBerryRepo(unittest.TestCase):
    def test_all_json_files_valid(self) -> None:
        json_files = list(ROOT.rglob("*.json"))
        self.assertGreaterEqual(len(json_files), 6)
        for path in json_files:
            with self.subTest(file=str(path)):
                json.loads(path.read_text(encoding="utf-8"))

    def test_all_python_files_compile(self) -> None:
        py_files = list(ROOT.rglob("*.py"))
        self.assertGreaterEqual(len(py_files), 10)
        for path in py_files:
            with self.subTest(file=str(path)):
                py_compile.compile(str(path), doraise=True)

    def test_gpio_40_pin_header_complete(self) -> None:
        self.assertEqual(len(HEADER_40_PIN), 40)
        self.assertEqual([p.physical for p in HEADER_40_PIN], list(range(1, 41)))

    def test_hardware_interface_allowlist_blocks_unknown(self) -> None:
        with self.assertRaises(ValueError):
            set_interface("ssh; rm -rf /", True)

    def test_autoscale_rules(self) -> None:
        mod = _load_autoscale_module()
        # 7" 1024x600 touchscreen
        self.assertEqual(mod.compute_scale(1024, 600, 154, 90), 1.25)
        # 1080p desktop monitor
        self.assertEqual(mod.compute_scale(1920, 1080, 527, 296), 1.0)
        # 4K display
        self.assertEqual(mod.compute_scale(3840, 2160, 600, 340), 2.0)

    def test_persona_profiles_load(self) -> None:
        for pid in ("beginner", "desktop", "maker"):
            profile = load_persona(pid)
            self.assertEqual(profile["id"], pid)
        with self.assertRaises(ValueError):
            load_persona("../etc/passwd")

    def test_store_catalog_and_ref_validation(self) -> None:
        apps = load_catalog()
        self.assertGreaterEqual(len(apps), 4)
        for app in apps:
            cmd = build_install_command(app)
            self.assertIsInstance(cmd, list)

        with self.assertRaises(ValueError):
            validate_package_ref("apt", "vim; cat /etc/shadow")
        with self.assertRaises(ValueError):
            validate_package_ref("flatpak", "--evil-flag")
        with self.assertRaises(ValueError):
            validate_package_ref("script", "../escape")


if __name__ == "__main__":
    unittest.main()

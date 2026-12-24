#!/usr/bin/env python3
"""Berry by Ontaic v0.2 — Persistent + EDID/DPI-aware display scaling & rotation.

1. If the user saved manual display settings in `~/.config/berry/displays.json`,
   those scale/rotation/mode choices are restored first.
2. Otherwise, connected Wayland outputs are read via `wlr-randr --json` and an
   optimal scale factor is applied from 5"-7" touchscreens up to 4K monitors.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

USER_DISPLAY_CFG = Path.home() / ".config" / "berry" / "displays.json"
VALID_TRANSFORMS = frozenset({"normal", "90", "180", "270", "flipped", "flipped-90", "flipped-180", "flipped-270"})


def compute_scale(width_px: int, height_px: int, phys_w_mm: int, phys_h_mm: int) -> float:
    """Return recommended Wayland output scale based on resolution & physical size."""
    diag_in = 0.0
    if phys_w_mm > 0 and phys_h_mm > 0:
        diag_in = math.hypot(phys_w_mm, phys_h_mm) / 25.4

    # 5"-7" compact touchscreens (800x480, 1024x600, 1280x720)
    if (0 < diag_in <= 7.5) or (width_px <= 1024 and height_px <= 600):
        return 1.25 if width_px >= 1024 else 1.0

    # 4K / UHD monitors
    if width_px >= 3200:
        return 2.0

    # 1440p / QHD monitors
    if width_px >= 2560:
        return 1.5

    return 1.0


def load_saved_overrides(path: Path = USER_DISPLAY_CFG) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_output_override(
    output_name: str,
    scale: float,
    transform: str = "normal",
    mode: str | None = None,
    path: Path = USER_DISPLAY_CFG,
) -> None:
    if not (0.5 <= scale <= 4.0):
        raise ValueError(f"Invalid display scale: {scale}")
    if transform not in VALID_TRANSFORMS:
        raise ValueError(f"Invalid display transform: {transform}")
    overrides = load_saved_overrides(path)
    entry: dict[str, Any] = {"scale": round(scale, 2), "transform": transform}
    if mode:
        entry["mode"] = mode
    overrides[output_name] = entry
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(overrides, indent=2) + "\n", encoding="utf-8")


def get_outputs() -> list[dict[str, Any]]:
    result = subprocess.run(
        ["wlr-randr", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def apply_scaling(dry_run: bool = False, ignore_saved: bool = False) -> None:
    try:
        outputs = get_outputs()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"[berry-autoscale] Unable to query wlr-randr: {exc}", file=sys.stderr)
        return

    overrides = {} if ignore_saved else load_saved_overrides()

    for output in outputs:
        if not output.get("enabled", False):
            continue

        name = output["name"]
        modes = output.get("modes", [])
        current = next((m for m in modes if m.get("current")), None)
        if not current:
            continue

        saved = overrides.get(name)
        if saved:
            scale = float(saved.get("scale", 1.0))
            transform = str(saved.get("transform", "normal"))
            if transform not in VALID_TRANSFORMS:
                transform = "normal"
            cmd = ["wlr-randr", "--output", name, "--scale", f"{scale:.2f}", "--transform", transform]
            if saved.get("mode"):
                cmd.extend(["--mode", str(saved["mode"])])
        else:
            width_px = int(current["width"])
            height_px = int(current["height"])
            phys = output.get("physical_size") or {}
            phys_w = int(phys.get("width", 0))
            phys_h = int(phys.get("height", 0))
            scale = compute_scale(width_px, height_px, phys_w, phys_h)
            cmd = ["wlr-randr", "--output", name, "--scale", f"{scale:.2f}"]

        if dry_run:
            print(f"[berry-autoscale] dry-run: {' '.join(cmd)}")
        else:
            subprocess.run(cmd, check=False)


if __name__ == "__main__":
    apply_scaling(
        dry_run="--dry-run" in sys.argv,
        ignore_saved="--auto" in sys.argv,
    )

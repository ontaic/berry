#!/usr/bin/env python3
"""Berry by Ontaic — EDID/DPI-aware automatic display scaling.

Reads connected Wayland outputs from `wlr-randr --json` and picks an optimal
scale factor from 5"-7" touchscreens up to 4K monitors.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
from typing import Any


def compute_scale(width_px: int, height_px: int, phys_w_mm: int, phys_h_mm: int) -> float:
    """Return recommended Wayland output scale based on resolution & physical size."""
    diag_in = 0.0
    if phys_w_mm > 0 and phys_h_mm > 0:
        diag_in = math.hypot(phys_w_mm, phys_h_mm) / 25.4

    # 5"-7" compact touchscreens (e.g., 800x480, 1024x600, 1280x720)
    if (0 < diag_in <= 7.5) or (width_px <= 1024 and height_px <= 600):
        return 1.25 if width_px >= 1024 else 1.0

    # 4K / UHD monitors
    if width_px >= 3200:
        return 2.0

    # 1440p / QHD monitors
    if width_px >= 2560:
        return 1.5

    # Standard 1080p / desktop displays
    return 1.0


def get_outputs() -> list[dict[str, Any]]:
    result = subprocess.run(
        ["wlr-randr", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def apply_scaling(dry_run: bool = False) -> None:
    try:
        outputs = get_outputs()
    except (FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"[berry-autoscale] Unable to query wlr-randr: {exc}", file=sys.stderr)
        return

    for output in outputs:
        if not output.get("enabled", False):
            continue

        name = output["name"]
        modes = output.get("modes", [])
        current = next((m for m in modes if m.get("current")), None)
        if not current:
            continue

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
    apply_scaling(dry_run="--dry-run" in sys.argv)

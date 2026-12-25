#!/usr/bin/env python3
"""Compact CPU Temp & Undervoltage Health Pill for Waybar + Critical Mako Alert."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

THERMAL_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
ALERT_FLAG = Path("/tmp/berry-uv-notified")


def main() -> int:
    temp_c = 0
    if THERMAL_PATH.exists():
        try:
            temp_c = int(round(int(THERMAL_PATH.read_text(encoding="utf-8").strip()) / 1000.0))
        except (OSError, ValueError):
            temp_c = 0

    undervolt = False
    throttled = False
    try:
        raw = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            check=True,
            timeout=1,
        ).stdout.strip()
        bits = int(raw.split("=")[-1], 16)
        undervolt = bool(bits & 0x1)
        throttled = bool(bits & 0x6)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        pass

    cls = "ok"
    tooltip = f"CPU Temperature: {temp_c}°C (Click for Task Manager)"
    label = f"{temp_c}°C" if temp_c else "--°C"

    if undervolt:
        cls = "critical"
        label = f"{temp_c}°C !"
        tooltip = "UNDERVOLTAGE (<4.63V): Use an official 5V 3A/5A USB-C power adapter."
        if not ALERT_FLAG.exists():
            ALERT_FLAG.write_text("1", encoding="utf-8")
            subprocess.run(
                [
                    "notify-send",
                    "-u",
                    "critical",
                    "Power Supply Undervoltage",
                    "Input voltage dropped below 4.63V. Use an official Raspberry Pi 5V power supply.",
                ],
                check=False,
            )
    elif temp_c >= 80:
        cls = "critical"
        tooltip = f"CRITICAL THERMAL ({temp_c}°C): CPU is throttling."
    elif throttled or temp_c >= 70:
        cls = "warning"
        tooltip = f"Elevated CPU Temperature ({temp_c}°C)"

    print(json.dumps({"text": label, "class": cls, "tooltip": tooltip}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

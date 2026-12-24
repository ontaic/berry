#!/usr/bin/env python3
"""Pi Telemetry Provider for Waybar (CPU %, Temp °C, Undervoltage, RAM, IP/VPN, Battery)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

THERMAL_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
MEMINFO_PATH = Path("/proc/meminfo")
STAT_PATH = Path("/proc/stat")
CPU_CACHE = Path("/tmp/berry-cpu-prev.json")


def _cpu_percent() -> int:
    if not STAT_PATH.exists():
        return 0
    try:
        fields = [int(x) for x in STAT_PATH.read_text(encoding="utf-8").splitlines()[0].split()[1:8]]
        idle = fields[3] + fields[4]
        total = sum(fields)
        prev_idle, prev_total = 0, 0
        if CPU_CACHE.exists():
            d = json.loads(CPU_CACHE.read_text(encoding="utf-8"))
            prev_idle, prev_total = int(d["i"]), int(d["t"])
        CPU_CACHE.write_text(json.dumps({"i": idle, "t": total}), encoding="utf-8")
        dt = total - prev_total
        if dt <= 0 or prev_total == 0:
            return 0
        return max(0, min(100, int(round(100.0 * (1.0 - (idle - prev_idle) / dt)))))
    except (OSError, ValueError, KeyError):
        return 0


def _temp_and_throttle() -> tuple[int, bool, bool]:
    temp_c = 0
    if THERMAL_PATH.exists():
        try:
            temp_c = int(round(int(THERMAL_PATH.read_text(encoding="utf-8").strip()) / 1000.0))
        except (OSError, ValueError):
            temp_c = 0
    undervolt = False
    throttled = False
    try:
        out = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            check=True,
            timeout=1,
        ).stdout.strip()
        bits = int(out.split("=")[-1], 16)
        undervolt = bool(bits & 0x1)
        throttled = bool(bits & 0x6)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        pass
    return (temp_c, undervolt, throttled)


def emit_cpu_temp() -> None:
    cpu = _cpu_percent()
    temp_c, undervolt, throttled = _temp_and_throttle()
    cls = "ok"
    if undervolt or temp_c >= 80:
        cls = "critical"
    elif throttled or temp_c >= 70:
        cls = "warning"
    uv = " LOW-V!" if undervolt else ""
    text = f"CPU {cpu:2d}% {temp_c}°C{uv}" if temp_c else f"CPU {cpu:2d}%"
    tip = "Undervoltage detected! Use a 5V 3A/5A power supply." if undervolt else "Pi Hardware Hub"
    print(json.dumps({"text": text, "class": cls, "tooltip": tip}))


def emit_ram() -> None:
    if not MEMINFO_PATH.exists():
        print(json.dumps({"text": "RAM 0.0G"}))
        return
    vals: dict[str, int] = {}
    for line in MEMINFO_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" in line:
            k, rest = line.split(":", 1)
            tok = rest.strip().split()[0]
            if tok.isdigit():
                vals[k.strip()] = int(tok)
    tot_g = vals.get("MemTotal", 0) / (1024 * 1024)
    avail_g = vals.get("MemAvailable", vals.get("MemFree", 0)) / (1024 * 1024)
    used_g = max(0.0, tot_g - avail_g)
    tot_fmt = f"{tot_g:.0f}G" if tot_g >= 1.9 else f"{tot_g:.1f}G"
    print(json.dumps({"text": f"{used_g:.1f}G/{tot_fmt}", "tooltip": "Memory Usage"}))


def emit_net() -> None:
    vpn_tag = ""
    try:
        links = subprocess.run(
            ["ip", "-o", "link", "show", "up"],
            capture_output=True,
            text=True,
            check=False,
            timeout=2,
        ).stdout
        for line in links.splitlines():
            parts = line.split(": ")
            if len(parts) >= 2 and parts[1].startswith(("wg", "tun", "tap")):
                vpn_tag = " [VPN]"
                break

        res = subprocess.run(
            ["ip", "-o", "-4", "addr", "show", "up", "scope", "global"],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        )
        entries: list[str] = []
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 4:
                iface = parts[1]
                if iface.startswith(("wg", "tun", "docker", "br-")):
                    continue
                ip = parts[3].split("/")[0]
                kind = "WLAN" if iface.startswith(("wl", "ww")) else "ETH"
                entries.append(f"{kind} {ip}")
        if entries:
            print(json.dumps({"text": " + ".join(entries[:2]) + vpn_tag, "class": "ok", "tooltip": "Network Manager"}))
            return
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        pass
    print(json.dumps({"text": "OFFLINE", "class": "muted", "tooltip": "Open Network Manager"}))


def emit_battery() -> None:
    ps_dir = Path("/sys/class/power_supply")
    if ps_dir.exists():
        for dev in sorted(ps_dir.iterdir()):
            t_file = dev / "type"
            if t_file.exists() and "Battery" in t_file.read_text(encoding="utf-8", errors="ignore"):
                cap = (dev / "capacity").read_text(encoding="utf-8").strip() if (dev / "capacity").exists() else ""
                if cap:
                    print(json.dumps({"text": f"BAT {cap}%", "class": "ok"}))
                    return
    print(json.dumps({"text": "", "class": "hidden"}))


if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "--cpu-temp"
    if arg == "--ram":
        emit_ram()
    elif arg == "--net":
        emit_net()
    elif arg == "--bat":
        emit_battery()
    else:
        emit_cpu_temp()

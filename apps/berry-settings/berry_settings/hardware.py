"""Hardware telemetry, Wi-Fi connection, display & kiosk manager, audio/input, and bus toggles."""

from __future__ import annotations

import json
import platform
import re
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

THERMAL_ZONE_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
MEMINFO_PATH = Path("/proc/meminfo")
UPTIME_PATH = Path("/proc/uptime")
MODEL_PATH = Path("/proc/device-tree/model")

ALLOWED_INTERFACES = frozenset({"ssh", "vnc", "i2c", "spi", "pcie", "w1", "uart"})
USER_BERRY_DIR = Path.home() / ".config" / "berry"
USER_DISPLAY_CFG = USER_BERRY_DIR / "displays.json"
USER_AUTOSTART_SH = USER_BERRY_DIR / "user-autostart.sh"
USER_LABWC_RC = Path.home() / ".config" / "labwc" / "rc.xml"

_SAFE_URL_RE = re.compile(r"^https?://[^\s\"'`$\\]+$")


def _resolve_config_txt() -> Path:
    p1 = Path("/boot/firmware/config.txt")
    if p1.exists():
        return p1
    p2 = Path("/boot/config.txt")
    if p2.exists():
        return p2
    return p1


@dataclass(frozen=True)
class ThrottleStatus:
    raw_hex: str
    undervoltage_now: bool
    freq_capped_now: bool
    throttled_now: bool
    undervoltage_occurred: bool
    throttled_occurred: bool

    @property
    def healthy(self) -> bool:
        return not (self.undervoltage_now or self.throttled_now or self.freq_capped_now)


@dataclass(frozen=True)
class HardwareSnapshot:
    board_model: str
    board_key: str  # pi5 | pi4 | pi3 | zero2w
    kernel: str
    uptime_str: str
    cpu_temp_c: float | None
    ram_used_mb: int
    ram_total_mb: int
    throttle: ThrottleStatus | None
    interfaces: dict[str, bool]


@dataclass(frozen=True)
class WifiNetwork:
    ssid: str
    signal: int
    security: str
    active: bool


def read_board_model() -> str:
    if MODEL_PATH.exists():
        return MODEL_PATH.read_text(encoding="utf-8", errors="ignore").strip("\x00\n ")
    return "Raspberry Pi (Simulated Host)"


def detect_board_key(model_str: str | None = None) -> str:
    model = (model_str or read_board_model()).lower()
    if "pi 5" in model or "pi 500" in model:
        return "pi5"
    if "zero 2" in model:
        return "zero2w"
    if "pi 3" in model:
        return "pi3"
    return "pi4"


def read_cpu_temp_c() -> float | None:
    if not THERMAL_ZONE_PATH.exists():
        return None
    try:
        return int(THERMAL_ZONE_PATH.read_text(encoding="utf-8").strip()) / 1000.0
    except (OSError, ValueError):
        return None


def read_ram_usage_mb() -> tuple[int, int]:
    if not MEMINFO_PATH.exists():
        return (0, 0)
    vals: dict[str, int] = {}
    for line in MEMINFO_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" not in line:
            continue
        k, rest = line.split(":", 1)
        num = rest.strip().split()[0]
        if num.isdigit():
            vals[k.strip()] = int(num)
    total_kb = vals.get("MemTotal", 0)
    avail_kb = vals.get("MemAvailable", vals.get("MemFree", 0))
    used_kb = max(0, total_kb - avail_kb)
    return (used_kb // 1024, total_kb // 1024)


def read_uptime_str() -> str:
    if not UPTIME_PATH.exists():
        return "0m"
    try:
        secs = int(float(UPTIME_PATH.read_text(encoding="utf-8").split()[0]))
        hours, rem = divmod(secs, 3600)
        mins = rem // 60
        return f"{hours}h {mins}m" if hours else f"{mins}m"
    except (OSError, ValueError):
        return "0m"


def read_throttle_status() -> ThrottleStatus | None:
    try:
        out = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        ).stdout.strip()
        hex_str = out.split("=")[-1]
        bits = int(hex_str, 16)
        return ThrottleStatus(
            raw_hex=hex_str,
            undervoltage_now=bool(bits & (1 << 0)),
            freq_capped_now=bool(bits & (1 << 1)),
            throttled_now=bool(bits & (1 << 2)),
            undervoltage_occurred=bool(bits & (1 << 16)),
            throttled_occurred=bool(bits & (1 << 18)),
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        return None


def _is_systemd_active(unit: str) -> bool:
    try:
        res = subprocess.run(["systemctl", "is-active", "--quiet", unit], check=False, timeout=2)
        return res.returncode == 0
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def _config_has_line(targets: tuple[str, ...]) -> bool:
    cfg = _resolve_config_txt()
    if not cfg.exists():
        return False
    for line in cfg.read_text(encoding="utf-8", errors="ignore").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s in targets:
            return True
    return False


def read_interface_states() -> dict[str, bool]:
    return {
        "ssh": _is_systemd_active("ssh.service"),
        "vnc": _is_systemd_active("wayvnc.service"),
        "i2c": _config_has_line(("dtparam=i2c_arm=on", "dtparam=i2c_arm")),
        "spi": _config_has_line(("dtparam=spi=on", "dtparam=spi")),
        "pcie": _config_has_line(("dtparam=pciex1=on", "dtparam=pciex1")),
        "w1": _config_has_line(("dtoverlay=w1-gpio",)),
        "uart": _config_has_line(("enable_uart=1",)),
    }


def set_interface(interface: str, enabled: bool) -> tuple[bool, str]:
    """Toggle an allowlisted hardware interface via PolicyKit helper."""
    if interface not in ALLOWED_INTERFACES:
        raise ValueError(f"Interface not allowlisted: {interface}")
    state = "enable" if enabled else "disable"
    try:
        res = subprocess.run(
            ["pkexec", "/usr/local/libexec/berry-hw-helper", interface, state],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            reboot_note = " (reboot to apply bus change)" if interface in {"i2c", "spi", "pcie", "w1", "uart"} else ""
            return (True, f"{interface.upper()} {'enabled' if enabled else 'disabled'}{reboot_note}")
        err = res.stderr.strip() or "Authentication cancelled or failed"
        return (False, err)
    except FileNotFoundError:
        return (False, "PolicyKit (pkexec) is not installed on this host")


def get_hardware_snapshot() -> HardwareSnapshot:
    model = read_board_model()
    used_mb, total_mb = read_ram_usage_mb()
    return HardwareSnapshot(
        board_model=model,
        board_key=detect_board_key(model),
        kernel=platform.release(),
        uptime_str=read_uptime_str(),
        cpu_temp_c=read_cpu_temp_c(),
        ram_used_mb=used_mb,
        ram_total_mb=total_mb,
        throttle=read_throttle_status(),
        interfaces=read_interface_states(),
    )


# --- Network & Wi-Fi ---

def read_ip_summary() -> str:
    try:
        res = subprocess.run(["hostname", "-I"], capture_output=True, text=True, check=True, timeout=2)
        ips = [ip for ip in res.stdout.strip().split() if not ip.startswith("127.")]
        return "  •  ".join(ips[:2]) if ips else "Disconnected"
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return "Unavailable"


def read_wifi_networks() -> list[WifiNetwork]:
    try:
        res = subprocess.run(
            ["nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "dev", "wifi", "list", "--rescan", "auto"],
            capture_output=True,
            text=True,
            check=True,
            timeout=8,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []

    seen: set[str] = set()
    nets: list[WifiNetwork] = []
    for line in res.stdout.splitlines():
        parts = line.split(":")
        if len(parts) < 4:
            continue
        active = parts[0].strip() == "*"
        ssid = parts[1].strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        sig = int(parts[2].strip()) if parts[2].strip().isdigit() else 0
        sec = parts[3].strip() or "Open"
        nets.append(WifiNetwork(ssid=ssid, signal=sig, security=sec, active=active))
    nets.sort(key=lambda n: (not n.active, -n.signal))
    return nets


def connect_wifi(ssid: str, password: str | None = None) -> tuple[bool, str]:
    if not ssid or "\n" in ssid or "\x00" in ssid:
        return (False, "Invalid SSID")
    cmd = ["nmcli", "dev", "wifi", "connect", ssid]
    if password:
        cmd.extend(["password", password])
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=25)
        if res.returncode == 0:
            return (True, f"Connected to {ssid}")
        return (False, res.stderr.strip() or res.stdout.strip() or "Wi-Fi connection failed")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return (False, str(exc))


# --- Display, Rotation & Kiosk ---

def list_wayland_outputs() -> list[dict[str, Any]]:
    try:
        res = subprocess.run(["wlr-randr", "--json"], capture_output=True, text=True, check=True, timeout=3)
        return json.loads(res.stdout)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        return []


def apply_display_config(output_name: str, scale: float, transform: str) -> tuple[bool, str]:
    if transform not in {"normal", "90", "180", "270"}:
        return (False, f"Invalid rotation: {transform}")
    if not (0.5 <= scale <= 3.0):
        return (False, f"Invalid scale: {scale}")

    data: dict[str, Any] = {}
    if USER_DISPLAY_CFG.exists():
        try:
            data = json.loads(USER_DISPLAY_CFG.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
    data[output_name] = {"scale": round(scale, 2), "transform": transform}
    USER_DISPLAY_CFG.parent.mkdir(parents=True, exist_ok=True)
    USER_DISPLAY_CFG.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    try:
        res = subprocess.run(
            ["wlr-randr", "--output", output_name, "--scale", f"{scale:.2f}", "--transform", transform],
            capture_output=True,
            text=True,
            check=False,
            timeout=4,
        )
        if res.returncode == 0:
            return (True, f"Saved {output_name}: {int(scale * 100)}% scale, rotation {transform}")
        return (False, res.stderr.strip() or "wlr-randr failed")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return (False, f"Saved for next boot ({exc})")


def read_kiosk_url() -> str:
    if not USER_AUTOSTART_SH.exists():
        return ""
    for line in USER_AUTOSTART_SH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if "--kiosk" in line:
            tokens = line.strip().rstrip("&").strip().split()
            if tokens:
                return tokens[-1].strip("'\"")
    return ""


def save_kiosk_url(url: str) -> tuple[bool, str]:
    cleaned = url.strip()
    if not cleaned:
        if USER_AUTOSTART_SH.exists():
            USER_AUTOSTART_SH.unlink()
        return (True, "Disabled Kiosk autostart")
    if not _SAFE_URL_RE.match(cleaned):
        return (False, "Enter a valid http:// or https:// URL without spaces")

    USER_AUTOSTART_SH.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "#!/bin/sh\n"
        "# Managed by Berry Settings — Fullscreen Kiosk Autostart\n"
        f"chromium --kiosk --noerrdialogs --disable-infobars '{cleaned}' &\n"
    )
    USER_AUTOSTART_SH.write_text(script, encoding="utf-8")
    USER_AUTOSTART_SH.chmod(0o755)
    return (True, f"Kiosk mode set to {cleaned} on next login")


# --- Audio & Input (labwc rc.xml) ---

def get_audio_volume() -> tuple[int, bool]:
    try:
        out = subprocess.run(
            ["pactl", "get-sink-volume", "@DEFAULT_SINK@"],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        ).stdout
        m = re.search(r"(\d+)%", out)
        vol = int(m.group(1)) if m else 70
        mute_out = subprocess.run(
            ["pactl", "get-sink-mute", "@DEFAULT_SINK@"],
            capture_output=True,
            text=True,
            check=False,
            timeout=2,
        ).stdout
        muted = "yes" in mute_out.lower()
        return (min(150, max(0, vol)), muted)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return (70, False)


def set_audio_volume(percent: int, muted: bool | None = None) -> None:
    clamped = min(150, max(0, int(percent)))
    try:
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{clamped}%"], check=False, timeout=2)
        if muted is not None:
            subprocess.run(
                ["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if muted else "0"],
                check=False,
                timeout=2,
            )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass


def update_labwc_input(natural_scroll: bool, accel_speed: float, path: Path = USER_LABWC_RC) -> bool:
    if not path.exists():
        return False
    try:
        tree = ET.parse(path)
        root = tree.getroot()
        libinput_el = root.find("libinput")
        if libinput_el is None:
            libinput_el = ET.SubElement(root, "libinput")
        dev_el = libinput_el.find("device")
        if dev_el is None:
            dev_el = ET.SubElement(libinput_el, "device", {"category": "default"})

        ns_el = dev_el.find("naturalScroll")
        if ns_el is None:
            ns_el = ET.SubElement(dev_el, "naturalScroll")
        ns_el.text = "yes" if natural_scroll else "no"

        ac_el = dev_el.find("accelSpeed")
        if ac_el is None:
            ac_el = ET.SubElement(dev_el, "accelSpeed")
        ac_el.text = f"{max(-1.0, min(1.0, accel_speed)):.2f}"

        tree.write(path, encoding="utf-8", xml_declaration=True)
        subprocess.run(["labwc", "--reconfigure"], check=False, timeout=2)
        return True
    except (OSError, ET.ParseError, FileNotFoundError, subprocess.TimeoutExpired):
        return False

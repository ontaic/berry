"""System backends for Network/Hotspot/VPN, Audio/Bluetooth, Display, Pi Hardware/GPIO, and Updater."""

from __future__ import annotations

import ipaddress
import json
import platform
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

THERMAL_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
MODEL_PATH = Path("/proc/device-tree/model")
NM_POWERSAVE_CONF = Path("/etc/NetworkManager/conf.d/99-berry-wifi-powersave.conf")
DISPLAY_SCRIPT = Path.home() / ".config" / "berry" / "apply-display.sh"

ALLOWED_PI_TOGGLES = frozenset({"ssh", "vnc", "spi", "i2c", "uart", "camera", "w1", "pcie"})


# --- 1. Network, Wi-Fi Power-Save, Static IP, Hotspot & VPN ---

@dataclass(frozen=True)
class WifiEntry:
    ssid: str
    signal: int
    security: str
    active: bool


@dataclass(frozen=True)
class VpnProfile:
    name: str
    vpn_type: str
    active: bool


def read_net_status() -> dict[str, str]:
    status = {"eth": "Disconnected", "wifi": "Disconnected", "gw": "--", "dns": "--", "active_con": ""}
    try:
        addrs = subprocess.run(
            ["ip", "-o", "-4", "addr", "show", "up", "scope", "global"],
            capture_output=True,
            text=True,
            check=False,
            timeout=2,
        ).stdout.splitlines()
        for ln in addrs:
            parts = ln.split()
            if len(parts) >= 4:
                dev, ip = parts[1], parts[3]
                if dev.startswith(("eth", "end", "en")):
                    status["eth"] = f"{dev} ({ip})"
                elif dev.startswith(("wl", "ww")):
                    status["wifi"] = f"{dev} ({ip})"

        routes = subprocess.run(
            ["ip", "-4", "route", "show", "default"], capture_output=True, text=True, check=False, timeout=2
        ).stdout.splitlines()
        if routes and "via" in routes[0].split():
            toks = routes[0].split()
            status["gw"] = toks[toks.index("via") + 1]

        rc = Path("/etc/resolv.conf")
        if rc.exists():
            dns = [
                ln.split()[1]
                for ln in rc.read_text(encoding="utf-8", errors="ignore").splitlines()
                if ln.strip().startswith("nameserver ") and len(ln.split()) >= 2
            ]
            if dns:
                status["dns"] = ", ".join(dns[:2])

        cons = subprocess.run(
            ["nmcli", "-t", "-f", "NAME,TYPE", "con", "show", "--active"],
            capture_output=True,
            text=True,
            check=False,
            timeout=2,
        ).stdout.splitlines()
        for ln in cons:
            if ":" in ln:
                cname, ctype = ln.split(":", 1)
                if "wireless" in ctype or "ethernet" in ctype:
                    status["active_con"] = cname.strip()
                    break
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass
    return status


def is_wifi_powersave_disabled() -> bool:
    if NM_POWERSAVE_CONF.exists():
        txt = NM_POWERSAVE_CONF.read_text(encoding="utf-8", errors="ignore")
        return "powersave = 2" in txt
    return False


def set_wifi_powersave_disabled(disable: bool) -> tuple[bool, str]:
    arg = "off" if disable else "on"
    try:
        res = subprocess.run(
            ["pkexec", "/usr/local/libexec/berry-hw-helper", "wifi-powersave", arg],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return (True, "Wi-Fi Power Saving disabled (max stability)" if disable else "Default Wi-Fi Power Saving restored")
        return (False, res.stderr.strip() or "Authentication cancelled")
    except FileNotFoundError:
        return (False, "pkexec not available")


def scan_wifi() -> list[WifiEntry]:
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
    out: list[WifiEntry] = []
    for line in res.stdout.splitlines():
        parts = line.split(":")
        if len(parts) < 4:
            continue
        act = parts[0].strip() == "*"
        ssid = parts[1].strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        sig = int(parts[2].strip()) if parts[2].strip().isdigit() else 0
        sec = parts[3].strip() or "Open"
        out.append(WifiEntry(ssid=ssid, signal=sig, security=sec, active=act))
    out.sort(key=lambda x: (not x.active, -x.signal))
    return out


def connect_wifi(ssid: str, password: str | None) -> tuple[bool, str]:
    if not ssid or "\n" in ssid:
        return (False, "Enter a valid Wi-Fi SSID")
    cmd = ["nmcli", "dev", "wifi", "connect", ssid]
    if password:
        cmd.extend(["password", password])
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=25)
        if res.returncode == 0:
            return (True, f"Connected to {ssid}")
        return (False, (res.stderr or res.stdout).strip() or "Connection failed")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return (False, str(exc))


def validate_static_ip(ip_cidr: str, gateway: str, dns: str) -> tuple[bool, str]:
    try:
        iface = ipaddress.IPv4Interface(ip_cidr.strip())
        if iface.network.prefixlen == 32:
            return (False, "Include subnet mask, e.g. 192.168.1.50/24")
        ipaddress.IPv4Address(gateway.strip())
        for d in [x.strip() for x in dns.replace(",", " ").split() if x.strip()]:
            ipaddress.IPv4Address(d)
        return (True, "OK")
    except ValueError as exc:
        return (False, f"Invalid IPv4 address: {exc}")


def apply_static_ip(con_name: str, ip_cidr: str, gateway: str, dns: str) -> tuple[bool, str]:
    if not con_name:
        return (False, "Connect to Ethernet or Wi-Fi first")
    ok, msg = validate_static_ip(ip_cidr, gateway, dns)
    if not ok:
        return (False, msg)
    dns_str = " ".join(x.strip() for x in dns.replace(",", " ").split() if x.strip())
    res = subprocess.run(
        [
            "pkexec", "nmcli", "con", "mod", con_name,
            "ipv4.addresses", ip_cidr.strip(),
            "ipv4.gateway", gateway.strip(),
            "ipv4.dns", dns_str,
            "ipv4.method", "manual",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return (False, res.stderr.strip() or "Failed to set static IP")
    subprocess.run(["pkexec", "nmcli", "con", "up", con_name], check=False)
    return (True, f"Static IP {ip_cidr.strip()} active on {con_name}")


def restore_dhcp(con_name: str) -> tuple[bool, str]:
    if not con_name:
        return (False, "No active connection profile")
    res = subprocess.run(
        ["pkexec", "nmcli", "con", "mod", con_name, "ipv4.method", "auto", "ipv4.addresses", "", "ipv4.gateway", "", "ipv4.dns", ""],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode != 0:
        return (False, res.stderr.strip() or "Failed to restore DHCP")
    subprocess.run(["pkexec", "nmcli", "con", "up", con_name], check=False)
    return (True, f"Automatic DHCP active on {con_name}")


def start_wifi_hotspot(ssid: str, password: str) -> tuple[bool, str]:
    if len(ssid.strip()) < 2:
        return (False, "Hotspot name must be at least 2 characters")
    if len(password) < 8:
        return (False, "Hotspot WPA2 password must be at least 8 characters")
    try:
        res = subprocess.run(
            ["nmcli", "dev", "wifi", "hotspot", "ifname", "wlan0", "ssid", ssid.strip(), "password", password],
            capture_output=True,
            text=True,
            check=False,
            timeout=15,
        )
        if res.returncode == 0:
            return (True, f"Hotspot '{ssid.strip()}' broadcasting on wlan0")
        return (False, (res.stderr or res.stdout).strip() or "Hotspot creation failed")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return (False, str(exc))


def stop_wifi_hotspot() -> tuple[bool, str]:
    res = subprocess.run(["nmcli", "con", "down", "Hotspot"], capture_output=True, text=True, check=False)
    if res.returncode == 0:
        return (True, "Hotspot stopped")
    return (False, "No active Hotspot connection")


def import_vpn_config(conf_path: Path) -> tuple[bool, str]:
    if not conf_path.exists() or not conf_path.is_file():
        return (False, f"File not found: {conf_path}")
    vpn_type = "openvpn" if conf_path.suffix.lower() == ".ovpn" else "wireguard"
    # Detect OpenVPN inside .conf files
    txt = conf_path.read_text(encoding="utf-8", errors="ignore")
    if "remote " in txt and "[Interface]" not in txt:
        vpn_type = "openvpn"
    res = subprocess.run(
        ["nmcli", "connection", "import", "type", vpn_type, "file", str(conf_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        return (True, f"Imported {vpn_type.upper()} profile from {conf_path.name}")
    return (False, (res.stderr or res.stdout).strip() or "VPN import failed")


def list_vpn_profiles() -> list[VpnProfile]:
    try:
        all_c = subprocess.run(
            ["nmcli", "-t", "-f", "NAME,TYPE,ACTIVE", "con", "show"],
            capture_output=True,
            text=True,
            check=True,
            timeout=3,
        ).stdout.splitlines()
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []
    vpns: list[VpnProfile] = []
    for ln in all_c:
        parts = ln.split(":")
        if len(parts) >= 3 and parts[1] in ("wireguard", "vpn"):
            vpns.append(VpnProfile(name=parts[0], vpn_type=parts[1], active=(parts[2] == "yes")))
    return vpns


def set_vpn_active(name: str, active: bool) -> tuple[bool, str]:
    res = subprocess.run(
        ["nmcli", "con", "up" if active else "down", name],
        capture_output=True,
        text=True,
        check=False,
        timeout=15,
    )
    if res.returncode == 0:
        return (True, f"VPN '{name}' {'connected' if active else 'disconnected'}")
    return (False, (res.stderr or res.stdout).strip() or "VPN state change failed")


# --- 2. Audio Output Switcher & Bluetooth ---

@dataclass(frozen=True)
class AudioSink:
    name: str
    description: str
    is_default: bool


@dataclass(frozen=True)
class BtDevice:
    mac: str
    name: str
    connected: bool


def list_audio_sinks() -> list[AudioSink]:
    try:
        default_sink = subprocess.run(
            ["pactl", "get-default-sink"], capture_output=True, text=True, check=False, timeout=2
        ).stdout.strip()
        full = subprocess.run(
            ["pactl", "list", "sinks"], capture_output=True, text=True, check=True, timeout=3
        ).stdout
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []

    sinks: list[AudioSink] = []
    cur_name = ""
    cur_desc = ""
    for line in full.splitlines():
        s = line.strip()
        if s.startswith("Name:"):
            if cur_name:
                sinks.append(AudioSink(cur_name, cur_desc or cur_name, cur_name == default_sink))
            cur_name = s.split(":", 1)[1].strip()
            cur_desc = ""
        elif s.startswith("Description:"):
            cur_desc = s.split(":", 1)[1].strip()
    if cur_name:
        sinks.append(AudioSink(cur_name, cur_desc or cur_name, cur_name == default_sink))
    return sinks


def set_default_audio_sink(sink_name: str) -> tuple[bool, str]:
    res = subprocess.run(["pactl", "set-default-sink", sink_name], capture_output=True, text=True, check=False)
    if res.returncode == 0:
        return (True, f"Audio output switched to {sink_name}")
    return (False, res.stderr.strip() or "Unable to switch audio output")


def get_volume() -> tuple[int, bool]:
    try:
        out = subprocess.run(
            ["pactl", "get-sink-volume", "@DEFAULT_SINK@"], capture_output=True, text=True, check=True, timeout=2
        ).stdout
        m = re.search(r"(\d+)%", out)
        vol = int(m.group(1)) if m else 70
        muted = "yes" in subprocess.run(
            ["pactl", "get-sink-mute", "@DEFAULT_SINK@"], capture_output=True, text=True, check=False, timeout=2
        ).stdout.lower()
        return (min(120, max(0, vol)), muted)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return (70, False)


def set_volume(pct: int, muted: bool | None = None) -> None:
    try:
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{max(0, min(120, int(pct)))}%"], check=False, timeout=2)
        if muted is not None:
            subprocess.run(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "1" if muted else "0"], check=False, timeout=2)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass


def scan_bluetooth_devices(rescan: bool = False) -> list[BtDevice]:
    try:
        subprocess.run(["rfkill", "unblock", "bluetooth"], check=False, timeout=2)
        subprocess.run(["bluetoothctl", "power", "on"], check=False, timeout=2)
        if rescan:
            subprocess.run(["bluetoothctl", "--timeout", "4", "scan", "on"], check=False, timeout=6)
        raw = subprocess.run(
            ["bluetoothctl", "devices"], capture_output=True, text=True, check=True, timeout=3
        ).stdout
        conn_raw = subprocess.run(
            ["bluetoothctl", "devices", "Connected"], capture_output=True, text=True, check=False, timeout=2
        ).stdout
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []

    connected_macs = {ln.split()[1] for ln in conn_raw.splitlines() if ln.startswith("Device ") and len(ln.split()) >= 2}
    devs: list[BtDevice] = []
    for ln in raw.splitlines():
        parts = ln.split(None, 2)
        if len(parts) >= 3 and parts[0] == "Device":
            devs.append(BtDevice(mac=parts[1], name=parts[2], connected=(parts[1] in connected_macs)))
    return devs


def toggle_bluetooth_device(mac: str, connect: bool) -> tuple[bool, str]:
    try:
        if connect:
            subprocess.run(["bluetoothctl", "pair", mac], check=False, timeout=10)
            subprocess.run(["bluetoothctl", "trust", mac], check=False, timeout=4)
            res = subprocess.run(["bluetoothctl", "connect", mac], capture_output=True, text=True, check=False, timeout=12)
        else:
            res = subprocess.run(["bluetoothctl", "disconnect", mac], capture_output=True, text=True, check=False, timeout=8)
        if res.returncode == 0:
            return (True, f"Bluetooth {mac} {'connected' if connect else 'disconnected'}")
        return (False, (res.stdout or res.stderr).strip().splitlines()[-1] if (res.stdout or res.stderr) else "Bluetooth action failed")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return (False, str(exc))


# --- 3. Display Modes, Scale, Rotation & Persistence ---

@dataclass(frozen=True)
class DisplayOutput:
    name: str
    modes: list[str]
    current_mode: str
    current_scale: float
    current_transform: str


def list_displays() -> list[DisplayOutput]:
    try:
        data: list[dict[str, Any]] = json.loads(
            subprocess.run(["wlr-randr", "--json"], capture_output=True, text=True, check=True, timeout=3).stdout
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        return [DisplayOutput("HDMI-A-1", ["1920x1080", "1280x720", "1024x600"], "1920x1080", 1.0, "normal")]

    outs: list[DisplayOutput] = []
    for item in data:
        if not item.get("enabled", True):
            continue
        modes_seen: list[str] = []
        cur_m = "1920x1080"
        for m in item.get("modes", []):
            res_str = f"{m['width']}x{m['height']}"
            if res_str not in modes_seen:
                modes_seen.append(res_str)
            if m.get("current"):
                cur_m = res_str
        outs.append(
            DisplayOutput(
                name=item.get("name", "HDMI-A-1"),
                modes=modes_seen[:10] or ["1920x1080"],
                current_mode=cur_m,
                current_scale=float(item.get("scale", 1.0)),
                current_transform=str(item.get("transform", "normal")),
            )
        )
    return outs or [DisplayOutput("HDMI-A-1", ["1920x1080", "1024x600"], "1920x1080", 1.0, "normal")]


def apply_display_live(output: str, mode: str, scale: float, transform: str) -> tuple[bool, str]:
    if transform not in ("normal", "90", "180", "270"):
        return (False, "Invalid rotation")
    cmd = ["wlr-randr", "--output", output, "--mode", mode, "--scale", f"{scale:.2f}", "--transform", transform]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=4)
        if res.returncode == 0:
            return (True, f"Applied {mode} @ {int(scale * 100)}%, rotation {transform}")
        return (False, res.stderr.strip() or "wlr-randr rejected mode")
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return (False, str(exc))


def persist_display_script(output: str, mode: str, scale: float, transform: str) -> None:
    DISPLAY_SCRIPT.parent.mkdir(parents=True, exist_ok=True)
    DISPLAY_SCRIPT.write_text(
        f"#!/bin/sh\nwlr-randr --output '{output}' --mode '{mode}' --scale '{scale:.2f}' --transform '{transform}'\n",
        encoding="utf-8",
    )
    DISPLAY_SCRIPT.chmod(0o755)


# --- 4. Pi Hardware Health, Plain-English Alerts, Toggles & 40-Pin GPIO ---

@dataclass(frozen=True)
class PiHealthReport:
    board: str
    kernel: str
    temp_c: float | None
    level: str  # ok | warn | crit
    headline: str
    detail: str
    states: dict[str, bool]


def read_pi_health() -> PiHealthReport:
    board = MODEL_PATH.read_text(encoding="utf-8", errors="ignore").strip("\x00\n ") if MODEL_PATH.exists() else "Raspberry Pi ARM64"
    temp_c = None
    if THERMAL_PATH.exists():
        try:
            temp_c = int(THERMAL_PATH.read_text(encoding="utf-8").strip()) / 1000.0
        except (OSError, ValueError):
            pass

    level = "ok"
    headline = "Power & Thermal Status: Healthy"
    detail = "5V rail is stable and CPU temperature is well below thermal limits."

    try:
        raw = subprocess.run(["vcgencmd", "get_throttled"], capture_output=True, text=True, check=True, timeout=2).stdout.strip()
        bits = int(raw.split("=")[-1], 16)
        if bits & 0x1:
            level = "crit"
            headline = "Undervoltage Active Now (< 4.63V)"
            detail = "Your power adapter or cable cannot supply enough current. Use an official 5V 3A (Pi 4) or 5V 5A (Pi 5) USB-C supply to avoid SD card corruption."
        elif bits & 0x6:
            level = "warn"
            headline = "CPU Thermal Throttling Active"
            detail = "The CPU reduced clock speed to cool down. Improve airflow or lower the PWM fan trigger temperature below."
        elif bits & (1 << 16):
            level = "warn"
            headline = "Past Undervoltage Detected Since Boot"
            detail = "Voltage dipped briefly earlier in this session. Unplug power-hungry USB drives or upgrade your USB-C power brick."
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        if temp_c is not None and temp_c >= 80:
            level = "crit"
            headline = f"High CPU Temperature ({temp_c:.1f}°C)"
            detail = "Board is running hot. Attach a heatsink or active fan."

    cfg_path = Path("/boot/firmware/config.txt") if Path("/boot/firmware/config.txt").exists() else Path("/boot/config.txt")
    cfg_lines = set()
    if cfg_path.exists():
        cfg_lines = {
            ln.strip()
            for ln in cfg_path.read_text(encoding="utf-8", errors="ignore").splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        }

    def _svc(u: str) -> bool:
        try:
            return subprocess.run(["systemctl", "is-active", "--quiet", u], check=False, timeout=2).returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False

    states = {
        "ssh": _svc("ssh.service"),
        "vnc": _svc("wayvnc.service"),
        "spi": bool({"dtparam=spi=on", "dtparam=spi"} & cfg_lines),
        "i2c": bool({"dtparam=i2c_arm=on", "dtparam=i2c_arm"} & cfg_lines),
        "uart": "enable_uart=1" in cfg_lines,
        "camera": "camera_auto_detect=1" in cfg_lines,
        "w1": "dtoverlay=w1-gpio" in cfg_lines,
        "pcie": bool({"dtparam=pciex1=on", "dtparam=pciex1"} & cfg_lines),
    }
    return PiHealthReport(board, platform.release(), temp_c, level, headline, detail, states)


def set_pi_toggle(key: str, enabled: bool) -> tuple[bool, str]:
    if key not in ALLOWED_PI_TOGGLES:
        raise ValueError(f"Unsupported Pi toggle: {key}")
    res = subprocess.run(
        ["pkexec", "/usr/local/libexec/berry-hw-helper", key, "enable" if enabled else "disable"],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        note = " (reboot to apply)" if key not in ("ssh", "vnc") else ""
        return (True, f"{key.upper()} {'enabled' if enabled else 'disabled'}{note}")
    return (False, res.stderr.strip() or "Authentication cancelled")


def set_fan_temp(temp_c: int) -> tuple[bool, str]:
    if temp_c not in (60, 70, 80):
        raise ValueError("Fan threshold must be 60, 70, or 80")
    res = subprocess.run(
        ["pkexec", "/usr/local/libexec/berry-hw-helper", "fan", str(temp_c)],
        capture_output=True,
        text=True,
        check=False,
    )
    if res.returncode == 0:
        return (True, f"Fan threshold set to {temp_c}°C (reboot to apply)")
    return (False, res.stderr.strip() or "Authentication cancelled")


# Compact 40-Pin GPIO tuples: (physical, short, label, bcm_or_none, css_class)
GPIO_40_HEADER: tuple[tuple[int, str, str, int | None, str], ...] = (
    (1, "3.3V", "3V3 Power", None, "gpio-3v3"),     (2, "5.0V", "5V Power", None, "gpio-5v"),
    (3, "SDA1", "GPIO 2 (I2C1)", 2, "gpio-i2c"),    (4, "5.0V", "5V Power", None, "gpio-5v"),
    (5, "SCL1", "GPIO 3 (I2C1)", 3, "gpio-i2c"),    (6, "GND", "Ground", None, "gpio-gnd"),
    (7, "GP04", "GPIO 4 (1-Wire)", 4, "gpio-io"),   (8, "TXD0", "GPIO 14 (UART)", 14, "gpio-uart"),
    (9, "GND", "Ground", None, "gpio-gnd"),         (10, "RXD0", "GPIO 15 (UART)", 15, "gpio-uart"),
    (11, "GP17", "GPIO 17", 17, "gpio-io"),         (12, "PWM0", "GPIO 18 (PWM0)", 18, "gpio-pwm"),
    (13, "GP27", "GPIO 27", 27, "gpio-io"),         (14, "GND", "Ground", None, "gpio-gnd"),
    (15, "GP22", "GPIO 22", 22, "gpio-io"),         (16, "GP23", "GPIO 23", 23, "gpio-io"),
    (17, "3.3V", "3V3 Power", None, "gpio-3v3"),    (18, "GP24", "GPIO 24", 24, "gpio-io"),
    (19, "MOSI", "GPIO 10 (SPI0)", 10, "gpio-spi"), (20, "GND", "Ground", None, "gpio-gnd"),
    (21, "MISO", "GPIO 9 (SPI0)", 9, "gpio-spi"),   (22, "GP25", "GPIO 25", 25, "gpio-io"),
    (23, "SCLK", "GPIO 11 (SPI0)", 11, "gpio-spi"), (24, "CE0", "GPIO 8 (SPI0)", 8, "gpio-spi"),
    (25, "GND", "Ground", None, "gpio-gnd"),        (26, "CE1", "GPIO 7 (SPI0)", 7, "gpio-spi"),
    (27, "IDSD", "GPIO 0 (HAT)", 0, "gpio-i2c"),    (28, "IDSC", "GPIO 1 (HAT)", 1, "gpio-i2c"),
    (29, "GP05", "GPIO 5", 5, "gpio-io"),           (30, "GND", "Ground", None, "gpio-gnd"),
    (31, "GP06", "GPIO 6", 6, "gpio-io"),           (32, "PWM0", "GPIO 12 (PWM0)", 12, "gpio-pwm"),
    (33, "PWM1", "GPIO 13 (PWM1)", 13, "gpio-pwm"), (34, "GND", "Ground", None, "gpio-gnd"),
    (35, "MISO1", "GPIO 19 (SPI1)", 19, "gpio-spi"),(36, "GP16", "GPIO 16", 16, "gpio-io"),
    (37, "GP26", "GPIO 26", 26, "gpio-io"),         (38, "MOSI1", "GPIO 20 (SPI1)", 20, "gpio-spi"),
    (39, "GND", "Ground", None, "gpio-gnd"),        (40, "SCLK1", "GPIO 21 (SPI1)", 21, "gpio-spi"),
)


def poll_gpio_pinctrl() -> dict[int, str]:
    states: dict[int, str] = {}
    try:
        out = subprocess.run(["pinctrl", "get"], capture_output=True, text=True, check=True, timeout=3).stdout
        for ln in out.splitlines():
            if ":" in ln:
                left, right = ln.split(":", 1)
                if left.strip().isdigit():
                    low = right.lower()
                    mode = "IN" if low.strip().startswith("ip") else ("OUT" if low.strip().startswith("op") else "ALT")
                    lvl = "HI" if "| hi" in low else ("LO" if "| lo" in low else "--")
                    states[int(left.strip())] = f"{mode} {lvl}"
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        pass
    return states


# --- 5. Streaming 1-Click System Updater & Cleaner ---

def stream_helper_task(action: str, on_line: Callable[[str], None]) -> tuple[bool, str]:
    if action not in ("sys-update", "sys-clean"):
        raise ValueError(f"Invalid updater action: {action}")
    try:
        proc = subprocess.Popen(
            ["pkexec", "/usr/local/libexec/berry-hw-helper", action],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            on_line(line.rstrip("\n"))
        rc = proc.wait()
        if rc == 0:
            return (True, "All packages updated cleanly" if action == "sys-update" else "System cache & unused packages cleaned")
        return (False, f"Operation exited with code {rc}")
    except FileNotFoundError as exc:
        return (False, str(exc))

"""Hardware telemetry, network status, display scaling, and interface toggles."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

THERMAL_ZONE_PATH = Path("/sys/class/thermal/thermal_zone0/temp")
CONFIG_TXT_PATH = Path("/boot/firmware/config.txt")
MODEL_PATH = Path("/proc/device-tree/model")
ALLOWED_INTERFACES = frozenset({"ssh", "vnc", "i2c", "spi", "pcie"})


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
    cpu_temp_c: float | None
    throttle: ThrottleStatus | None
    interfaces: dict[str, bool]


def read_board_model() -> str:
    if MODEL_PATH.exists():
        return MODEL_PATH.read_text(encoding="utf-8", errors="ignore").strip("\x00\n ")
    return "Raspberry Pi (Simulated / Non-Pi Host)"


def read_cpu_temp_c() -> float | None:
    if not THERMAL_ZONE_PATH.exists():
        return None
    try:
        return int(THERMAL_ZONE_PATH.read_text(encoding="utf-8").strip()) / 1000.0
    except (OSError, ValueError):
        return None


def read_throttle_status() -> ThrottleStatus | None:
    try:
        out = subprocess.run(
            ["vcgencmd", "get_throttled"],
            capture_output=True,
            text=True,
            check=True,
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
    except (FileNotFoundError, subprocess.CalledProcessError, ValueError):
        return None


def _is_systemd_active(unit: str) -> bool:
    try:
        res = subprocess.run(["systemctl", "is-active", "--quiet", unit], check=False)
        return res.returncode == 0
    except FileNotFoundError:
        return False


def _config_param_enabled(param: str) -> bool:
    if not CONFIG_TXT_PATH.exists():
        return False
    lines = CONFIG_TXT_PATH.read_text(encoding="utf-8", errors="ignore").splitlines()
    target = f"{param}=on"
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if stripped == target or stripped == param:
            return True
    return False


def read_interface_states() -> dict[str, bool]:
    return {
        "ssh": _is_systemd_active("ssh.service"),
        "vnc": _is_systemd_active("wayvnc.service"),
        "i2c": _config_param_enabled("dtparam=i2c_arm"),
        "spi": _config_param_enabled("dtparam=spi"),
        "pcie": _config_param_enabled("dtparam=pciex1"),
    }


def set_interface(interface: str, enabled: bool) -> bool:
    """Toggle an allowlisted hardware interface via PolicyKit helper."""
    if interface not in ALLOWED_INTERFACES:
        raise ValueError(f"Interface not allowlisted: {interface}")
    state = "enable" if enabled else "disable"
    try:
        res = subprocess.run(
            ["pkexec", "/usr/local/libexec/berry-hw-helper", interface, state],
            check=False,
        )
        return res.returncode == 0
    except FileNotFoundError:
        return False


def read_wifi_networks() -> list[tuple[str, str, str]]:
    """Return list of (ssid, signal, security) from nmcli."""
    try:
        res = subprocess.run(
            ["nmcli", "-t", "-f", "SSID,SIGNAL,SECURITY", "dev", "wifi", "list"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return []

    seen: set[str] = set()
    networks: list[tuple[str, str, str]] = []
    for line in res.stdout.splitlines():
        parts = line.split(":")
        if len(parts) < 3:
            continue
        ssid, signal, security = parts[0].strip(), parts[1].strip(), parts[2].strip()
        if not ssid or ssid in seen:
            continue
        seen.add(ssid)
        networks.append((ssid, signal, security or "Open"))
    return networks


def get_hardware_snapshot() -> HardwareSnapshot:
    return HardwareSnapshot(
        board_model=read_board_model(),
        cpu_temp_c=read_cpu_temp_c(),
        throttle=read_throttle_status(),
        interfaces=read_interface_states(),
    )

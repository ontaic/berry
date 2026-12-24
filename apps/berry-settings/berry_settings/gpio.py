"""Interactive 40-pin Raspberry Pi GPIO header model and live state reader."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class HeaderPin:
    physical: int
    label: str
    bcm: int | None
    kind: str  # power | ground | gpio | i2c | spi | uart | pwm | id_eeprom


# Standard 40-pin Raspberry Pi header (physical pins 1..40)
HEADER_40_PIN: tuple[HeaderPin, ...] = (
    HeaderPin(1, "3V3", None, "power"),
    HeaderPin(2, "5V", None, "power"),
    HeaderPin(3, "GPIO2 (SDA1)", 2, "i2c"),
    HeaderPin(4, "5V", None, "power"),
    HeaderPin(5, "GPIO3 (SCL1)", 3, "i2c"),
    HeaderPin(6, "GND", None, "ground"),
    HeaderPin(7, "GPIO4", 4, "gpio"),
    HeaderPin(8, "GPIO14 (TXD)", 14, "uart"),
    HeaderPin(9, "GND", None, "ground"),
    HeaderPin(10, "GPIO15 (RXD)", 15, "uart"),
    HeaderPin(11, "GPIO17", 17, "gpio"),
    HeaderPin(12, "GPIO18 (PWM0)", 18, "pwm"),
    HeaderPin(13, "GPIO27", 27, "gpio"),
    HeaderPin(14, "GND", None, "ground"),
    HeaderPin(15, "GPIO22", 22, "gpio"),
    HeaderPin(16, "GPIO23", 23, "gpio"),
    HeaderPin(17, "3V3", None, "power"),
    HeaderPin(18, "GPIO24", 24, "gpio"),
    HeaderPin(19, "GPIO10 (MOSI)", 10, "spi"),
    HeaderPin(20, "GND", None, "ground"),
    HeaderPin(21, "GPIO9 (MISO)", 9, "spi"),
    HeaderPin(22, "GPIO25", 25, "gpio"),
    HeaderPin(23, "GPIO11 (SCLK)", 11, "spi"),
    HeaderPin(24, "GPIO8 (CE0)", 8, "spi"),
    HeaderPin(25, "GND", None, "ground"),
    HeaderPin(26, "GPIO7 (CE1)", 7, "spi"),
    HeaderPin(27, "ID_SD", 0, "id_eeprom"),
    HeaderPin(28, "ID_SC", 1, "id_eeprom"),
    HeaderPin(29, "GPIO5", 5, "gpio"),
    HeaderPin(30, "GND", None, "ground"),
    HeaderPin(31, "GPIO6", 6, "gpio"),
    HeaderPin(32, "GPIO12 (PWM0)", 12, "pwm"),
    HeaderPin(33, "GPIO13 (PWM1)", 13, "pwm"),
    HeaderPin(34, "GND", None, "ground"),
    HeaderPin(35, "GPIO19 (MISO1)", 19, "spi"),
    HeaderPin(36, "GPIO16", 16, "gpio"),
    HeaderPin(37, "GPIO26", 26, "gpio"),
    HeaderPin(38, "GPIO20 (MOSI1)", 20, "spi"),
    HeaderPin(39, "GND", None, "ground"),
    HeaderPin(40, "GPIO21 (SCLK1)", 21, "spi"),
)


def read_live_gpio_states() -> dict[int, str]:
    """Query live pin function/level via `pinctrl get` (Pi 3/4/5 compatible)."""
    states: dict[int, str] = {}
    try:
        res = subprocess.run(
            ["pinctrl", "get"],
            capture_output=True,
            text=True,
            check=True,
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return states

    for line in res.stdout.splitlines():
        parts = line.split(":")
        if len(parts) < 2:
            continue
        try:
            bcm = int(parts[0].strip())
        except ValueError:
            continue
        states[bcm] = parts[1].strip()
    return states

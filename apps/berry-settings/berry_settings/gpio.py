"""Compact 40-pin Raspberry Pi GPIO header model with parsed live IN/OUT/PWM & HIGH/LOW states."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class HeaderPin:
    physical: int
    short: str
    label: str
    bcm: int | None
    kind: str  # power_5v | power_3v3 | ground | gpio | i2c | spi | uart | pwm | id_eeprom
    notes: str

    @property
    def css_class(self) -> str:
        mapping = {
            "power_5v": "gpio-5v",
            "power_3v3": "gpio-3v3",
            "ground": "gpio-gnd",
            "i2c": "gpio-i2c",
            "spi": "gpio-spi",
            "uart": "gpio-uart",
            "pwm": "gpio-pwm",
            "id_eeprom": "gpio-i2c",
            "gpio": "gpio-io",
        }
        return mapping.get(self.kind, "gpio-io")


@dataclass(frozen=True)
class PinLiveState:
    mode: str   # IN | OUT | ALT | PWM
    level: str  # HIGH | LOW | --
    raw: str


HEADER_40_PIN: tuple[HeaderPin, ...] = (
    HeaderPin(1, "3.3V", "3V3 Power", None, "power_3v3", "3.3V regulated rail (~500mA shared max)."),
    HeaderPin(2, "5.0V", "5V Power", None, "power_5v", "5.0V direct USB-C input rail."),
    HeaderPin(3, "SDA1", "GPIO 2 (SDA1)", 2, "i2c", "I2C1 Data (fixed 1.8k pull-up to 3.3V)."),
    HeaderPin(4, "5.0V", "5V Power", None, "power_5v", "5.0V direct USB-C input rail."),
    HeaderPin(5, "SCL1", "GPIO 3 (SCL1)", 3, "i2c", "I2C1 Clock (fixed 1.8k pull-up to 3.3V)."),
    HeaderPin(6, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(7, "GP04", "GPIO 4 (1-Wire)", 4, "gpio", "GPCLK0 / default 1-Wire pin. 3.3V max."),
    HeaderPin(8, "TXD0", "GPIO 14 (TXD)", 14, "uart", "UART0 Transmit (3.3V TTL)."),
    HeaderPin(9, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(10, "RXD0", "GPIO 15 (RXD)", 15, "uart", "UART0 Receive (3.3V TTL only!)."),
    HeaderPin(11, "GP17", "GPIO 17", 17, "gpio", "3.3V digital I/O."),
    HeaderPin(12, "PWM0", "GPIO 18 (PWM0)", 18, "pwm", "Hardware PWM0 / I2S PCM_CLK."),
    HeaderPin(13, "GP27", "GPIO 27", 27, "gpio", "3.3V digital I/O."),
    HeaderPin(14, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(15, "GP22", "GPIO 22", 22, "gpio", "3.3V digital I/O."),
    HeaderPin(16, "GP23", "GPIO 23", 23, "gpio", "3.3V digital I/O."),
    HeaderPin(17, "3.3V", "3V3 Power", None, "power_3v3", "3.3V regulated rail."),
    HeaderPin(18, "GP24", "GPIO 24", 24, "gpio", "3.3V digital I/O."),
    HeaderPin(19, "MOSI", "GPIO 10 (MOSI)", 10, "spi", "SPI0 Master Out Slave In."),
    HeaderPin(20, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(21, "MISO", "GPIO 9 (MISO)", 9, "spi", "SPI0 Master In Slave Out."),
    HeaderPin(22, "GP25", "GPIO 25", 25, "gpio", "3.3V digital I/O."),
    HeaderPin(23, "SCLK", "GPIO 11 (SCLK)", 11, "spi", "SPI0 Serial Clock."),
    HeaderPin(24, "CE0", "GPIO 8 (CE0)", 8, "spi", "SPI0 Chip Enable 0."),
    HeaderPin(25, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(26, "CE1", "GPIO 7 (CE1)", 7, "spi", "SPI0 Chip Enable 1."),
    HeaderPin(27, "IDSD", "GPIO 0 (ID_SD)", 0, "id_eeprom", "HAT EEPROM I2C Data."),
    HeaderPin(28, "IDSC", "GPIO 1 (ID_SC)", 1, "id_eeprom", "HAT EEPROM I2C Clock."),
    HeaderPin(29, "GP05", "GPIO 5", 5, "gpio", "3.3V digital I/O."),
    HeaderPin(30, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(31, "GP06", "GPIO 6", 6, "gpio", "3.3V digital I/O."),
    HeaderPin(32, "PWM0", "GPIO 12 (PWM0)", 12, "pwm", "Hardware PWM0."),
    HeaderPin(33, "PWM1", "GPIO 13 (PWM1)", 13, "pwm", "Hardware PWM1."),
    HeaderPin(34, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(35, "MISO1", "GPIO 19 (MISO1)", 19, "spi", "SPI1 MISO / PCM_FS."),
    HeaderPin(36, "GP16", "GPIO 16", 16, "gpio", "3.3V digital I/O."),
    HeaderPin(37, "GP26", "GPIO 26", 26, "gpio", "3.3V digital I/O."),
    HeaderPin(38, "MOSI1", "GPIO 20 (MOSI1)", 20, "spi", "SPI1 MOSI / PCM_DIN."),
    HeaderPin(39, "GND", "GND", None, "ground", "0V Ground."),
    HeaderPin(40, "SCLK1", "GPIO 21 (SCLK1)", 21, "spi", "SPI1 SCLK / PCM_DOUT."),
)


def parse_pinctrl_line(right_side: str) -> PinLiveState:
    """Parse pinctrl output like 'ip    pd | lo // GPIO17 = input' or 'op dh | hi'."""
    low = right_side.lower()
    if "pwm" in low:
        mode = "PWM"
    elif low.startswith("ip") or "= input" in low or "fsel=0" in low:
        mode = "IN"
    elif low.startswith("op") or "= output" in low or "fsel=1" in low:
        mode = "OUT"
    else:
        mode = "ALT"

    if "| hi" in low or "level=1" in low:
        level = "HIGH"
    elif "| lo" in low or "level=0" in low:
        level = "LOW"
    else:
        level = "--"
    return PinLiveState(mode=mode, level=level, raw=right_side.strip())


def read_live_gpio_states() -> dict[int, PinLiveState]:
    states: dict[int, PinLiveState] = {}
    for cmd in (["pinctrl", "get"], ["raspi-gpio", "get"]):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=3)
            for line in res.stdout.splitlines():
                s = line.strip()
                if s.startswith("GPIO ") and ":" in s:
                    left, right = s.split(":", 1)
                    num = left.replace("GPIO", "").strip()
                    if num.isdigit():
                        states[int(num)] = parse_pinctrl_line(right)
                elif ":" in s:
                    left, right = s.split(":", 1)
                    num = left.strip()
                    if num.isdigit():
                        states[int(num)] = parse_pinctrl_line(right)
            if states:
                break
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
    return states

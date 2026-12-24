"""Interactive 40-pin Raspberry Pi GPIO header model and live state reader."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass(frozen=True)
class HeaderPin:
    physical: int
    label: str
    bcm: int | None
    kind: str  # power_5v | power_3v3 | ground | gpio | i2c | spi | uart | pwm | id_eeprom
    notes: str

    @property
    def css_class(self) -> str:
        mapping = {
            "power_5v": "gpio-power-5v",
            "power_3v3": "gpio-power-3v3",
            "ground": "gpio-ground",
            "i2c": "gpio-i2c",
            "spi": "gpio-spi",
            "uart": "gpio-uart",
            "pwm": "gpio-pwm",
            "id_eeprom": "gpio-i2c",
            "gpio": "gpio-general",
        }
        return mapping.get(self.kind, "gpio-general")


HEADER_40_PIN: tuple[HeaderPin, ...] = (
    HeaderPin(1, "3V3 Power", None, "power_3v3", "Regulated 3.3V rail (max ~500mA shared)."),
    HeaderPin(2, "5V Power", None, "power_5v", "Direct 5V rail from USB-C power input."),
    HeaderPin(3, "GPIO 2 (SDA1)", 2, "i2c", "I2C1 Data with fixed 1.8kOhm pull-up to 3.3V."),
    HeaderPin(4, "5V Power", None, "power_5v", "Direct 5V rail from USB-C power input."),
    HeaderPin(5, "GPIO 3 (SCL1)", 3, "i2c", "I2C1 Clock with fixed 1.8kOhm pull-up to 3.3V."),
    HeaderPin(6, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(7, "GPIO 4 (GPCLK0)", 4, "gpio", "Default 1-Wire data pin (dtoverlay=w1-gpio). 3.3V logic only."),
    HeaderPin(8, "GPIO 14 (TXD)", 14, "uart", "Primary UART Transmit. Enable UART in Hardware Hub."),
    HeaderPin(9, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(10, "GPIO 15 (RXD)", 15, "uart", "Primary UART Receive. Never feed 5V TTL directly!"),
    HeaderPin(11, "GPIO 17", 17, "gpio", "General purpose 3.3V digital I/O (SPI1 CE1 alt)."),
    HeaderPin(12, "GPIO 18 (PWM0)", 18, "pwm", "Hardware PWM0 / PCM_CLK (I2S audio clock)."),
    HeaderPin(13, "GPIO 27", 27, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(14, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(15, "GPIO 22", 22, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(16, "GPIO 23", 23, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(17, "3V3 Power", None, "power_3v3", "Regulated 3.3V rail."),
    HeaderPin(18, "GPIO 24", 24, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(19, "GPIO 10 (MOSI)", 10, "spi", "SPI0 Master Out Slave In. Enable SPI in Hardware Hub."),
    HeaderPin(20, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(21, "GPIO 9 (MISO)", 9, "spi", "SPI0 Master In Slave Out."),
    HeaderPin(22, "GPIO 25", 25, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(23, "GPIO 11 (SCLK)", 11, "spi", "SPI0 Serial Clock."),
    HeaderPin(24, "GPIO 8 (CE0)", 8, "spi", "SPI0 Chip Enable 0."),
    HeaderPin(25, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(26, "GPIO 7 (CE1)", 7, "spi", "SPI0 Chip Enable 1."),
    HeaderPin(27, "ID_SD (GPIO 0)", 0, "id_eeprom", "Reserved for HAT ID EEPROM I2C Data."),
    HeaderPin(28, "ID_SC (GPIO 1)", 1, "id_eeprom", "Reserved for HAT ID EEPROM I2C Clock."),
    HeaderPin(29, "GPIO 5", 5, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(30, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(31, "GPIO 6", 6, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(32, "GPIO 12 (PWM0)", 12, "pwm", "Hardware PWM0 channel."),
    HeaderPin(33, "GPIO 13 (PWM1)", 13, "pwm", "Hardware PWM1 channel."),
    HeaderPin(34, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(35, "GPIO 19 (MISO1)", 19, "spi", "SPI1 MISO / PCM_FS."),
    HeaderPin(36, "GPIO 16", 16, "gpio", "General purpose 3.3V digital I/O (SPI1 CE2 alt)."),
    HeaderPin(37, "GPIO 26", 26, "gpio", "General purpose 3.3V digital I/O."),
    HeaderPin(38, "GPIO 20 (MOSI1)", 20, "spi", "SPI1 MOSI / PCM_DIN."),
    HeaderPin(39, "GND", None, "ground", "System Ground (0V)."),
    HeaderPin(40, "GPIO 21 (SCLK1)", 21, "spi", "SPI1 SCLK / PCM_DOUT."),
)


def read_live_gpio_states() -> dict[int, str]:
    """Query live pin function/level via `pinctrl get` (Pi 3/4/5 Bookworm standard)."""
    states: dict[int, str] = {}
    for cmd in (["pinctrl", "get"], ["raspi-gpio", "get"]):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=3)
            for line in res.stdout.splitlines():
                line_s = line.strip()
                if line_s.startswith("GPIO "):
                    # raspi-gpio format: "GPIO 2: level=1 fsel=4 alt=0 func=SDA1 pull=UP"
                    parts = line_s.split(":", 1)
                    num_str = parts[0].replace("GPIO", "").strip()
                    if num_str.isdigit() and len(parts) == 2:
                        states[int(num_str)] = parts[1].strip()
                elif ":" in line_s:
                    # pinctrl format: " 2: a0    pu | hi // SDA1/GPIO2 = SDA1"
                    left, right = line_s.split(":", 1)
                    left_num = left.strip()
                    if left_num.isdigit():
                        states[int(left_num)] = right.strip()
            if states:
                break
        except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            continue
    return states

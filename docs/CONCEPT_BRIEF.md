# Berry by Ontaic — Concept Brief

## Ontaic

Ontaic is a small tech studio with a simple rule: take good hardware and software that feel clunky, and strip out everything that gets in the way.

Berry is Release #01. It sets the visual standard, code quality, and tone for everything we ship next.

## Why Berry

Raspberry Pi hardware is great. Stock Raspberry Pi OS gets the job done, but it feels stitched together from ten different eras:

- Settings live in four separate apps plus `raspi-config` in the terminal.
- GTK themes, icons, and borders clash across windows.
- 5"-7" touchscreens are cramped and hard to tap.
- The default software manager looks like a raw package table from 1998.

Berry fixes those five things on top of standard Debian / Raspberry Pi OS Lite, keeping idle RAM low and leaving every config file open for users to customize.

## Five Pillars

| Area | Stock Pain | Berry Fix |
| :--- | :--- | :--- |
| **Visuals** | Mixed toolkits, dated borders, manual dark mode tweaks, tiny UI on small screens. | Flat dark theme, one accent color, unified vector icons, automatic scaling from 5"-7" touch up to 4K. |
| **Settings & Hardware Hub** | Four settings menus plus `raspi-config`. | One searchable Settings app with live CPU temp, undervoltage alerts, one-click SSH/VNC/I2C/SPI/PCIe switches, and a 40-pin GPIO viewer. |
| **First-Boot Modes** | One layout forced onto beginners, daily users, and hardware devs. | Pick Beginner, Desktop, or Maker on first boot, or switch later in Settings. |
| **App Store** | Raw package lists with no context. | Clean cards, plain-English summaries, APT + Flatpak installs, and per-Pi compatibility badges. |
| **Performance** | Heavy desktops chew through RAM on older boards. | `labwc` Wayland compositor with subtle motion on Pi 4/5 that turns off automatically on Pi 3 and Zero 2 W. |

## Legal Guardrails

- Present the project as **Berry by Ontaic** with a geometric mark.
- Never put "Raspberry" or "Pi" in the product name, company name, or domain. Use it only for compatibility ("for Raspberry Pi").
- Include `Raspberry Pi is a trademark of Raspberry Pi Ltd` in the GitHub README and site footer.
- Build on Raspberry Pi OS Lite / Debian, strip proprietary bundled apps, and keep all custom and modified GPL code public on GitHub.

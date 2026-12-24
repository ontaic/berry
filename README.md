# Berry by Ontaic

A lightweight, zero-terminal-required Wayland desktop environment for Raspberry Pi (Debian ARM64).

Built strictly on native Wayland components (`labwc`, `waybar`, `fuzzel`, `mako`, `foot`, `thunar`) and two modular GTK4 tools (**Control Center** and **1-Click App Store**) that read from a single color/typography file: [`theme/tokens.css`](theme/tokens.css).

---

## Install on Raspberry Pi OS (ARM64)

```bash
git clone https://github.com/ontaic/berry.git
cd berry
./install.sh
sudo reboot
```

`install.sh` backs up any existing `~/.config/` folders to `~/.config/berry-backup-<timestamp>/`, installs the Wayland packages, and symlinks `config/*` and `theme/tokens.css` directly into `~/.config/` so `git pull` updates your desktop immediately.

---

## What It Solves Without Touching the Terminal

1. **1-Click App Store (`berry-store`)**: Wraps Debian `apt` and Flathub ARM64 behind plain `Install`, `Update`, and `Remove` buttons with human-readable descriptions and a live progress bar (zero Ubuntu Snap bloat).
2. **Zero-Pain Network Manager (`berry-control-center --tab network`)**: Simultaneous Ethernet + Wi-Fi status, 1-click **Disable Wi-Fi Power Saving** toggle, Static IPv4 + DHCP restore, 1-click Wi-Fi Hotspot creation, and WireGuard/OpenVPN `.conf` import.
3. **Hardware, Audio & Display Hub**:
   - Instant PipeWire/PulseAudio output switcher (HDMI / 3.5mm / USB / Bluetooth) + Bluetooth pairing.
   - Display resolution, scaling (`100%`–`200%`), and rotation (`0°/90°/180°/270°`) with a **10-second auto-revert safety timer**.
   - 1-click On-Screen Keyboard (`wvkbd`), Pi bus switches (`SSH`, `VNC`, `SPI`, `I2C`, `UART`, `Camera`, `Fan`), plain-English undervoltage alerts, and a 40-pin live GPIO viewer.
4. **1-Click System Updater & Cleaner**: Single button in Control Center running `apt` + `flatpak` upgrades and cache cleanup with a progress bar and expandable log.
5. **Live Customization**: Switch Dark / OLED / Light themes, custom `#HEX` accent color, Top/Bottom panel position, Compact/Touch sizing, and top-bar telemetry modules live without rebooting.

---

## Modular Layout

```text
berry/
├── theme/tokens.css        # Single Source of Truth (@define-color tokens)
├── config/
│   ├── labwc/              # rc.xml, themerc, menu.xml, autostart
│   ├── waybar/             # config.jsonc + GTK3-safe style.css
│   ├── fuzzel/             # fuzzel.ini
│   ├── mako/               # config
│   ├── foot/               # foot.ini
│   └── gtk-3.0 / gtk-4.0/  # Flat GTK3 (Thunar) & GTK4 overrides
├── apps/
│   ├── control-center/     # Unified Settings GUI + Quick Drawer
│   └── app-store/          # 1-Click App Store + curated apps.json
├── scripts/                # Telemetry, workspace, OSK, live theme reload, PolicyKit helper
└── install.sh              # Idempotent installer + safe backup & symlinker
```

---

## License & Trademarks

Licensed under GPL-3.0-or-later (see [LICENSE](LICENSE)).

Berry by Ontaic is an independent open-source project by Ontaic and is not affiliated with or endorsed by Raspberry Pi Ltd.

Raspberry Pi is a trademark of Raspberry Pi Ltd

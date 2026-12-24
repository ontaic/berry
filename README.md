# Berry by Ontaic

A fast, clean Linux desktop for Raspberry Pi. Built on Raspberry Pi OS Lite, `labwc`, and plain-text configs you can actually read and edit.

Stock Raspberry Pi OS works fine, until you try to live in it. Settings are split across four apps and a terminal menu. Half the UI is light, half is dark. Plug in a 7-inch touchscreen and buttons turn into tiny targets you can barely tap.

We built Berry to fix those daily paper cuts without turning the OS into a heavy, locked-down black box. Every config is a normal file in `~/.config/`. Change whatever you want.

---

## What Berry changes

- **One visual system**: Dark by default, flat 1px borders, one accent color (`#FF2E63`), `Inter` + `JetBrains Mono`, and automatic display scaling from 5"-7" touchscreens up to 4K monitors.
- **One Settings app + Hardware Hub**: Searchable settings with live CPU temp, undervoltage/throttling warnings, one-click switches for SSH, VNC, I2C, SPI, and PCIe, plus an interactive 40-pin GPIO viewer.
- **Three first-boot modes**: Pick **Beginner** (larger dock, guardrails), **Desktop** (clean daily driver), or **Maker** (minimal bar, animations off, terminal ready). Switch anytime in Settings.
- **Readable App Store**: Plain descriptions, one-click installs across APT and Flatpak, and honest compatibility tags per Pi model (Pi 5, Pi 4, Pi 3, Zero 2 W).
- **Light on RAM**: Runs on `labwc` (Wayland) and GTK4. Animations turn on for Pi 4/5 and stay off automatically on older or low-RAM boards.

---

## Try it on a Raspberry Pi (fast dev path)

Start with a fresh **Raspberry Pi OS Lite (64-bit)** SD card, boot your Pi, and run:

```bash
git clone https://github.com/ontaic/berry.git
cd berry
sudo ./scripts/install-on-pi.sh
```

Reboot when it finishes. That installs the Wayland stack, `greetd` session, Berry themes, services, and apps straight onto your Pi in a few minutes.

---

## Build a flashable `.img.xz` image

Berry images are built with Raspberry Pi's official open-source [`pi-gen`](https://github.com/RPi-Distro/pi-gen) tool on top of Raspberry Pi OS Lite (`stage0` -> `stage1` -> `stage2` -> `stage-berry`). Proprietary bundled apps are stripped out, and nothing is hidden behind pre-baked binary blobs.

- **On GitHub**: Trigger the **Build Berry OS Image** workflow in the Actions tab to compile a fresh ARM64 `.img.xz` artifact.
- **Locally (Linux / WSL2 + Docker)**:

```bash
chmod +x build/scripts/build-image.sh
./build/scripts/build-image.sh
```

---

## Repo layout

```text
berry/
├── apps/
│   ├── berry-settings/   # Unified Settings, Hardware Hub, and 40-pin GPIO viewer
│   ├── berry-firstboot/  # First-boot persona picker (Beginner / Desktop / Maker)
│   └── berry-store/      # Curated App Store + JSON catalog
├── os/
│   ├── greetd/           # Boot-to-Wayland session config
│   ├── labwc/            # Compositor config, autostart, dark window theme
│   ├── waybar/           # Top bar config and CSS (with per-persona variants)
│   ├── profiles/         # Beginner, Desktop, and Maker JSON profiles
│   ├── theme/gtk4/       # System-wide GTK4/libadwaita dark CSS
│   ├── plymouth/         # Dark boot splash
│   └── services/         # Auto-scaling, board perf tier, PolicyKit hardware helper
├── build/
│   ├── pi-gen/           # Custom pi-gen stage (stage-berry)
│   └── scripts/          # Local pi-gen build wrapper
├── scripts/              # Live Pi installer (install-on-pi.sh)
├── design/               # tokens.json shared across OS UI and web
├── docs/                 # Architecture, design system, concept brief
└── tests/                # Unit tests for hardware, GPIO, scaling, store, personas
```

---

## Security & hackability

- **No default passwords, SSH off by default**: Images do not ship with hardcoded login credentials or an open SSH port.
- **Least privilege**: UI apps run as your normal user. Hardware toggles go through a small, allowlist-only PolicyKit helper (`/usr/local/libexec/berry-hw-helper`) that validates every argument before touching `/boot/firmware/config.txt` or `systemctl`.
- **No magic lock-in**: Persona switches write standard config files to `~/.config/berry/`, `~/.config/labwc/`, and `~/.config/waybar/`. Edit them with any text editor.

---

## License & Trademarks

All custom Berry code is licensed under GPL-3.0-or-later (see [LICENSE](LICENSE)). Modified GPL components remain public in this repository.

Berry by Ontaic is an independent project by Ontaic and is not affiliated with or endorsed by Raspberry Pi Ltd.

Raspberry Pi is a trademark of Raspberry Pi Ltd

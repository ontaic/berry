# Berry by Ontaic — Architecture

## Design Rules

1. **Wayland, not Electron**: Everything runs on `labwc` (wlroots), `waybar`, `fuzzel`, `foot`, and Python GTK4/libadwaita apps. No 300 MB browser runtimes just to toggle I2C.
2. **Adapt to the board**: Scripts inspect `/proc/device-tree/model`, `/proc/meminfo`, and `wlr-randr --json` so a Pi 5 on a 4K monitor and a Pi 3 on a 7" touchscreen both behave properly out of the box.
3. **Strict privilege boundary**: Desktop apps never run as root. Only `/usr/local/libexec/berry-hw-helper` (gated by PolicyKit) can modify `/boot/firmware/config.txt` or toggle system services, and it only accepts a hardcoded allowlist of interfaces.
4. **Editable plain-text configs**: User overrides live in `~/.config/berry/`, `~/.config/labwc/`, and `~/.config/waybar/`. Nothing is hidden in binary databases.

---

## Stack Overview

```mermaid
flowchart TD
    subgraph Session["Berry Desktop Session (Wayland)"]
        Apps["Core Apps (Python + GTK4/libadwaita)<br/>berry-settings | berry-firstboot | berry-store"]
        Shell["Shell<br/>waybar | fuzzel | mako | foot"]
        Comp["Compositor: labwc"]
    end

    subgraph Services["Adaptation & Profiles"]
        AutoScale["berry-autoscale.py<br/>EDID/DPI display scaling"]
        Perf["berry-perf-profile.sh<br/>Pi model + RAM tier"]
        Persona["Persona Applier<br/>Beginner | Desktop | Maker"]
    end

    subgraph Base["System Layer"]
        Greet["greetd (TTY1 Wayland launch)"]
        Polkit["PolicyKit + berry-hw-helper"]
        Sys["sysfs / vcgencmd / pinctrl / nmcli"]
        OS["Raspberry Pi OS Lite (Debian ARM64)"]
    end

    Greet --> Comp
    Apps --> Comp
    Shell --> Comp
    AutoScale --> Comp
    Perf --> Comp
    Persona --> Shell
    Persona --> Comp
    Apps --> Polkit
    Apps --> Sys
    Polkit --> OS
    Comp --> OS
```

---

## RAM Targets

| Board | Desktop Mode (Idle) | Maker Mode (Idle) | Animations |
| :--- | :--- | :--- | :--- |
| **Pi 5 / Pi 500 (4-8 GB)** | < 320 MB | < 210 MB | On |
| **Pi 4 / Pi 400 (2-8 GB)** | < 320 MB | < 210 MB | On |
| **Pi 3 / Zero 2 W (512 MB-1 GB)** | < 260 MB | < 170 MB | Off |

---

## How Images Are Built

We do not hand-edit binary `.img` files. Releases are compiled reproducibly via Raspberry Pi's official `pi-gen` tool:

1. `stage0` -> `stage1` -> `stage2`: Standard Raspberry Pi OS Lite base.
2. `stage-berry/00-base-packages`: Installs `labwc`, `greetd`, `waybar`, `fuzzel`, `mako-notifier`, `foot`, `wlr-randr`, `wayvnc`, `plymouth`, `flatpak`, `network-manager`, `python3-gi`, `gir1.2-gtk-4.0`, `gir1.2-adw-1`, `papirus-icon-theme`, `gpiod`.
3. `stage-berry/01-strip-bloat`: Purges proprietary bundled packages if present.
4. `stage-berry/02-install-berry`: Installs configs, Plymouth splash, systemd services, PolicyKit rules, and Berry's Python packages.

For rapid testing on real hardware, `scripts/install-on-pi.sh` installs the exact same stack directly onto a running Raspberry Pi OS Lite system.

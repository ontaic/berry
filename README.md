# Berry by Ontaic — Windows-Familiar Wayland Desktop for Raspberry Pi OS

A fast, clean, Windows-familiar Wayland redesign built directly on top of **Raspberry Pi OS (Debian 13 Trixie / Bookworm ARM64)**.

Instead of rewriting core OS utilities from scratch, Berry keeps 100% of Raspberry Pi OS's native, battle-tested backends (`labwc`, `NetworkManager` + `nm-applet`, `PipeWire` + `pavucontrol`, `blueman`, `pcmanfm`, `gnome-software` + Flathub + `Pi-Apps`, and the native Raspberry Pi Control Centre `rpcc`) and unifies them under a single slate-dark design system ([`theme/tokens.css`](theme/tokens.css)).

---

## Install on Raspberry Pi OS (ARM64)

```bash
git clone https://github.com/ontaic/berry.git
cd berry
./install.sh
sudo reboot
```

`install.sh` disables Wi-Fi power saving permanently (`/etc/NetworkManager/conf.d/wifi-powersave-off.conf`), installs the native Wayland package stack, registers Flathub + Pi-Apps, backs up existing `~/.config/` directories, and symlinks `config/*` and `theme/tokens.css` into `~/.config/`.

---

## Desktop Overview

- **40px Docked Bottom Taskbar (`waybar`)**:
  - **Left**: `44px` Start button (`Super` key tap) + `36×36px` pinned quick-launch icons (`pcmanfm`, Browser, `gnome-software`, Terminal, Raspberry Pi Control Centre).
  - **Center-Left**: Open window tasklist (`wlr/taskbar`) with `16px` Papirus icons, `#3B82F6` active underline, and click-to-focus/minimize.
  - **Right**: Native System Tray (`nm-applet` for Wi-Fi/Ethernet/VPN/Hotspot + `blueman-applet` for Bluetooth), Audio control (`pavucontrol`), CPU Temp & Undervoltage Health Pill (`44°C`), On-Screen Keyboard toggle (`squeekboard`), 24h Clock + Date with hover calendar, and `8px` far-right **Show Desktop** sliver.
- **Bottom-Left Start Menu (`nwg-menu` / `wofi`)**: `540×480px` searchable app menu anchored bottom-left with `24px` `Papirus-Dark` icons and quick power/settings entries.
- **Windows-Familiar Window Manager (`labwc`)**: `32px` titlebars (`icon : minimize, maximize, close`) with `#EF4444` red close hover, edge snapping (50/50 left/right, top maximize), `Super` tap Start Menu, `Alt+Tab`, `Super+D` Show Desktop, `Super+E` Files, `Super+L` Lock (`swaylock`), `Ctrl+Alt+T` Terminal, `Alt+F4` Close, and `Print` region screenshots (`~/Pictures/Screenshots`).
- **Bottom-Right Notifications (`mako`)**: `320px` popups anchored `12px` right and `52px` from bottom (clearing the `40px` taskbar), with critical `#EF4444` borders for undervoltage alerts.

---

## Repository Structure

```text
berry/
├── theme/
│   ├── tokens.css          # Single Source of Truth (@define-color tokens)
│   └── wallpaper.png       # Matte #0F1115 canvas
├── config/
│   ├── waybar/             # 40px bottom taskbar (config.jsonc + GTK3 style.css)
│   ├── wofi/               # Bottom-left Start Menu config & CSS
│   ├── nwg-panel/          # Categorized Start Menu CSS (when nwg-menu is present)
│   ├── labwc/              # rc.xml, 32px themerc, menu.xml, autostart
│   ├── mako/               # Bottom-right notification config
│   ├── foot/               # Terminal theme
│   └── gtk-3.0 / gtk-4.0/  # Unified dark CSS & Papirus-Dark settings.ini
├── scripts/                # Small POSIX/Python launcher & health helpers
└── install.sh              # Idempotent installer, Wi-Fi fix, backup & symlinker
```

---

## License & Trademarks

Licensed under GPL-3.0-or-later (see [LICENSE](LICENSE)).

Berry by Ontaic is an independent open-source project by Ontaic and is not affiliated with or endorsed by Raspberry Pi Ltd.

Raspberry Pi is a trademark of Raspberry Pi Ltd

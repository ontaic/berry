# Berry by Ontaic — Industrial Embedded UI Design System

## Target Hardware & Viewport
- **Primary Viewport:** `1024x600` (7-inch capacitive touchscreen / portable Raspberry Pi build), scaling cleanly to `1920x1080` HDMI monitors.
- **Input Model:** Hybrid keyboard-first + direct touch (`32px`–`36px` hit targets, zero bloated tablet padding).
- **Frame Budget:** 60fps on ARM64 Raspberry Pi with zero blur, zero drop shadows, zero gradients, and zero idle animations.

## Surface & Color Tokens

| Token | Hex | Role |
| :--- | :--- | :--- |
| `canvas` | `#0A0A0A` | Solid matte desktop background (`1px` `#161616` grid dots on `16px` pitch) |
| `surface.primary` | `#121212` | Application window background |
| `surface.secondary` | `#181818` | `32px` Top bar, `180px`/`160px` sidebars, `30px` window titlebar |
| `surface.elevated` | `#222222` | Command Palette, `280px` Quick Control Drawer, active tabs, hover states |
| `border.subtle` | `#262626` | All `1px` structural dividers and unfocused window frames |
| `border.active` | `#525252` | Active neutral container outline |
| `accent.primary` | `#FF3600` | Focused window/input border, active workspace indicator, active hardware state, critical actions |
| `text.primary` | `#F1F1F1` | High-contrast labels and values |
| `text.secondary` | `#9A9A9A` | Metadata, column headers, inactive tabs |
| `text.muted` | `#555555` | Disabled controls and subtle hints |
| `status.ok` | `#22C55E` | Active service, healthy 5V rail, `HIGH` GPIO pin |
| `status.warning` | `#EAB308` | Thermal threshold (> 70°C) |
| `status.critical` | `#EF4444` | Undervoltage, throttling (> 80°C), process `KILL` |

## Typography & Geometry
- **UI Sans:** `Manrope` / `Inter` (`12px`–`13px`)
- **System Mono:** `JetBrains Mono` with `font-variant-numeric: tabular-nums` (`tnum`) mandatory on all live telemetry, clocks, IP addresses, GPIO states, permissions, file sizes, timestamps, PIDs, and keybind hints.
- **Spatial Grid:** `4px` base unit. Border radii strictly `0px`–`2px` max.
- **Shell Dimensions:** `32px` top status bar, `30px` window titlebar, `28px` terminal tab bar, `180px` Hardware Control sidebar, `160px` File Manager sidebar, `280px` Quick Control Drawer, `520px` max Command Palette.

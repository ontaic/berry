# Berry by Ontaic — Design System

One dark palette, one accent color, one font pair, flat 1px borders. All values live in [`design/tokens.json`](../design/tokens.json).

## Colors

| Token | Hex | Where it goes |
| :--- | :--- | :--- |
| `bg.canvas` | `#0B0C0F` | Boot splash, desktop background, terminal |
| `bg.surface` | `#12141A` | App windows, sidebars |
| `bg.elevated` | `#1A1D26` | Cards, panels, hardware tiles |
| `bg.hover` | `#232734` | Hover states |
| `border.subtle` | `#262A36` | Default 1px borders |
| `border.strong` | `#363C4E` | Focused inputs, active frames |
| `text.primary` | `#F4F5F7` | Main text and headings |
| `text.secondary` | `#9CA3B5` | Subtitles and metadata |
| `text.muted` | `#636A7E` | Hints and disabled controls |
| `accent.primary` | `#FF2E63` | Active toggles, primary buttons, focus rings |
| `semantic.success` | `#22C55E` | Healthy 5V rail, optimal Pi badge, active bus |
| `semantic.warning` | `#F59E0B` | Warm CPU (> 70°C), limited compatibility |
| `semantic.danger` | `#EF4444` | Undervoltage, throttling (> 80°C), errors |

## Fonts

- **UI**: `Inter` (fallback `Cantarell`, sans-serif)
- **Telemetry / GPIO / Terminal**: `JetBrains Mono` (fallback `DejaVu Sans Mono`, monospace)

## Scaling Rules

| Screen | Typical Resolution | Scale | Min Tap Target | Bar Height |
| :--- | :--- | :--- | :--- | :--- |
| **5"-7" Touch** | 800x480 / 1024x600 | `1.25x` | `44px` | `38px` |
| **1080p** | 1920x1080 | `1.0x` | `32px` | `34px` |
| **1440p / 4K** | 2560x1440 / 3840x2160 | `1.5x` / `2.0x` | `36px` | `34px` |

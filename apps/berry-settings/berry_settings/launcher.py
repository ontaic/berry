"""Berry Command Palette / App Launcher (Super+Space or [ :: ] tap).

- Centered 520px sharp modal (clamped to 90% on 1024x600), 1px #FF3600 border.
- Instant fuzzy filter across Installed .desktop Apps, `> shell command`, and System Actions.
- Right-aligned JetBrains Mono keybind/type hints.
"""

from __future__ import annotations

import configparser
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from berry_settings.theme import apply_berry_theme

APP_DIRS = (
    Path.home() / ".local" / "share" / "applications",
    Path("/usr/local/share/applications"),
    Path("/usr/share/applications"),
)


@dataclass(frozen=True)
class PaletteItem:
    title: str
    subtitle: str
    hint: str
    command: list[str]
    keywords: str


SYSTEM_ACTIONS: tuple[PaletteItem, ...] = (
    PaletteItem("Terminal", "Open Berry Terminal", "Super+Enter", ["berry-term"], "term shell console"),
    PaletteItem("File Manager", "Browse filesystem & drives", "Super+E", ["berry-files"], "files explorer usb"),
    PaletteItem("System & Process Monitor", "4-core CPU, RAM, and process KILL", "Super+M", ["berry-monitor"], "top htop task manager"),
    PaletteItem("Pi Hardware & System Control", "SSH, SPI, I2C, GPIO, Wi-Fi, Display", "Super+,", ["berry-settings"], "raspi-config settings"),
    PaletteItem("40-Pin GPIO Monitor", "Live HIGH/LOW pin header states", "GPIO", ["berry-settings", "--page", "gpio"], "pins header voltage"),
    PaletteItem("Quick Control Drawer", "Brightness, Volume, Wi-Fi, Power", "SYS", ["berry-drawer"], "volume brightness"),
    PaletteItem("Toggle On-Screen Keyboard", "Show/hide virtual touch keyboard", "OSK", ["/usr/local/bin/berry-osk-toggle.sh"], "keyboard touch"),
    PaletteItem("Rotate Screen: 0° (Normal)", "Landscape display orientation", "DISP", ["wlr-randr", "--output", "HDMI-A-1", "--transform", "normal"], "rotate landscape"),
    PaletteItem("Rotate Screen: 90°", "Portrait clockwise orientation", "DISP", ["wlr-randr", "--output", "HDMI-A-1", "--transform", "90"], "rotate portrait"),
    PaletteItem("Rotate Screen: 180° (Inverted)", "Flip 7-inch touchscreen upside down", "DISP", ["wlr-randr", "--output", "HDMI-A-1", "--transform", "180"], "rotate flip"),
    PaletteItem("Rotate Screen: 270°", "Portrait counter-clockwise", "DISP", ["wlr-randr", "--output", "HDMI-A-1", "--transform", "270"], "rotate"),
    PaletteItem("Software Catalog", "Install curated ARM64 packages", "PKG", ["berry-store"], "apt flatpak apps store"),
    PaletteItem("Reboot System", "Restart Raspberry Pi immediately", "PWR", ["systemctl", "reboot"], "restart reboot"),
    PaletteItem("Shutdown System", "Power off Raspberry Pi safely", "PWR", ["systemctl", "poweroff"], "poweroff halt shutdown"),
    PaletteItem("Log Out", "Exit current labwc Wayland session", "PWR", ["labwc", "--exit"], "logout exit"),
)


def discover_desktop_apps() -> list[PaletteItem]:
    seen_names: set[str] = {a.title.lower() for a in SYSTEM_ACTIONS}
    items: list[PaletteItem] = []

    for directory in APP_DIRS:
        if not directory.exists():
            continue
        for df in sorted(directory.glob("*.desktop")):
            cp = configparser.ConfigParser(interpolation=None)
            try:
                cp.read(df, encoding="utf-8")
            except (OSError, configparser.Error):
                continue
            if "Desktop Entry" not in cp:
                continue
            sec = cp["Desktop Entry"]
            if sec.get("NoDisplay", "false").lower() == "true" or sec.get("Hidden", "false").lower() == "true":
                continue
            name = sec.get("Name", "").strip()
            exec_raw = sec.get("Exec", "").strip()
            if not name or not exec_raw or name.lower() in seen_names:
                continue

            # Strip freedesktop %u/%F/%i field codes safely
            try:
                tokens = [t for t in shlex.split(exec_raw) if not t.startswith("%")]
            except ValueError:
                continue
            if not tokens:
                continue

            seen_names.add(name.lower())
            comment = sec.get("Comment", sec.get("GenericName", "")).strip()
            kw = sec.get("Keywords", "").replace(";", " ").lower()
            items.append(PaletteItem(name, comment, "APP", tokens, kw))
    return items


def fuzzy_score(query: str, item: PaletteItem) -> int:
    if not query:
        return 100
    q = query.lower()
    t = item.title.lower()
    if t == q:
        return 1000
    if t.startswith(q):
        return 500
    if q in t:
        return 250
    if q in item.keywords or q in item.subtitle.lower():
        return 120
    # Subsequence fuzzy match
    qi = 0
    for ch in t:
        if ch == q[qi]:
            qi += 1
            if qi == len(q):
                return 60
    return 0


def filter_palette_items(query: str, catalog: list[PaletteItem]) -> list[PaletteItem]:
    q = query.strip()
    if q.startswith(">"):
        shell_cmd = q[1:].strip()
        label = shell_cmd if shell_cmd else "Enter shell command..."
        cmd = ["berry-term", "-e", shell_cmd] if shell_cmd else ["berry-term"]
        return [
            PaletteItem(
                title=f"Run: {label}",
                subtitle="Execute in Berry Terminal",
                hint="SHELL [Enter]",
                command=cmd,
                keywords="shell",
            )
        ]

    scored = [(fuzzy_score(q, item), idx, item) for idx, item in enumerate(catalog)]
    matches = [it for sc, _i, it in sorted(scored, key=lambda x: (-x[0], x[1])) if sc > 0]
    return matches[:18]


def _run_gtk_launcher() -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    catalog = list(SYSTEM_ACTIONS) + discover_desktop_apps()

    class LauncherWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Command Palette")
            self.set_decorated(False)
            self.set_resizable(False)
            self.set_default_size(520, 360)
            self.add_css_class("berry-palette")

            self.current_items: list[PaletteItem] = []

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

            # Top Search Input Bar (36px)
            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            top.set_margin_top(6)
            top.set_margin_bottom(6)
            top.set_margin_start(8)
            top.set_margin_end(8)

            prefix = Gtk.Label(label="[::]")
            prefix.add_css_class("mono")
            prefix.add_css_class("text-accent")
            top.append(prefix)

            self.entry = Gtk.Entry()
            self.entry.set_placeholder_text("Search apps, actions, or '> command'...")
            self.entry.set_hexpand(True)
            self.entry.add_css_class("mono")
            top.append(self.entry)

            esc_hint = Gtk.Label(label="ESC")
            esc_hint.add_css_class("mono")
            esc_hint.add_css_class("text-muted")
            top.append(esc_hint)

            root.append(top)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.listbox = Gtk.ListBox()
            self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_vexpand(True)
            sc.set_min_content_height(280)
            sc.set_child(self.listbox)
            root.append(sc)

            self.set_child(root)

            self.entry.connect("changed", lambda e: self._populate(e.get_text()))
            self.entry.connect("activate", self._activate_selected)
            self.listbox.connect("row-activated", lambda _lb, row: self._launch_index(row.get_index()))

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            key_ctrl.connect("key-pressed", self._on_key)
            self.add_controller(key_ctrl)

            self._populate("")
            self.entry.grab_focus()

        def _on_key(self, _ctrl: object, keyval: int, _keycode: int, _state: object) -> bool:
            if keyval == Gdk.KEY_Escape:
                self.close()
                return True
            if keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
                sel = self.listbox.get_selected_row()
                idx = sel.get_index() if sel is not None else 0
                nxt = idx + 1 if keyval == Gdk.KEY_Down else max(0, idx - 1)
                target = self.listbox.get_row_at_index(nxt)
                if target is not None:
                    self.listbox.select_row(target)
                    target.grab_focus()
                    self.entry.grab_focus_without_selecting()
                return True
            return False

        def _populate(self, query: str) -> None:
            child = self.listbox.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.listbox.remove(child)
                child = nxt

            self.current_items = filter_palette_items(query, catalog)
            for item in self.current_items:
                row = Gtk.ListBoxRow()
                box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                box.set_size_request(-1, 34)

                title_lbl = Gtk.Label(label=item.title, xalign=0)
                title_lbl.set_hexpand(True)
                box.append(title_lbl)

                if item.subtitle:
                    sub_lbl = Gtk.Label(label=item.subtitle[:32], xalign=1)
                    sub_lbl.add_css_class("text-muted")
                    box.append(sub_lbl)

                hint_lbl = Gtk.Label(label=item.hint, xalign=1)
                hint_lbl.add_css_class("mono")
                hint_lbl.add_css_class("text-secondary")
                box.append(hint_lbl)

                row.set_child(box)
                self.listbox.append(row)

            first = self.listbox.get_row_at_index(0)
            if first is not None:
                self.listbox.select_row(first)

        def _activate_selected(self, *_: object) -> None:
            sel = self.listbox.get_selected_row()
            if sel is not None:
                self._launch_index(sel.get_index())

        def _launch_index(self, idx: int) -> None:
            if 0 <= idx < len(self.current_items):
                cmd = self.current_items[idx].command
                try:
                    subprocess.Popen(cmd, start_new_session=True)
                except FileNotFoundError:
                    pass
                self.close()

    class LauncherApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.launcher")

        def do_activate(self) -> None:
            win = self.props.active_window
            if win is not None:
                win.close()
                return
            apply_berry_theme()
            LauncherWindow(self).present()

    return LauncherApp().run([])


def main() -> int:
    try:
        return _run_gtk_launcher()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

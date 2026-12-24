"""Berry Quick Control Drawer (280px sharp popover).

Controls:
- Brightness slider (flat linear bar via brightnessctl / sysfs backlight)
- Volume bar (flat linear bar via pactl)
- Wi-Fi / BT / SSH / OSK flat toggles (34px hit targets)
- Power row: Sleep, Reboot, Power Off
"""

from __future__ import annotations

import subprocess
import sys
import threading
from pathlib import Path

from berry_settings.hardware import (
    get_audio_volume,
    read_interface_states,
    set_audio_volume,
    set_interface,
)
from berry_settings.theme import apply_berry_theme


def _get_brightness_pct() -> int | None:
    try:
        out = subprocess.run(
            ["brightnessctl", "-m"],
            capture_output=True,
            text=True,
            check=True,
            timeout=2,
        ).stdout.strip()
        # format: device,backlight,cur,pct%,max
        parts = out.split(",")
        if len(parts) >= 4 and parts[3].endswith("%"):
            return int(parts[3].rstrip("%"))
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        pass

    bl_root = Path("/sys/class/backlight")
    if bl_root.exists():
        for dev in bl_root.iterdir():
            try:
                cur = int((dev / "brightness").read_text(encoding="utf-8").strip())
                mx = int((dev / "max_brightness").read_text(encoding="utf-8").strip())
                if mx > 0:
                    return int(round(100 * cur / mx))
            except (OSError, ValueError):
                continue
    return None


def _set_brightness_pct(pct: int) -> None:
    clamped = max(5, min(100, int(pct)))
    try:
        subprocess.run(["brightnessctl", "set", f"{clamped}%"], check=False, timeout=2)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass


def _is_wifi_enabled() -> bool:
    try:
        out = subprocess.run(
            ["nmcli", "radio", "wifi"], capture_output=True, text=True, check=True, timeout=2
        ).stdout.strip()
        return out.lower() == "enabled"
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def _set_wifi_enabled(enabled: bool) -> None:
    try:
        subprocess.run(["nmcli", "radio", "wifi", "on" if enabled else "off"], check=False, timeout=4)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass


def _is_bt_enabled() -> bool:
    try:
        out = subprocess.run(
            ["rfkill", "list", "bluetooth"], capture_output=True, text=True, check=True, timeout=2
        ).stdout.lower()
        return "soft blocked: no" in out
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return False


def _set_bt_enabled(enabled: bool) -> None:
    try:
        subprocess.run(["rfkill", "unblock" if enabled else "block", "bluetooth"], check=False, timeout=3)
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass


def _run_drawer() -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, GLib, Gtk

    class DrawerWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Quick Controls")
            self.set_decorated(False)
            self.set_resizable(False)
            self.set_default_size(280, -1)
            self.add_css_class("berry-drawer")

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            root.set_margin_top(10)
            root.set_margin_bottom(10)
            root.set_margin_start(10)
            root.set_margin_end(10)

            # Header Strip
            hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            t_lbl = Gtk.Label(label="SYSTEM CONTROLS", xalign=0)
            t_lbl.add_css_class("section-header")
            t_lbl.set_hexpand(True)
            hdr.append(t_lbl)

            cfg_btn = Gtk.Button(label="CFG")
            cfg_btn.add_css_class("mono")
            cfg_btn.connect("clicked", lambda _: (subprocess.Popen(["berry-settings"]), self.close()))
            close_btn = Gtk.Button(label="X")
            close_btn.add_css_class("mono")
            close_btn.connect("clicked", lambda _: self.close())
            hdr.append(cfg_btn)
            hdr.append(close_btn)
            root.append(hdr)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            # Brightness Slider (always visible; disabled label if no backlight sysfs)
            br_pct = _get_brightness_pct()
            br_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            br_lbl = Gtk.Label(
                label=f"BRIGHTNESS  {br_pct if br_pct is not None else 100}%",
                xalign=0,
            )
            br_lbl.add_css_class("mono")
            br_lbl.add_css_class("text-secondary")
            br_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 5)
            br_scale.set_draw_value(False)
            br_scale.set_value(br_pct if br_pct is not None else 100)
            br_scale.set_sensitive(br_pct is not None)
            br_scale.connect(
                "value-changed",
                lambda s: (
                    br_lbl.set_label(f"BRIGHTNESS  {int(s.get_value())}%"),
                    _set_brightness_pct(int(s.get_value())),
                ),
            )
            br_row.append(br_lbl)
            br_row.append(br_scale)
            root.append(br_row)

            # Volume Slider
            vol, muted = get_audio_volume()
            vol_row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            vol_lbl = Gtk.Label(label=f"VOLUME      {'MUTE' if muted else f'{vol}%'}", xalign=0)
            vol_lbl.add_css_class("mono")
            vol_lbl.add_css_class("text-secondary")
            vol_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
            vol_scale.set_draw_value(False)
            vol_scale.set_value(min(100, vol))
            vol_scale.connect(
                "value-changed",
                lambda s: (
                    vol_lbl.set_label(f"VOLUME      {int(s.get_value())}%"),
                    set_audio_volume(int(s.get_value()), muted=False),
                ),
            )
            vol_row.append(vol_lbl)
            vol_row.append(vol_scale)
            root.append(vol_row)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            # 2x2 Quick Toggle Grid (Wi-Fi, BT, SSH, OSK)
            grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
            wifi_on = _is_wifi_enabled()
            bt_on = _is_bt_enabled()
            ssh_on = read_interface_states().get("ssh", False)

            def _style_toggle(btn: Gtk.Button, name: str, state: bool) -> None:
                btn.set_label(f"{name}: {'ON' if state else 'OFF'}")
                btn.remove_css_class("state-on")
                btn.remove_css_class("state-off")
                btn.add_css_class("state-on" if state else "state-off")

            b_wifi = Gtk.Button()
            _style_toggle(b_wifi, "WIFI", wifi_on)

            def _tog_wifi(btn: Gtk.Button) -> None:
                nxt = "OFF" in (btn.get_label() or "")
                _set_wifi_enabled(nxt)
                _style_toggle(btn, "WIFI", nxt)

            b_wifi.connect("clicked", _tog_wifi)

            b_bt = Gtk.Button()
            _style_toggle(b_bt, "BT", bt_on)

            def _tog_bt(btn: Gtk.Button) -> None:
                nxt = "OFF" in (btn.get_label() or "")
                _set_bt_enabled(nxt)
                _style_toggle(btn, "BT", nxt)

            b_bt.connect("clicked", _tog_bt)

            b_ssh = Gtk.Button()
            _style_toggle(b_ssh, "SSH", ssh_on)

            def _tog_ssh(btn: Gtk.Button) -> None:
                nxt = "OFF" in (btn.get_label() or "")
                btn.set_sensitive(False)

                def _bg() -> None:
                    ok, _ = set_interface("ssh", nxt)
                    final = nxt if ok else (not nxt)
                    GLib.idle_add(lambda: (_style_toggle(btn, "SSH", final), btn.set_sensitive(True)) and False)

                threading.Thread(target=_bg, daemon=True).start()

            b_ssh.connect("clicked", _tog_ssh)

            b_osk = Gtk.Button(label="OSK KBD")
            b_osk.add_css_class("mono")
            b_osk.connect("clicked", lambda _: subprocess.Popen(["/usr/local/bin/berry-osk-toggle.sh"]))

            grid.attach(b_wifi, 0, 0, 1, 1)
            grid.attach(b_bt, 1, 0, 1, 1)
            grid.attach(b_ssh, 0, 1, 1, 1)
            grid.attach(b_osk, 1, 1, 1, 1)
            root.append(grid)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            # Power Row: Sleep, Reboot, Power Off
            pwr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, homogeneous=True)
            for label, cmd, danger in (
                ("SLEEP", ["systemctl", "suspend"], False),
                ("REBOOT", ["systemctl", "reboot"], False),
                ("OFF", ["systemctl", "poweroff"], True),
            ):
                p_btn = Gtk.Button(label=label)
                p_btn.add_css_class("danger-btn" if danger else "mono")
                p_btn.connect("clicked", lambda _, c=cmd: (subprocess.Popen(c), self.close()))
                pwr_row.append(p_btn)
            root.append(pwr_row)

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.connect(
                "key-pressed",
                lambda _c, kv, _k, _s: (self.close() or True) if kv == Gdk.KEY_Escape else False,
            )
            self.add_controller(key_ctrl)

            self.set_child(root)

    class DrawerApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.drawer")

        def do_activate(self) -> None:
            win = self.props.active_window
            if win is not None:
                win.close()
                return
            apply_berry_theme()
            DrawerWindow(self).present()

    return DrawerApp().run([])


def main() -> int:
    try:
        return _run_drawer()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Quick Control & Power Drawer (280px sharp popover triggered from Waybar CFG)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from control_center.backends import get_volume, read_pi_health, set_pi_toggle, set_volume
from control_center.theme_loader import load_or_reload_theme


def _get_brightness() -> int | None:
    try:
        parts = subprocess.run(
            ["brightnessctl", "-m"], capture_output=True, text=True, check=True, timeout=2
        ).stdout.strip().split(",")
        if len(parts) >= 4 and parts[3].endswith("%"):
            return int(parts[3].rstrip("%"))
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        pass
    bl = Path("/sys/class/backlight")
    if bl.exists() and any(bl.iterdir()):
        return 100
    return None


def _run_drawer() -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    class DrawerWin(Gtk.ApplicationWindow):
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

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            lbl = Gtk.Label(label="QUICK CONTROLS", xalign=0)
            lbl.add_css_class("section-header")
            lbl.set_hexpand(True)
            top.append(lbl)

            settings_b = Gtk.Button(label="SETTINGS")
            settings_b.connect("clicked", lambda _: (subprocess.Popen(["berry-control-center"]), self.close()))
            close_b = Gtk.Button(label="X")
            close_b.connect("clicked", lambda _: self.close())
            top.append(settings_b)
            top.append(close_b)
            root.append(top)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            # Volume slider
            vol, muted = get_volume()
            v_lbl = Gtk.Label(label=f"VOLUME  {'MUTED' if muted else f'{vol}%'}", xalign=0)
            v_lbl.add_css_class("mono")
            v_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 5)
            v_sc.set_draw_value(False)
            v_sc.set_value(min(100, vol))
            v_sc.connect(
                "value-changed",
                lambda s: (v_lbl.set_label(f"VOLUME  {int(s.get_value())}%"), set_volume(int(s.get_value()), False)),
            )
            root.append(v_lbl)
            root.append(v_sc)

            # Brightness slider
            br = _get_brightness()
            if br is not None:
                b_lbl = Gtk.Label(label=f"BRIGHTNESS  {br}%", xalign=0)
                b_lbl.add_css_class("mono")
                b_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 5)
                b_sc.set_draw_value(False)
                b_sc.set_value(br)
                b_sc.connect(
                    "value-changed",
                    lambda s: (
                        b_lbl.set_label(f"BRIGHTNESS  {int(s.get_value())}%"),
                        subprocess.run(["brightnessctl", "set", f"{int(s.get_value())}%"], check=False),
                    ),
                )
                root.append(b_lbl)
                root.append(b_sc)

            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            grid = Gtk.Grid(column_spacing=6, row_spacing=6, column_homogeneous=True)
            ssh_on = read_pi_health().states.get("ssh", False)

            b_net = Gtk.Button(label="WI-FI / VPN")
            b_net.connect("clicked", lambda _: (subprocess.Popen(["berry-control-center", "--tab", "network"]), self.close()))
            b_osk = Gtk.Button(label="TOUCH KBD")
            b_osk.connect("clicked", lambda _: subprocess.Popen(["/usr/local/bin/berry-osk"]))
            b_ssh = Gtk.Button(label=f"SSH: {'ON' if ssh_on else 'OFF'}")
            b_ssh.add_css_class("state-on" if ssh_on else "state-off")
            b_ssh.connect("clicked", lambda _: (set_pi_toggle("ssh", not ssh_on), self.close()))
            b_upd = Gtk.Button(label="UPDATES")
            b_upd.connect("clicked", lambda _: (subprocess.Popen(["berry-control-center", "--tab", "updater"]), self.close()))

            grid.attach(b_net, 0, 0, 1, 1)
            grid.attach(b_osk, 1, 0, 1, 1)
            grid.attach(b_ssh, 0, 1, 1, 1)
            grid.attach(b_upd, 1, 1, 1, 1)
            root.append(grid)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            pwr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6, homogeneous=True)
            for txt, cmd, danger in (
                ("LOG OUT", ["labwc", "--exit"], False),
                ("REBOOT", ["systemctl", "reboot"], False),
                ("SHUT DOWN", ["systemctl", "poweroff"], True),
            ):
                pb = Gtk.Button(label=txt)
                if danger:
                    pb.add_css_class("danger-btn")
                pb.connect("clicked", lambda _b, c=cmd: (subprocess.Popen(c), self.close()))
                pwr.append(pb)
            root.append(pwr)

            kc = Gtk.EventControllerKey()
            kc.connect("key-pressed", lambda _c, kv, _k, _s: (self.close() or True) if kv == Gdk.KEY_Escape else False)
            self.add_controller(kc)
            self.set_child(root)

    class DrawerApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.drawer")

        def do_activate(self) -> None:
            if self.props.active_window is not None:
                self.props.active_window.close()
                return
            load_or_reload_theme()
            DrawerWin(self).present()

    return DrawerApp().run([])


def main() -> int:
    try:
        return _run_drawer()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

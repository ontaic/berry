"""Berry Power & Session modal dialog (pure GTK4, zero libadwaita)."""

from __future__ import annotations

import subprocess
import sys

from berry_settings.theme import apply_berry_theme


def _run_power_dialog() -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    class PowerWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Power & Session")
            self.set_default_size(320, 220)
            self.set_resizable(False)

            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            body.set_margin_top(12)
            body.set_margin_bottom(12)
            body.set_margin_start(12)
            body.set_margin_end(12)

            hdr = Gtk.Label(label="SESSION & POWER", xalign=0)
            hdr.add_css_class("section-header")
            body.append(hdr)
            body.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            actions = [
                ("POWER OFF", ["systemctl", "poweroff"], "danger-btn"),
                ("REBOOT", ["systemctl", "reboot"], "accent-active"),
                ("SLEEP", ["systemctl", "suspend"], "mono"),
                ("LOG OUT", ["labwc", "--exit"], "mono"),
            ]
            for label, cmd, css in actions:
                btn = Gtk.Button(label=label)
                btn.set_size_request(-1, 34)
                btn.add_css_class(css)
                btn.connect("clicked", lambda _, c=cmd: (subprocess.Popen(c), self.close()))
                body.append(btn)

            cancel = Gtk.Button(label="CANCEL [ESC]")
            cancel.add_css_class("mono")
            cancel.connect("clicked", lambda _: self.close())
            body.append(cancel)

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.connect(
                "key-pressed",
                lambda _c, kv, _k, _s: (self.close() or True) if kv == Gdk.KEY_Escape else False,
            )
            self.add_controller(key_ctrl)
            self.set_child(body)

    class PowerApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.power")

        def do_activate(self) -> None:
            apply_berry_theme()
            PowerWindow(self).present()

    return PowerApp().run([])


def main() -> int:
    try:
        return _run_power_dialog()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

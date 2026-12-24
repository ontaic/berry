"""Berry Power & Session modal dialog (Log Out, Reboot, Shut Down)."""

from __future__ import annotations

import subprocess
import sys

from berry_settings.theme import apply_berry_theme


def _run_power_dialog() -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gtk

    class PowerWindow(Adw.ApplicationWindow):
        def __init__(self, app: Adw.Application) -> None:
            super().__init__(application=app, title="Power & Session")
            self.set_default_size(420, 290)
            self.set_resizable(False)

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            header = Adw.HeaderBar()
            root.append(header)

            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            body.set_margin_top(20)
            body.set_margin_bottom(24)
            body.set_margin_start(24)
            body.set_margin_end(24)

            title = Gtk.Label(label="Power & Session", xalign=0)
            title.add_css_class("title-2")
            sub = Gtk.Label(label="Save open work before restarting or shutting down.", xalign=0)
            sub.add_css_class("dim-label")
            body.append(title)
            body.append(sub)

            actions = [
                ("Shut Down", ["systemctl", "poweroff"], "destructive-action"),
                ("Restart", ["systemctl", "reboot"], "suggested-action"),
                ("Log Out of Desktop", ["labwc", "--exit"], None),
            ]
            for label, cmd, css in actions:
                btn = Gtk.Button(label=label)
                btn.set_size_request(-1, 44)
                if css:
                    btn.add_css_class(css)
                btn.connect("clicked", lambda _, c=cmd: self._exec(c))
                body.append(btn)

            cancel = Gtk.Button(label="Cancel")
            cancel.set_size_request(-1, 40)
            cancel.connect("clicked", lambda _: self.close())
            body.append(cancel)

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.connect(
                "key-pressed",
                lambda _c, keyval, _k, _s: (self.close() or True) if keyval == Gdk.KEY_Escape else False,
            )
            self.add_controller(key_ctrl)

            root.append(body)
            self.set_content(root)

        def _exec(self, cmd: list[str]) -> None:
            subprocess.Popen(cmd)
            self.close()

    class PowerApp(Adw.Application):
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
        print(f"GTK4/libadwaita runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

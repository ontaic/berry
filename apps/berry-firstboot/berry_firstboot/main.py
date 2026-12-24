"""Berry Workspace Profile Switcher — Pure GTK4 CLI/GUI utility."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from berry_firstboot.apply_profile import apply_persona, get_active_persona, load_persona

PERSONA_IDS = ("beginner", "desktop", "maker")


def _apply_css() -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.props.gtk_application_prefer_dark_theme = True
        settings.props.gtk_enable_animations = False

    for candidate in (
        Path(__file__).resolve().parents[3] / "os" / "theme" / "gtk4" / "berry-dark.css",
        Path("/etc/berry/gtk4/berry-dark.css"),
        Path.home() / ".config" / "gtk-4.0" / "gtk.css",
    ):
        if candidate.exists() and Gdk.Display.get_default() is not None:
            prov = Gtk.CssProvider()
            prov.load_from_path(str(candidate))
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(),
                prov,
                Gtk.STYLE_PROVIDER_PRIORITY_USER,
            )
            break


def _run_gtk_picker() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk

    class ProfileWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Workspace Profile")
            self.set_default_size(640, 320)

            cur = get_active_persona()
            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            root.set_margin_top(14)
            root.set_margin_bottom(14)
            root.set_margin_start(14)
            root.set_margin_end(14)

            hdr = Gtk.Label(label="SELECT WORKSPACE PROFILE", xalign=0)
            hdr.add_css_class("section-header")
            root.append(hdr)

            for pid in PERSONA_IDS:
                p = load_persona(pid)
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                row.add_css_class("surface-block")
                lbl = Gtk.Label(label=f"{p['name'].upper()}  —  {p['tagline']}", xalign=0, wrap=True)
                lbl.set_hexpand(True)
                row.append(lbl)

                btn = Gtk.Button(label="ACTIVE" if pid == cur else "APPLY")
                btn.add_css_class("accent-active" if pid == cur else "mono")
                btn.connect("clicked", lambda _b, target=pid: (apply_persona(target), self.close()))
                row.append(btn)
                root.append(row)

            self.set_child(root)

    class ProfileApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.firstboot")

        def do_activate(self) -> None:
            _apply_css()
            ProfileWindow(self).present()

    return ProfileApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Workspace Profile Switcher")
    parser.add_argument("--apply", choices=PERSONA_IDS, help="Apply profile headlessly and exit")
    args = parser.parse_args(argv)

    if args.apply:
        profile = apply_persona(args.apply)
        print(f"Applied Berry profile: {profile['name']}")
        return 0

    try:
        return _run_gtk_picker()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

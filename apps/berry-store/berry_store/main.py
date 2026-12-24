"""Berry Curated App Store — GTK4 + libadwaita entrypoint."""

from __future__ import annotations

import argparse
import sys

from berry_store.backends import install_app, load_catalog


def _run_gtk_store() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk

    class StoreWindow(Adw.ApplicationWindow):
        def __init__(self, app: Adw.Application) -> None:
            super().__init__(application=app, title="Berry Store")
            self.set_default_size(960, 640)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
            box.set_margin_top(20)
            box.set_margin_bottom(20)
            box.set_margin_start(20)
            box.set_margin_end(20)

            header = Adw.HeaderBar()
            box.append(header)

            group = Adw.PreferencesGroup(
                title="Curated for Raspberry Pi",
                description="One-click installs across APT, Flatpak, and vetted community scripts.",
            )
            for item in load_catalog():
                compat = f"Pi 5: {item.compatibility['pi5']}  |  Pi 4: {item.compatibility['pi4']}  |  Pi 3: {item.compatibility['pi3']}"
                row = Adw.ActionRow(
                    title=item.name,
                    subtitle=f"{item.summary}\n{compat}",
                )
                btn = Gtk.Button(label="Install", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _, a=item: install_app(a))
                row.add_suffix(btn)
                group.add(row)

            box.append(group)
            self.set_content(Gtk.ScrolledWindow(child=box))

    class StoreAppUI(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.store")

        def do_activate(self) -> None:
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            StoreWindow(self).present()

    return StoreAppUI().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Curated App Store")
    parser.add_argument("--list", action="store_true", help="List curated catalog apps and exit")
    args = parser.parse_args(argv)

    if args.list:
        for app in load_catalog():
            print(f"{app.id:12s} [{app.backend:7s}] Pi5={app.compatibility['pi5']:7s} — {app.name}")
        return 0

    try:
        return _run_gtk_store()
    except ImportError as exc:
        print(f"GTK4/libadwaita runtime not available on this host: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Berry First-Boot Persona Picker — GTK4 + libadwaita entrypoint."""

from __future__ import annotations

import argparse
import sys

from berry_firstboot.apply_profile import apply_persona, load_persona

PERSONA_IDS = ("beginner", "desktop", "maker")


def _run_gtk_picker() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk

    class FirstBootWindow(Adw.ApplicationWindow):
        def __init__(self, app: Adw.Application) -> None:
            super().__init__(application=app, title="Welcome to Berry by Ontaic")
            self.set_default_size(820, 480)

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
            root.set_margin_top(32)
            root.set_margin_bottom(32)
            root.set_margin_start(32)
            root.set_margin_end(32)

            heading = Gtk.Label(label="Choose Your Workspace")
            heading.add_css_class("title-1")
            root.append(heading)

            sub = Gtk.Label(label="Pick the layout that fits how you use your Raspberry Pi. Switch anytime in Settings.")
            sub.add_css_class("dim-label")
            root.append(sub)

            cards = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16, homogeneous=True)
            for pid in PERSONA_IDS:
                profile = load_persona(pid)
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
                card.add_css_class("berry-card")

                title = Gtk.Label(label=profile["name"], xalign=0)
                title.add_css_class("title-3")
                desc = Gtk.Label(label=profile["tagline"], xalign=0, wrap=True)
                desc.add_css_class("dim-label")

                btn = Gtk.Button(label=f"Select {profile['name']}")
                btn.add_css_class("suggested-action")
                btn.connect("clicked", lambda _, p=pid: self._select(p))

                card.append(title)
                card.append(desc)
                card.append(btn)
                cards.append(card)

            root.append(cards)
            self.set_content(root)

        def _select(self, persona_id: str) -> None:
            apply_persona(persona_id)
            self.close()

    class FirstBootApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.firstboot")

        def do_activate(self) -> None:
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            FirstBootWindow(self).present()

    return FirstBootApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry First-Boot Persona Picker")
    parser.add_argument("--apply", choices=PERSONA_IDS, help="Apply persona headlessly and exit")
    args = parser.parse_args(argv)

    if args.apply:
        profile = apply_persona(args.apply)
        print(f"Applied Berry persona: {profile['name']}")
        return 0

    try:
        return _run_gtk_picker()
    except ImportError as exc:
        print(f"GTK4/libadwaita runtime not available on this host: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Berry First-Boot Workspace Mode Wizard v0.2 — Bookworm GTK 4.8 + libadwaita 1.2 compatible."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from berry_firstboot.apply_profile import apply_persona, get_active_persona, load_persona

PERSONA_IDS = ("beginner", "desktop", "maker")
PERSONA_BULLETS: dict[str, list[str]] = {
    "beginner": [
        "38px top bar + large 58px touch-friendly dock",
        "Simplified controls with safety guardrails",
        "Best for kids, classrooms, and 7\" touchscreens",
    ],
    "desktop": [
        "34px top bar + floating bottom dock",
        "Full Hardware Hub, GPIO board, and App Store",
        "Recommended daily driver for Pi 4 & Pi 5",
    ],
    "maker": [
        "Single 28px bar with live CPU, RAM, °C, and IP",
        "No bottom dock and zero compositor animations",
        "Lowest idle RAM for headless/GPIO/SSH workflows",
    ],
}


def _apply_css() -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gtk

    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
    for candidate in (
        Path("/etc/berry/gtk4/berry-dark.css"),
        Path.home() / ".config" / "gtk-4.0" / "gtk.css",
        Path(__file__).resolve().parents[3] / "os" / "theme" / "gtk4" / "berry-dark.css",
    ):
        if candidate.exists() and Gdk.Display.get_default() is not None:
            prov = Gtk.CssProvider()
            prov.load_from_path(str(candidate))
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(),
                prov,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
            )
            break


def _read_board_name() -> str:
    p = Path("/proc/device-tree/model")
    if p.exists():
        return p.read_text(encoding="utf-8", errors="ignore").strip("\x00\n ")
    return "Raspberry Pi"


def _run_gtk_picker() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gtk

    class FirstBootWindow(Adw.ApplicationWindow):
        def __init__(self, app: Adw.Application) -> None:
            super().__init__(application=app, title="Welcome to Berry by Ontaic")
            self.set_default_size(880, 520)

            self.selected_id = get_active_persona()
            self.card_boxes: dict[str, Gtk.Box] = {}

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            root.append(Adw.HeaderBar())

            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
            body.set_margin_top(24)
            body.set_margin_bottom(28)
            body.set_margin_start(32)
            body.set_margin_end(32)

            badge = Gtk.Label(label=f"DETECTED HARDWARE  •  {_read_board_name()}", xalign=0)
            badge.add_css_class("berry-metric-label")
            body.append(badge)

            heading = Gtk.Label(label="Pick Your Workspace Mode", xalign=0)
            heading.add_css_class("title-1")
            body.append(heading)

            sub = Gtk.Label(
                label="Berry configures the top bar, dock, and RAM profile around how you use your Pi. You can switch modes anytime in Settings.",
                xalign=0,
                wrap=True,
            )
            sub.add_css_class("dim-label")
            body.append(sub)

            cards_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14, homogeneous=True)
            cards_row.set_vexpand(True)

            for pid in PERSONA_IDS:
                profile = load_persona(pid)
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
                self.card_boxes[pid] = card

                title_lbl = Gtk.Label(label=profile["name"], xalign=0)
                title_lbl.add_css_class("title-2")
                card.append(title_lbl)

                tag_lbl = Gtk.Label(label=profile["tagline"], xalign=0, wrap=True)
                tag_lbl.add_css_class("dim-label")
                card.append(tag_lbl)

                card.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

                for bullet in PERSONA_BULLETS.get(pid, []):
                    b_lbl = Gtk.Label(label=f"•  {bullet}", xalign=0, wrap=True)
                    card.append(b_lbl)

                spacer = Gtk.Box()
                spacer.set_vexpand(True)
                card.append(spacer)

                choose_btn = Gtk.Button(label=f"Choose {profile['name']}")
                choose_btn.connect("clicked", lambda _, p=pid: self._highlight(p))
                card.append(choose_btn)
                cards_row.append(card)

            body.append(cards_row)

            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, halign=Gtk.Align.END)
            start_btn = Gtk.Button(label="Apply & Start Berry")
            start_btn.set_size_request(210, 44)
            start_btn.add_css_class("suggested-action")
            start_btn.connect("clicked", self._confirm)
            footer.append(start_btn)
            body.append(footer)

            self._highlight(self.selected_id)

            root.append(body)
            self.set_content(root)

        def _highlight(self, persona_id: str) -> None:
            self.selected_id = persona_id
            for pid, box in self.card_boxes.items():
                box.remove_css_class("berry-card")
                box.remove_css_class("berry-card-active")
                box.add_css_class("berry-card-active" if pid == persona_id else "berry-card")

        def _confirm(self, _: Gtk.Button) -> None:
            apply_persona(self.selected_id)
            self.close()

    class FirstBootApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.firstboot")

        def do_activate(self) -> None:
            _apply_css()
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

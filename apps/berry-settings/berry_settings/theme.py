"""Shared GTK4 / libadwaita dark stylesheet loader for Berry apps (Bookworm compatible)."""

from __future__ import annotations

from pathlib import Path

SYSTEM_CSS = Path("/etc/berry/gtk4/berry-dark.css")
USER_CSS = Path.home() / ".config" / "gtk-4.0" / "gtk.css"
REPO_CSS = Path(__file__).resolve().parents[3] / "os" / "theme" / "gtk4" / "berry-dark.css"


def apply_berry_theme() -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, Gdk, Gtk

    Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)

    css_path = None
    for candidate in (SYSTEM_CSS, USER_CSS, REPO_CSS):
        if candidate.exists():
            css_path = candidate
            break

    display = Gdk.Display.get_default()
    if css_path is not None and display is not None:
        provider = Gtk.CssProvider()
        provider.load_from_path(str(css_path))
        Gtk.StyleContext.add_provider_for_display(
            display,
            provider,
            Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
        )

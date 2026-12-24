"""Pure GTK4 flat industrial stylesheet loader (zero libadwaita dependency)."""

from __future__ import annotations

from pathlib import Path

SYSTEM_CSS = Path("/etc/berry/gtk4/berry-dark.css")
USER_CSS = Path.home() / ".config" / "gtk-4.0" / "gtk.css"
REPO_CSS = Path(__file__).resolve().parents[3] / "os" / "theme" / "gtk4" / "berry-dark.css"


def apply_berry_theme() -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.props.gtk_application_prefer_dark_theme = True
        settings.props.gtk_enable_animations = False

    css_path = None
    for candidate in (REPO_CSS, SYSTEM_CSS, USER_CSS):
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
            Gtk.STYLE_PROVIDER_PRIORITY_USER,
        )

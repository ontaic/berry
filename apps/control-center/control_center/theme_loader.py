"""GTK4 stylesheet loader backed by theme/tokens.css with live hot-reload."""

from __future__ import annotations

from pathlib import Path

_ACTIVE_PROVIDER = None


def resolve_gtk4_css() -> Path | None:
    candidates = (
        Path.home() / ".config" / "gtk-4.0" / "gtk.css",
        Path(__file__).resolve().parents[3] / "config" / "gtk-4.0" / "gtk.css",
        Path("/etc/berry/repo/config/gtk-4.0/gtk.css"),
    )
    for c in candidates:
        if c.exists():
            return c
    return None


def load_or_reload_theme() -> None:
    global _ACTIVE_PROVIDER
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    css_path = resolve_gtk4_css()
    preset_light = False
    if css_path is not None:
        tok = css_path.parent / "tokens.css"
        if tok.exists() and "preset=light" in tok.read_text(encoding="utf-8", errors="ignore"):
            preset_light = True

    settings = Gtk.Settings.get_default()
    if settings is not None:
        settings.props.gtk_application_prefer_dark_theme = not preset_light
        settings.props.gtk_enable_animations = False

    display = Gdk.Display.get_default()
    if css_path is None or display is None:
        return

    if _ACTIVE_PROVIDER is None:
        _ACTIVE_PROVIDER = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(
            display,
            _ACTIVE_PROVIDER,
            Gtk.STYLE_PROVIDER_PRIORITY_USER,
        )
    _ACTIVE_PROVIDER.load_from_path(str(css_path))

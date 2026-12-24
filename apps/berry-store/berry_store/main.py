"""Berry Curated App Store v0.2 — Bookworm GTK 4.8 + libadwaita 1.2 async storefront."""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path
from typing import Callable

from berry_store.backends import (
    StoreApp,
    detect_host_board_key,
    install_app,
    load_catalog,
    query_installed_refs,
    remove_app,
)

CATEGORIES: tuple[tuple[str, str], ...] = (
    ("all", "All Apps"),
    ("development", "Development"),
    ("maker", "Maker & GPIO"),
    ("internet", "Internet"),
    ("media", "Media & Design"),
    ("utilities", "Utilities"),
    ("education", "Education"),
)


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


def _run_gtk_store() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk

    def run_bg(task: Callable[[], object], on_done: Callable[[object], None]) -> None:
        def _worker() -> None:
            res = task()
            GLib.idle_add(lambda: (on_done(res) and False))

        threading.Thread(target=_worker, daemon=True).start()

    class StoreWindow(Adw.ApplicationWindow):
        def __init__(self, app: Adw.Application) -> None:
            super().__init__(application=app, title="Berry App Store")
            self.set_default_size(1020, 680)

            self.board_key, self.board_label = detect_host_board_key()
            self.catalog = load_catalog()
            self.installed_refs: set[str] = set()
            self.active_category = "all"
            self.search_query = ""

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

            # Proper edge-to-edge HeaderBar with embedded search box
            header = Adw.HeaderBar()
            self.search_entry = Gtk.SearchEntry(placeholder_text="Search 16 curated Pi apps...")
            self.search_entry.set_size_request(280, -1)
            header.set_title_widget(self.search_entry)

            self.status_spinner = Gtk.Spinner()
            header.pack_end(self.status_spinner)
            root.append(header)

            self.toast_overlay = Adw.ToastOverlay()
            self.toast_overlay.set_vexpand(True)

            body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            body.set_vexpand(True)

            # Left Category Sidebar
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sidebar.set_size_request(210, -1)
            sidebar.set_margin_top(14)
            sidebar.set_margin_bottom(14)
            sidebar.set_margin_start(12)
            sidebar.set_margin_end(12)

            hw_lbl = Gtk.Label(label=f"OPTIMIZED FOR {self.board_label.upper()}", xalign=0)
            hw_lbl.add_css_class("berry-metric-label")
            hw_lbl.set_margin_start(8)
            hw_lbl.set_margin_bottom(4)
            sidebar.append(hw_lbl)

            self.cat_list = Gtk.ListBox()
            self.cat_list.add_css_class("navigation-sidebar")
            for cid, cname in CATEGORIES:
                r = Gtk.ListBoxRow()
                r.set_name(cid)
                l = Gtk.Label(label=cname, xalign=0)
                l.set_margin_top(9)
                l.set_margin_bottom(9)
                l.set_margin_start(10)
                r.set_child(l)
                self.cat_list.append(r)
            sidebar.append(self.cat_list)
            body.append(sidebar)
            body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

            # Main Catalog Feed
            feed_outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            feed_outer.set_margin_top(18)
            feed_outer.set_margin_bottom(24)
            feed_outer.set_margin_start(22)
            feed_outer.set_margin_end(22)

            self.banner_lbl = Gtk.Label(
                label=f"Showing apps verified for Raspberry Pi ARM64  •  Board badge reflects {self.board_label}",
                xalign=0,
            )
            self.banner_lbl.add_css_class("dim-label")
            feed_outer.append(self.banner_lbl)

            self.cards_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            feed_outer.append(self.cards_box)

            clamp = Adw.Clamp(maximum_size=780)
            clamp.set_child(feed_outer)
            sc = Gtk.ScrolledWindow()
            sc.set_hexpand(True)
            sc.set_vexpand(True)
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_child(clamp)
            body.append(sc)

            self.toast_overlay.set_child(body)
            root.append(self.toast_overlay)
            self.set_content(root)

            self.cat_list.connect("row-selected", self._on_cat_changed)
            self.search_entry.connect("search-changed", self._on_search)
            first_row = self.cat_list.get_row_at_index(0)
            if first_row:
                self.cat_list.select_row(first_row)

            self._refresh_installed()

        def _toast(self, text: str) -> None:
            self.toast_overlay.add_toast(Adw.Toast.new(text))

        def _refresh_installed(self) -> None:
            run_bg(
                query_installed_refs,
                lambda refs: (setattr(self, "installed_refs", refs), self._render_cards()),
            )

        def _on_cat_changed(self, _: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
            if row is not None:
                self.active_category = row.get_name()
                self._render_cards()

        def _on_search(self, entry: Gtk.SearchEntry) -> None:
            self.search_query = entry.get_text().strip().lower()
            self._render_cards()

        def _clear_cards(self) -> None:
            child = self.cards_box.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.cards_box.remove(child)
                child = nxt

        def _render_cards(self) -> None:
            self._clear_cards()
            matches = []
            for item in self.catalog:
                if self.active_category != "all" and item.category != self.active_category:
                    continue
                if self.search_query and (
                    self.search_query not in item.name.lower()
                    and self.search_query not in item.summary.lower()
                    and self.search_query not in item.category.lower()
                ):
                    continue
                matches.append(item)

            if not matches:
                empty = Gtk.Label(label="No matching apps in this category.", xalign=0)
                empty.add_css_class("dim-label")
                self.cards_box.append(empty)
                return

            for item in matches:
                self.cards_box.append(self._make_app_card(item))

        def _make_app_card(self, item: StoreApp) -> Gtk.Widget:
            card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
            card.add_css_class("berry-card")

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            info.set_hexpand(True)

            title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            name_lbl = Gtk.Label(label=item.name, xalign=0)
            name_lbl.add_css_class("title-4")
            title_row.append(name_lbl)

            rating = item.compatibility.get(self.board_key, "good")
            pill_lbl = Gtk.Label(label=f"{self.board_label}: {rating.capitalize()}")
            pill_lbl.add_css_class(f"berry-pill-{rating}")
            title_row.append(pill_lbl)

            src_lbl = Gtk.Label(label=item.backend.upper())
            src_lbl.add_css_class("dim-label")
            title_row.append(src_lbl)
            info.append(title_row)

            desc_lbl = Gtk.Label(label=item.summary, xalign=0, wrap=True)
            desc_lbl.add_css_class("dim-label")
            info.append(desc_lbl)
            card.append(info)

            is_inst = item.ref in self.installed_refs
            action_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, valign=Gtk.Align.CENTER)

            if is_inst:
                rm_btn = Gtk.Button(label="Remove")
                rm_btn.connect("clicked", lambda b, a=item: self._run_pkg_op(b, a, remove=True))
                action_box.append(rm_btn)
            else:
                inst_btn = Gtk.Button(label="Install")
                if rating != "unsupported":
                    inst_btn.add_css_class("suggested-action")
                inst_btn.set_sensitive(rating != "unsupported")
                inst_btn.connect("clicked", lambda b, a=item: self._run_pkg_op(b, a, remove=False))
                action_box.append(inst_btn)

            card.append(action_box)
            return card

        def _run_pkg_op(self, btn: Gtk.Button, item: StoreApp, remove: bool) -> None:
            btn.set_sensitive(False)
            btn.set_label("Working...")
            self.status_spinner.start()
            verb = "Removing" if remove else "Installing"
            self.banner_lbl.set_label(f"{verb} {item.name} via {item.backend.upper()}...")

            def _finished(result: object) -> None:
                ok, msg = result  # type: ignore[misc]
                self.status_spinner.stop()
                self.banner_lbl.set_label(str(msg))
                self._toast(str(msg))
                self._refresh_installed()

            run_bg(lambda: remove_app(item) if remove else install_app(item), _finished)

    class StoreAppUI(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.store")

        def do_activate(self) -> None:
            _apply_css()
            StoreWindow(self).present()

    return StoreAppUI().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Curated App Store")
    parser.add_argument("--list", action="store_true", help="List curated catalog apps and exit")
    args = parser.parse_args(argv)

    if args.list:
        for app in load_catalog():
            print(f"{app.id:14s} [{app.backend:7s}] Pi5={app.compatibility['pi5']:7s} — {app.name}")
        return 0

    try:
        return _run_gtk_store()
    except ImportError as exc:
        print(f"GTK4/libadwaita runtime not available on this host: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Berry Software Catalog — Pure GTK4 Flat Industrial Package Manager."""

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
    ("all", "ALL"),
    ("development", "DEV"),
    ("maker", "MAKER / GPIO"),
    ("utilities", "UTILITIES"),
    ("internet", "NETWORK"),
    ("media", "MEDIA"),
    ("education", "EDU"),
)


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


def _run_gtk_store() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    def run_bg(task: Callable[[], object], on_done: Callable[[object], None]) -> None:
        def _worker() -> None:
            res = task()
            GLib.idle_add(lambda: (on_done(res) and False))

        threading.Thread(target=_worker, daemon=True).start()

    class StoreWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Software Catalog")
            self.set_default_size(860, 520)

            self.board_key, self.board_label = detect_host_board_key()
            self.catalog = load_catalog()
            self.installed_refs: set[str] = set()
            self.active_cat = "all"
            self.query = ""

            root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

            # 160px Left Category Sidebar
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            sidebar.set_size_request(160, -1)
            sidebar.add_css_class("berry-sidebar")

            hdr = Gtk.Label(label=f"PACKAGES [{self.board_label.upper()}]", xalign=0)
            hdr.add_css_class("section-header")
            hdr.set_margin_top(10)
            hdr.set_margin_bottom(10)
            hdr.set_margin_start(10)
            sidebar.append(hdr)
            sidebar.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.cat_btns: dict[str, Gtk.Button] = {}
            for cid, label in CATEGORIES:
                b = Gtk.Button()
                l = Gtk.Label(label=label, xalign=0)
                l.add_css_class("mono")
                b.set_child(l)
                b.add_css_class("nav-btn-active" if cid == "all" else "nav-btn")
                b.connect("clicked", lambda _b, c=cid: self._select_cat(c))
                sidebar.append(b)
                self.cat_btns[cid] = b
            root.append(sidebar)

            # Right Column
            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            right.set_hexpand(True)
            right.set_vexpand(True)

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            top.add_css_class("berry-topbar")
            top.set_margin_top(6)
            top.set_margin_bottom(6)
            top.set_margin_start(8)
            top.set_margin_end(8)

            self.search = Gtk.Entry(placeholder_text="Filter packages...")
            self.search.add_css_class("mono")
            self.search.set_hexpand(True)
            self.search.connect("changed", lambda e: (setattr(self, "query", e.get_text().strip().lower()), self._render()))
            top.append(self.search)
            right.append(top)
            right.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_vexpand(True)
            sc.set_child(self.rows_box)
            right.append(sc)

            right.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            self.status_lbl = Gtk.Label(label=f"{len(self.catalog)} PACKAGES  |  TARGET: {self.board_label.upper()}", xalign=0)
            self.status_lbl.add_css_class("mono")
            self.status_lbl.add_css_class("text-secondary")
            self.status_lbl.set_margin_start(8)
            self.status_lbl.set_margin_top(4)
            self.status_lbl.set_margin_bottom(4)
            right.append(self.status_lbl)

            root.append(right)
            self.set_child(root)
            self._refresh_installed()

        def _select_cat(self, cid: str) -> None:
            self.active_cat = cid
            for k, btn in self.cat_btns.items():
                btn.remove_css_class("nav-btn")
                btn.remove_css_class("nav-btn-active")
                btn.add_css_class("nav-btn-active" if k == cid else "nav-btn")
            self._render()

        def _refresh_installed(self) -> None:
            run_bg(query_installed_refs, lambda refs: (setattr(self, "installed_refs", refs), self._render()))

        def _render(self) -> None:
            child = self.rows_box.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.rows_box.remove(child)
                child = nxt

            for item in self.catalog:
                if self.active_cat != "all" and item.category != self.active_cat:
                    continue
                if self.query and (
                    self.query not in item.name.lower()
                    and self.query not in item.summary.lower()
                    and self.query not in item.ref.lower()
                ):
                    continue

                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                row.add_css_class("row-line")

                meta = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                meta.set_hexpand(True)

                rating = item.compatibility.get(self.board_key, "good").upper()
                t_lbl = Gtk.Label(
                    label=f"{item.name}  [{item.backend.upper()}:{item.ref}]  [{self.board_key.upper()}:{rating}]",
                    xalign=0,
                )
                t_lbl.add_css_class("mono")
                s_lbl = Gtk.Label(label=item.summary, xalign=0, wrap=True)
                s_lbl.add_css_class("text-secondary")
                meta.append(t_lbl)
                meta.append(s_lbl)
                row.append(meta)

                installed = item.ref in self.installed_refs
                btn = Gtk.Button(label="REMOVE" if installed else "INSTALL")
                btn.set_size_request(88, 32)
                btn.add_css_class("danger-btn" if installed else "mono")
                btn.set_sensitive(rating != "UNSUPPORTED" or installed)
                btn.connect("clicked", lambda b, a=item, rm=installed: self._exec_op(b, a, rm))
                row.append(btn)
                self.rows_box.append(row)

        def _exec_op(self, btn: Gtk.Button, item: StoreApp, remove: bool) -> None:
            btn.set_sensitive(False)
            btn.set_label("WAIT...")
            self.status_lbl.set_label(f"{'REMOVING' if remove else 'INSTALLING'} {item.ref}...")

            def _done(res: object) -> None:
                _ok, msg = res  # type: ignore[misc]
                self.status_lbl.set_label(str(msg))
                self._refresh_installed()

            run_bg(lambda: remove_app(item) if remove else install_app(item), _done)

    class StoreAppUI(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.store")

        def do_activate(self) -> None:
            _apply_css()
            StoreWindow(self).present()

    return StoreAppUI().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Software Catalog")
    parser.add_argument("--list", action="store_true", help="List catalog packages and exit")
    args = parser.parse_args(argv)

    if args.list:
        for app in load_catalog():
            print(f"{app.id:14s} [{app.backend:7s}] Pi5={app.compatibility['pi5']:7s} — {app.name}")
        return 0

    try:
        return _run_gtk_store()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Berry 1-Click App Store — Pure GTK4 Flat Storefront with Live Progress Bar."""

from __future__ import annotations

import argparse
import sys
import threading
from pathlib import Path
from typing import Callable

from app_store.worker import (
    CatalogApp,
    get_installed_refs,
    load_catalog,
    run_package_action,
)

CATEGORIES: tuple[tuple[str, str], ...] = (
    ("all", "All Software"),
    ("browsers", "Browsers"),
    ("dev", "Development"),
    ("media", "Media & Graphics"),
    ("office", "Office & Docs"),
    ("system", "System Tools"),
)


def _load_theme() -> None:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    for css in (
        Path.home() / ".config" / "gtk-4.0" / "gtk.css",
        Path(__file__).resolve().parents[3] / "config" / "gtk-4.0" / "gtk.css",
        Path("/etc/berry/repo/config/gtk-4.0/gtk.css"),
    ):
        if css.exists():
            tok = css.parent / "tokens.css"
            light = tok.exists() and "preset=light" in tok.read_text(encoding="utf-8", errors="ignore")
            st = Gtk.Settings.get_default()
            if st is not None:
                st.props.gtk_application_prefer_dark_theme = not light
                st.props.gtk_enable_animations = False
            disp = Gdk.Display.get_default()
            if disp is not None:
                prov = Gtk.CssProvider()
                prov.load_from_path(str(css))
                Gtk.StyleContext.add_provider_for_display(disp, prov, Gtk.STYLE_PROVIDER_PRIORITY_USER)
            break


def _run_store_gui() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    def run_bg(task: Callable[[], object], on_done: Callable[[object], None]) -> None:
        def _w() -> None:
            res = task()
            GLib.idle_add(lambda: (on_done(res) and False))

        threading.Thread(target=_w, daemon=True).start()

    class AppStoreWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="App Store")
            self.set_default_size(880, 540)

            self.catalog = load_catalog()
            self.installed: set[str] = set()
            self.active_cat = "all"
            self.query = ""
            self.busy = False

            root = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)

            # 175px Category Sidebar
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            sidebar.set_size_request(175, -1)
            sidebar.add_css_class("berry-sidebar")

            hdr = Gtk.Label(label="APP STORE", xalign=0)
            hdr.add_css_class("section-header")
            hdr.set_margin_top(10)
            hdr.set_margin_bottom(10)
            hdr.set_margin_start(12)
            sidebar.append(hdr)
            sidebar.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.cat_btns: dict[str, Gtk.Button] = {}
            for cid, cname in CATEGORIES:
                b = Gtk.Button()
                l = Gtk.Label(label=cname, xalign=0)
                b.set_child(l)
                b.add_css_class("nav-btn-active" if cid == "all" else "nav-btn")
                b.connect("clicked", lambda _b, c=cid: self._select_cat(c))
                sidebar.append(b)
                self.cat_btns[cid] = b
            root.append(sidebar)

            # Right Column: Search Bar + Live Progress Bar + Curated App List
            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            right.set_hexpand(True)
            right.set_vexpand(True)

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            top.add_css_class("berry-topbar")
            top.set_margin_top(6)
            top.set_margin_bottom(6)
            top.set_margin_start(10)
            top.set_margin_end(10)

            self.search_entry = Gtk.Entry(placeholder_text="Search browsers, editors, media, office, tools...")
            self.search_entry.set_hexpand(True)
            self.search_entry.connect(
                "changed",
                lambda e: (setattr(self, "query", e.get_text().strip().lower()), self._render_list()),
            )
            top.append(self.search_entry)
            right.append(top)

            self.progress = Gtk.ProgressBar()
            self.progress.set_visible(False)
            right.append(self.progress)
            right.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_vexpand(True)
            sc.set_child(self.list_box)
            right.append(sc)

            right.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            self.status_lbl = Gtk.Label(label="1-click installs powered by Debian APT & Flathub ARM64", xalign=0)
            self.status_lbl.add_css_class("mono")
            self.status_lbl.add_css_class("text-secondary")
            self.status_lbl.set_margin_start(10)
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
            self._render_list()

        def _refresh_installed(self) -> None:
            run_bg(get_installed_refs, lambda refs: (setattr(self, "installed", refs), self._render_list()))

        def _render_list(self) -> None:
            child = self.list_box.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.list_box.remove(child)
                child = nxt

            for item in self.catalog:
                if self.active_cat != "all" and item.category != self.active_cat:
                    continue
                if self.query and (self.query not in item.name.lower() and self.query not in item.summary.lower()):
                    continue

                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
                row.add_css_class("row-line")

                info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                info.set_hexpand(True)
                source_badge = "Flathub" if item.backend == "flatpak" else "System Repo"
                title = Gtk.Label(label=f"{item.name}   •   {source_badge}", xalign=0)
                desc = Gtk.Label(label=item.summary, xalign=0, wrap=True)
                desc.add_css_class("text-secondary")
                info.append(title)
                info.append(desc)
                row.append(info)

                actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                is_inst = item.ref in self.installed

                if is_inst:
                    upd_b = Gtk.Button(label="Update")
                    upd_b.set_sensitive(not self.busy)
                    upd_b.connect("clicked", lambda _b, a=item: self._execute(a, "update"))
                    rm_b = Gtk.Button(label="Remove")
                    rm_b.add_css_class("danger-btn")
                    rm_b.set_sensitive(not self.busy)
                    rm_b.connect("clicked", lambda _b, a=item: self._execute(a, "remove"))
                    actions.append(upd_b)
                    actions.append(rm_b)
                else:
                    in_b = Gtk.Button(label="Install")
                    in_b.add_css_class("accent-btn")
                    in_b.set_size_request(92, 32)
                    in_b.set_sensitive(not self.busy)
                    in_b.connect("clicked", lambda _b, a=item: self._execute(a, "install"))
                    actions.append(in_b)

                row.append(actions)
                self.list_box.append(row)

        def _execute(self, item: CatalogApp, action: str) -> None:
            self.busy = True
            self._render_list()
            self.progress.set_visible(True)
            verb = {"install": "Installing", "remove": "Removing", "update": "Updating"}[action]
            self.status_lbl.set_label(f"{verb} {item.name}...")

            pulsing = {"run": True}

            def _pulse() -> bool:
                if pulsing["run"]:
                    self.progress.pulse()
                    return True
                return False

            GLib.timeout_add(150, _pulse)

            def _done(res: object) -> None:
                pulsing["run"] = False
                self.busy = False
                self.progress.set_visible(False)
                _ok, msg = res  # type: ignore[misc]
                self.status_lbl.set_label(str(msg))
                self._refresh_installed()

            run_bg(lambda: run_package_action(item, action), _done)

    class StoreApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.store")

        def do_activate(self) -> None:
            _load_theme()
            AppStoreWindow(self).present()

    return StoreApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry 1-Click App Store")
    parser.add_argument("--list", action="store_true", help="List curated apps and exit")
    args = parser.parse_args(argv)

    if args.list:
        for app in load_catalog():
            print(f"{app.category:8s} | {app.name:28s} | {app.summary}")
        return 0

    try:
        return _run_store_gui()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

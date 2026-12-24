"""Berry File Manager — 160px Sidebar with USB Eject, Breadcrumb/Editable Path Bar, and Mono Table."""

from __future__ import annotations

import argparse
import datetime
import os
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from berry_settings.theme import apply_berry_theme


@dataclass(frozen=True)
class FileRow:
    path: Path
    name: str
    is_dir: bool
    perms: str
    size_str: str
    mtime_str: str


@dataclass(frozen=True)
class MountedVolume:
    device: str
    mountpoint: Path
    label: str


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes}B"
    for unit in ("K", "M", "G", "T"):
        val = num_bytes / 1024.0
        if val < 1024.0 or unit == "T":
            return f"{val:.1f}{unit}"
        num_bytes = int(val)
    return f"{num_bytes}B"


def list_directory_rows(directory: Path, show_hidden: bool = False) -> list[FileRow]:
    rows: list[FileRow] = []
    try:
        entries = list(os.scandir(directory))
    except OSError:
        return rows

    for entry in entries:
        if not show_hidden and entry.name.startswith("."):
            continue
        try:
            st = entry.stat(follow_symlinks=False)
            is_dir = stat.S_ISDIR(st.st_mode)
            perms = stat.filemode(st.st_mode)
            sz = "<DIR>" if is_dir else format_size(st.st_size)
            dt = datetime.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")
        except OSError:
            is_dir = False
            perms = "??????????"
            sz = "--"
            dt = "----"
        rows.append(
            FileRow(
                path=Path(entry.path),
                name=entry.name + ("/" if is_dir else ""),
                is_dir=is_dir,
                perms=perms,
                size_str=sz,
                mtime_str=dt,
            )
        )

    rows.sort(key=lambda r: (not r.is_dir, r.name.lower()))
    return rows


def discover_removable_mounts() -> list[MountedVolume]:
    mounts_file = Path("/proc/mounts")
    if not mounts_file.exists():
        return []
    vols: list[MountedVolume] = []
    for line in mounts_file.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        dev, mp = parts[0], parts[1].replace("\\040", " ")
        if mp.startswith(("/media/", "/run/media/", "/mnt/")) and mp not in ("/mnt", "/media"):
            p = Path(mp)
            vols.append(MountedVolume(device=dev, mountpoint=p, label=p.name or mp))
    return vols


def eject_volume(vol: MountedVolume) -> tuple[bool, str]:
    for cmd in (["udisksctl", "unmount", "-b", vol.device], ["pkexec", "umount", str(vol.mountpoint)]):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=8)
            if res.returncode == 0:
                return (True, f"Ejected {vol.label}")
        except (FileNotFoundError, subprocess.TimeoutExpired):
            continue
    return (False, f"Unable to unmount {vol.label} (busy)")


def _run_file_manager(start_dir: Path) -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gdk, Gtk

    class FileManagerWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Files")
            self.set_default_size(860, 520)

            self.cwd = start_dir if start_dir.is_dir() else Path.home()
            self.show_hidden = False
            self.current_rows: list[FileRow] = []

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

            # 1. Top Toolbar: Up, Breadcrumbs, Editable Path Bar, +Dir, Hidden, Term
            topbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            topbar.add_css_class("berry-topbar")
            topbar.set_margin_top(4)
            topbar.set_margin_bottom(4)
            topbar.set_margin_start(6)
            topbar.set_margin_end(6)

            btn_up = Gtk.Button(label="UP")
            btn_up.add_css_class("mono")
            btn_up.connect("clicked", lambda _: self.navigate(self.cwd.parent))
            topbar.append(btn_up)

            self.crumb_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            topbar.append(self.crumb_box)

            self.path_entry = Gtk.Entry()
            self.path_entry.add_css_class("mono")
            self.path_entry.set_hexpand(True)
            self.path_entry.connect("activate", self._on_path_entered)
            topbar.append(self.path_entry)

            btn_mkdir = Gtk.Button(label="+DIR")
            btn_mkdir.add_css_class("mono")
            btn_mkdir.connect("clicked", self._create_folder)
            topbar.append(btn_mkdir)

            self.btn_dot = Gtk.Button(label=".*")
            self.btn_dot.add_css_class("mono")
            self.btn_dot.set_tooltip_text("Toggle dotfiles (Ctrl+H)")
            self.btn_dot.connect("clicked", self._toggle_hidden)
            topbar.append(self.btn_dot)

            btn_term = Gtk.Button(label="TERM")
            btn_term.add_css_class("mono")
            btn_term.connect(
                "clicked",
                lambda _: subprocess.Popen(["berry-term", "--working-directory", str(self.cwd)]),
            )
            topbar.append(btn_term)

            root.append(topbar)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            # 2. Split View: 160px Compact Places/USB Sidebar + Dense Mono Table
            body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            body.set_hexpand(True)
            body.set_vexpand(True)

            self.sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            self.sidebar.set_size_request(160, -1)
            self.sidebar.add_css_class("berry-sidebar")
            body.append(self.sidebar)

            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            right.set_hexpand(True)
            right.set_vexpand(True)

            # Column Header Bar
            col_hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            col_hdr.add_css_class("berry-topbar")
            col_hdr.set_size_request(-1, 26)
            for txt, expand, width in (
                ("  NAME", True, -1),
                ("PERMISSIONS", False, 105),
                ("SIZE", False, 72),
                ("MODIFIED  ", False, 138),
            ):
                l = Gtk.Label(label=txt, xalign=0 if expand else 1)
                l.add_css_class("section-header")
                if expand:
                    l.set_hexpand(True)
                else:
                    l.set_size_request(width, -1)
                col_hdr.append(l)
            right.append(col_hdr)
            right.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.listbox = Gtk.ListBox()
            self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
            self.listbox.connect("row-activated", lambda _lb, row: self._open_index(row.get_index()))

            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_vexpand(True)
            sc.set_child(self.listbox)
            right.append(sc)

            right.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            self.status_lbl = Gtk.Label(label="", xalign=0)
            self.status_lbl.add_css_class("mono")
            self.status_lbl.add_css_class("text-secondary")
            self.status_lbl.set_margin_start(8)
            self.status_lbl.set_margin_top(3)
            self.status_lbl.set_margin_bottom(3)
            right.append(self.status_lbl)

            body.append(right)
            root.append(body)
            self.set_child(root)

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.connect("key-pressed", self._on_key)
            self.add_controller(key_ctrl)

            self._rebuild_sidebar()
            self.navigate(self.cwd)

        def _rebuild_sidebar(self) -> None:
            child = self.sidebar.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.sidebar.remove(child)
                child = nxt

            hdr = Gtk.Label(label="PLACES", xalign=0)
            hdr.add_css_class("section-header")
            hdr.set_margin_top(8)
            hdr.set_margin_bottom(6)
            hdr.set_margin_start(10)
            self.sidebar.append(hdr)

            places = [
                ("/ (Root)", Path("/")),
                ("~ (Home)", Path.home()),
                ("Downloads", Path.home() / "Downloads"),
                (".config", Path.home() / ".config"),
                ("/boot", Path("/boot/firmware") if Path("/boot/firmware").exists() else Path("/boot")),
            ]
            for label, target in places:
                b = Gtk.Button()
                l = Gtk.Label(label=label, xalign=0)
                l.add_css_class("mono")
                b.set_child(l)
                b.add_css_class("nav-btn")
                b.connect("clicked", lambda _b, t=target: self.navigate(t))
                self.sidebar.append(b)

            vols = discover_removable_mounts()
            if vols:
                m_hdr = Gtk.Label(label="DRIVES", xalign=0)
                m_hdr.add_css_class("section-header")
                m_hdr.set_margin_top(10)
                m_hdr.set_margin_bottom(4)
                m_hdr.set_margin_start(10)
                self.sidebar.append(m_hdr)

                for vol in vols:
                    v_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
                    open_b = Gtk.Button(label=vol.label[:11])
                    open_b.add_css_class("nav-btn")
                    open_b.set_hexpand(True)
                    open_b.connect("clicked", lambda _b, mp=vol.mountpoint: self.navigate(mp))

                    ej_b = Gtk.Button(label="EJ")
                    ej_b.add_css_class("mono")
                    ej_b.set_tooltip_text(f"Unmount {vol.device}")
                    ej_b.connect("clicked", lambda _b, v=vol: self._eject(v))
                    v_row.append(open_b)
                    v_row.append(ej_b)
                    self.sidebar.append(v_row)

        def _eject(self, vol: MountedVolume) -> None:
            ok, msg = eject_volume(vol)
            self.status_lbl.set_label(msg)
            if ok and self.cwd == vol.mountpoint:
                self.navigate(Path.home())
            self._rebuild_sidebar()

        def _rebuild_breadcrumbs(self) -> None:
            child = self.crumb_box.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.crumb_box.remove(child)
                child = nxt

            parts = self.cwd.parts
            accum = Path(parts[0]) if parts else Path("/")
            crumbs: list[tuple[str, Path]] = [("/", accum)]
            for seg in parts[1:]:
                accum = accum / seg
                crumbs.append((seg, accum))

            for label, target in crumbs[-4:]:
                b = Gtk.Button(label=label)
                b.add_css_class("mono")
                b.connect("clicked", lambda _b, t=target: self.navigate(t))
                self.crumb_box.append(b)

        def navigate(self, target: Path) -> None:
            if not target.exists() or not target.is_dir():
                self.status_lbl.set_label(f"NOT FOUND: {target}")
                return
            self.cwd = target.resolve()
            self.path_entry.set_text(str(self.cwd))
            self._rebuild_breadcrumbs()

            child = self.listbox.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.listbox.remove(child)
                child = nxt

            self.current_rows = list_directory_rows(self.cwd, self.show_hidden)
            for item in self.current_rows:
                row = Gtk.ListBoxRow()
                hbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                hbox.set_size_request(-1, 30)

                n_lbl = Gtk.Label(label=item.name, xalign=0, ellipsize=3)
                n_lbl.set_hexpand(True)
                n_lbl.add_css_class("mono")
                if item.is_dir:
                    n_lbl.add_css_class("text-accent")
                hbox.append(n_lbl)

                p_lbl = Gtk.Label(label=item.perms, xalign=1)
                p_lbl.set_size_request(105, -1)
                p_lbl.add_css_class("mono")
                p_lbl.add_css_class("text-secondary")
                hbox.append(p_lbl)

                s_lbl = Gtk.Label(label=item.size_str, xalign=1)
                s_lbl.set_size_request(72, -1)
                s_lbl.add_css_class("mono")
                hbox.append(s_lbl)

                m_lbl = Gtk.Label(label=item.mtime_str, xalign=1)
                m_lbl.set_size_request(138, -1)
                m_lbl.add_css_class("mono")
                m_lbl.add_css_class("text-muted")
                hbox.append(m_lbl)

                row.set_child(hbox)
                self.listbox.append(row)

            first = self.listbox.get_row_at_index(0)
            if first is not None:
                self.listbox.select_row(first)
            self.status_lbl.set_label(f"{len(self.current_rows)} ITEMS  |  {self.cwd}")

        def _open_index(self, idx: int) -> None:
            if not (0 <= idx < len(self.current_rows)):
                return
            item = self.current_rows[idx]
            if item.is_dir:
                self.navigate(item.path)
            else:
                try:
                    subprocess.Popen(["xdg-open", str(item.path)], start_new_session=True)
                except FileNotFoundError:
                    pass

        def _on_path_entered(self, entry: Gtk.Entry) -> None:
            p = Path(entry.get_text().strip()).expanduser()
            self.navigate(p)

        def _toggle_hidden(self, _: Gtk.Button) -> None:
            self.show_hidden = not self.show_hidden
            self.btn_dot.remove_css_class("accent-active")
            if self.show_hidden:
                self.btn_dot.add_css_class("accent-active")
            self.navigate(self.cwd)

        def _create_folder(self, _: Gtk.Button) -> None:
            candidate = self.cwd / "new_dir"
            idx = 1
            while candidate.exists():
                candidate = self.cwd / f"new_dir_{idx}"
                idx += 1
            try:
                candidate.mkdir()
                self.navigate(self.cwd)
            except OSError as exc:
                self.status_lbl.set_label(f"MKDIR ERROR: {exc}")

        def _on_key(self, _ctrl: object, keyval: int, _kc: int, state: Gdk.ModifierType) -> bool:
            if self.path_entry.has_focus():
                return False
            mods = state & Gtk.accelerator_get_default_mod_mask()
            if mods == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_l, Gdk.KEY_L):
                self.path_entry.grab_focus()
                return True
            if mods == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_h, Gdk.KEY_H):
                self._toggle_hidden(self.btn_dot)
                return True
            if keyval == Gdk.KEY_BackSpace:
                self.navigate(self.cwd.parent)
                return True
            return False

    class FileManagerApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.files")

        def do_activate(self) -> None:
            apply_berry_theme()
            FileManagerWindow(self).present()

    return FileManagerApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry File Manager")
    parser.add_argument("path", nargs="?", default=str(Path.home()), help="Initial directory")
    args = parser.parse_args(argv)
    try:
        return _run_file_manager(Path(args.path).expanduser())
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

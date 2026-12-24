"""Berry Terminal Emulator — 28px Tab Bar, Split-Pane Support, and Touch Quick-Action Strip."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys

from berry_settings.theme import apply_berry_theme

ANSI_HEX_PALETTE: tuple[str, ...] = (
    "#181818",  # 0 black
    "#EF4444",  # 1 red
    "#22C55E",  # 2 green
    "#EAB308",  # 3 yellow
    "#38BDF8",  # 4 blue
    "#FF3600",  # 5 magenta / signal accent
    "#14B8A6",  # 6 cyan
    "#D4D4D4",  # 7 white
    "#555555",  # 8 bright black
    "#F87171",  # 9 bright red
    "#4ADE80",  # 10 bright green
    "#FACC15",  # 11 bright yellow
    "#7DD3FC",  # 12 bright blue
    "#FF5C33",  # 13 bright accent
    "#2DD4BF",  # 14 bright cyan
    "#FFFFFF",  # 15 bright white
)


def _run_vte_terminal(workdir: str | None, exec_cmd: str | None, show_touch: bool) -> int:
    import gi

    gi.require_version("Gdk", "4.0")
    gi.require_version("Gtk", "4.0")
    gi.require_version("Pango", "1.0")
    gi.require_version("Vte", "3.91")
    from gi.repository import Gdk, GLib, Gtk, Pango, Vte

    def _rgba(hex_str: str) -> Gdk.RGBA:
        c = Gdk.RGBA()
        c.parse(hex_str)
        return c

    bg_color = _rgba("#121212")
    fg_color = _rgba("#F1F1F1")
    cursor_color = _rgba("#FF3600")
    palette = [_rgba(h) for h in ANSI_HEX_PALETTE]
    shell_bin = os.environ.get("SHELL", "/bin/bash")

    class TabPage:
        def __init__(self, root_widget: Gtk.Widget, primary_vte: Vte.Terminal) -> None:
            self.container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            self.container.set_hexpand(True)
            self.container.set_vexpand(True)
            self.container.append(root_widget)
            self.root_widget = root_widget
            self.terminals: list[Vte.Terminal] = [primary_vte]

    class BerryTermWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="Terminal")
            self.set_default_size(760, 480)

            self.tabs: list[TabPage] = []
            self.active_tab_idx = 0
            self.active_vte: Vte.Terminal | None = None
            self.ctrl_latched = False
            self.alt_latched = False

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

            # 1. Ultra-minimal 28px Tab & Split Bar
            self.tab_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            self.tab_bar.add_css_class("term-tabbar")

            self.tab_buttons_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            self.tab_bar.append(self.tab_buttons_box)

            btn_new = Gtk.Button(label="+")
            btn_new.add_css_class("term-tab")
            btn_new.set_tooltip_text("New Tab (Ctrl+Shift+T)")
            btn_new.connect("clicked", lambda _: self.add_tab(workdir, None))
            self.tab_bar.append(btn_new)

            spacer = Gtk.Box()
            spacer.set_hexpand(True)
            self.tab_bar.append(spacer)

            btn_vsplit = Gtk.Button(label="[|]")
            btn_vsplit.add_css_class("term-tab")
            btn_vsplit.set_tooltip_text("Split Left/Right (Ctrl+Shift+D)")
            btn_vsplit.connect("clicked", lambda _: self.split_active(Gtk.Orientation.HORIZONTAL))
            self.tab_bar.append(btn_vsplit)

            btn_hsplit = Gtk.Button(label="[-]")
            btn_hsplit.add_css_class("term-tab")
            btn_hsplit.set_tooltip_text("Split Top/Bottom")
            btn_hsplit.connect("clicked", lambda _: self.split_active(Gtk.Orientation.VERTICAL))
            self.tab_bar.append(btn_hsplit)

            self.btn_touch_toggle = Gtk.Button(label="TOUCH")
            self.btn_touch_toggle.add_css_class("term-tab-active" if show_touch else "term-tab")
            self.btn_touch_toggle.connect("clicked", self._toggle_touch_strip)
            self.tab_bar.append(self.btn_touch_toggle)

            btn_close = Gtk.Button(label="X")
            btn_close.add_css_class("term-tab")
            btn_close.connect("clicked", lambda _: self.close_active_tab())
            self.tab_bar.append(btn_close)

            root.append(self.tab_bar)

            # 2. Zero-padding Terminal Viewport Stack
            self.stack = Gtk.Stack()
            self.stack.set_hexpand(True)
            self.stack.set_vexpand(True)
            root.append(self.stack)

            # 3. Optional 32px Touch Quick-Action Strip (1024x600 capacitive screens)
            self.touch_strip = self._build_touch_strip()
            self.touch_strip.set_visible(show_touch)
            root.append(self.touch_strip)

            self.set_child(root)

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            key_ctrl.connect("key-pressed", self._on_key_capture)
            self.add_controller(key_ctrl)

            self.add_tab(workdir, exec_cmd)

        def _create_vte(self, cwd: str | None, cmd_str: str | None) -> Vte.Terminal:
            term = Vte.Terminal()
            term.set_hexpand(True)
            term.set_vexpand(True)
            term.set_scrollback_lines(10000)
            term.set_font(Pango.FontDescription.from_string("JetBrains Mono 10.5"))
            term.set_colors(fg_color, bg_color, palette)
            term.set_color_cursor(cursor_color)
            term.set_cursor_blink_mode(Vte.CursorBlinkMode.OFF)

            focus_ctrl = Gtk.EventControllerFocus()
            focus_ctrl.connect("enter", lambda _c, t=term: setattr(self, "active_vte", t))
            term.add_controller(focus_ctrl)

            argv = [shell_bin, "-c", f"{cmd_str}; exec {shell_bin}"] if cmd_str else [shell_bin]
            spawn_dir = cwd if (cwd and os.path.isdir(cwd)) else os.path.expanduser("~")
            term.spawn_async(
                Vte.PtyFlags.DEFAULT,
                spawn_dir,
                argv,
                None,
                GLib.SpawnFlags.DEFAULT,
                None,
                None,
                -1,
                None,
                None,
            )
            term.connect("child-exited", lambda t, _st: self._on_vte_exited(t))
            self.active_vte = term
            return term

        def add_tab(self, cwd: str | None, cmd_str: str | None) -> None:
            vte = self._create_vte(cwd, cmd_str)
            page = TabPage(vte, vte)
            self.tabs.append(page)
            name = f"tab-{id(page)}"
            self.stack.add_named(page.container, name)
            self.select_tab(len(self.tabs) - 1)

        def select_tab(self, idx: int) -> None:
            if not (0 <= idx < len(self.tabs)):
                return
            self.active_tab_idx = idx
            page = self.tabs[idx]
            self.stack.set_visible_child(page.container)
            if page.terminals:
                self.active_vte = page.terminals[-1]
                self.active_vte.grab_focus()
            self._rebuild_tab_buttons()

        def split_active(self, orientation: Gtk.Orientation) -> None:
            if not self.tabs:
                return
            page = self.tabs[self.active_tab_idx]
            new_vte = self._create_vte(workdir, None)
            page.terminals.append(new_vte)

            old_root = page.root_widget
            page.container.remove(old_root)

            paned = Gtk.Paned(orientation=orientation)
            paned.set_hexpand(True)
            paned.set_vexpand(True)
            paned.set_start_child(old_root)
            paned.set_end_child(new_vte)
            pos = 370 if orientation == Gtk.Orientation.HORIZONTAL else 210
            paned.set_position(pos)

            page.root_widget = paned
            page.container.append(paned)
            new_vte.grab_focus()

        def close_active_tab(self) -> None:
            if len(self.tabs) <= 1:
                self.close()
                return
            page = self.tabs.pop(self.active_tab_idx)
            self.stack.remove(page.container)
            self.select_tab(max(0, self.active_tab_idx - 1))

        def _on_vte_exited(self, term: Vte.Terminal) -> None:
            for idx, page in enumerate(list(self.tabs)):
                if term in page.terminals:
                    if len(page.terminals) <= 1:
                        if idx == self.active_tab_idx:
                            self.close_active_tab()
                    else:
                        page.terminals.remove(term)
                        term.set_visible(False)
                    break

        def _rebuild_tab_buttons(self) -> None:
            child = self.tab_buttons_box.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.tab_buttons_box.remove(child)
                child = nxt

            for i in range(len(self.tabs)):
                b = Gtk.Button(label=f"{i + 1}:sh")
                b.add_css_class("term-tab-active" if i == self.active_tab_idx else "term-tab")
                b.connect("clicked", lambda _btn, idx=i: self.select_tab(idx))
                self.tab_buttons_box.append(b)

        def _build_touch_strip(self) -> Gtk.Widget:
            bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
            bar.add_css_class("term-tabbar")
            bar.set_homogeneous(True)

            self.btn_ctrl = Gtk.Button(label="CTRL")
            self.btn_ctrl.add_css_class("touch-key")
            self.btn_ctrl.connect("clicked", self._latch_ctrl)
            bar.append(self.btn_ctrl)

            self.btn_alt = Gtk.Button(label="ALT")
            self.btn_alt.add_css_class("touch-key")
            self.btn_alt.connect("clicked", self._latch_alt)
            bar.append(self.btn_alt)

            seqs = [
                ("TAB", b"\t"),
                ("ESC", b"\x1b"),
                ("UP", b"\x1b[A"),
                ("DN", b"\x1b[B"),
            ]
            for label, raw in seqs:
                btn = Gtk.Button(label=label)
                btn.add_css_class("touch-key")
                btn.connect("clicked", lambda _b, r=raw: self._feed(r))
                bar.append(btn)

            b_copy = Gtk.Button(label="COPY")
            b_copy.add_css_class("touch-key")
            b_copy.connect(
                "clicked",
                lambda _: self.active_vte and self.active_vte.copy_clipboard_format(Vte.Format.TEXT),
            )
            bar.append(b_copy)

            b_paste = Gtk.Button(label="PASTE")
            b_paste.add_css_class("touch-key")
            b_paste.connect("clicked", lambda _: self.active_vte and self.active_vte.paste_clipboard())
            bar.append(b_paste)

            return bar

        def _toggle_touch_strip(self, _: Gtk.Button) -> None:
            vis = not self.touch_strip.get_visible()
            self.touch_strip.set_visible(vis)
            self.btn_touch_toggle.remove_css_class("term-tab")
            self.btn_touch_toggle.remove_css_class("term-tab-active")
            self.btn_touch_toggle.add_css_class("term-tab-active" if vis else "term-tab")

        def _latch_ctrl(self, _: Gtk.Button) -> None:
            self.ctrl_latched = not self.ctrl_latched
            self.btn_ctrl.remove_css_class("touch-key")
            self.btn_ctrl.remove_css_class("touch-key-latched")
            self.btn_ctrl.add_css_class("touch-key-latched" if self.ctrl_latched else "touch-key")
            if self.active_vte:
                self.active_vte.grab_focus()

        def _latch_alt(self, _: Gtk.Button) -> None:
            self.alt_latched = not self.alt_latched
            self.btn_alt.remove_css_class("touch-key")
            self.btn_alt.remove_css_class("touch-key-latched")
            self.btn_alt.add_css_class("touch-key-latched" if self.alt_latched else "touch-key")
            if self.active_vte:
                self.active_vte.grab_focus()

        def _feed(self, data: bytes) -> None:
            if self.active_vte is not None:
                self.active_vte.feed_child(data)
                self.active_vte.grab_focus()

        def _on_key_capture(self, _ctrl: object, keyval: int, _kc: int, state: Gdk.ModifierType) -> bool:
            mods = state & Gtk.accelerator_get_default_mod_mask()
            if mods == (Gdk.ModifierType.CONTROL_MASK | Gdk.ModifierType.SHIFT_MASK):
                if keyval in (Gdk.KEY_T, Gdk.KEY_t):
                    self.add_tab(workdir, None)
                    return True
                if keyval in (Gdk.KEY_D, Gdk.KEY_d):
                    self.split_active(Gtk.Orientation.HORIZONTAL)
                    return True
                if keyval in (Gdk.KEY_W, Gdk.KEY_w):
                    self.close_active_tab()
                    return True
                if keyval in (Gdk.KEY_C, Gdk.KEY_c) and self.active_vte:
                    self.active_vte.copy_clipboard_format(Vte.Format.TEXT)
                    return True
                if keyval in (Gdk.KEY_V, Gdk.KEY_v) and self.active_vte:
                    self.active_vte.paste_clipboard()
                    return True

            # Handle latched touch CTRL / ALT modifiers
            if (self.ctrl_latched or self.alt_latched) and 32 <= keyval <= 126:
                ch = chr(keyval)
                if self.ctrl_latched and ch.isalpha():
                    code = bytes([ord(ch.lower()) - 96])
                    self._feed(code)
                    self._latch_ctrl(self.btn_ctrl)
                    return True
                if self.alt_latched:
                    self._feed(b"\x1b" + ch.encode("ascii"))
                    self._latch_alt(self.btn_alt)
                    return True
            return False

    class BerryTermApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.term")

        def do_activate(self) -> None:
            apply_berry_theme()
            BerryTermWindow(self).present()

    return BerryTermApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Terminal Emulator")
    parser.add_argument("--working-directory", "-d", default=None, help="Initial working directory")
    parser.add_argument("-e", "--command", default=None, help="Execute command in terminal")
    parser.add_argument("--touch", action="store_true", help="Show touch quick-action strip on start")
    args = parser.parse_args(argv)

    try:
        return _run_vte_terminal(args.working_directory, args.command, args.touch)
    except (ImportError, ValueError):
        # Fallback to foot if gir1.2-vte-3.91 is not present
        cmd = ["foot"]
        if args.working_directory:
            cmd.extend(["--working-directory", args.working_directory])
        if args.command:
            cmd.extend(["sh", "-c", args.command])
        try:
            return subprocess.call(cmd)
        except FileNotFoundError as exc:
            print(f"Terminal runtime unavailable: {exc}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())

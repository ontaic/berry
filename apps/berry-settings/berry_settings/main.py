"""Berry Settings & Hardware Hub v0.2 — Debian Bookworm GTK 4.8 + libadwaita 1.2 native UI."""

from __future__ import annotations

import argparse
import subprocess
import sys
import threading
from typing import Callable

from berry_settings.gpio import HEADER_40_PIN, HeaderPin, read_live_gpio_states
from berry_settings.hardware import (
    WifiNetwork,
    apply_display_config,
    connect_wifi,
    get_audio_volume,
    get_hardware_snapshot,
    list_wayland_outputs,
    read_ip_summary,
    read_kiosk_url,
    read_wifi_networks,
    save_kiosk_url,
    set_audio_volume,
    set_interface,
    update_labwc_input,
)
from berry_settings.theme import apply_berry_theme


def _run_gtk_app(initial_page: str) -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk

    def run_bg(task: Callable[[], object], on_done: Callable[[object], None]) -> None:
        def _worker() -> None:
            res = task()
            GLib.idle_add(lambda: (on_done(res) and False))

        threading.Thread(target=_worker, daemon=True).start()

    class BerrySettingsWindow(Adw.ApplicationWindow):
        def __init__(self, app: Adw.Application, start_page: str) -> None:
            super().__init__(application=app, title="Berry Settings")
            self.set_default_size(1040, 680)

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

            # Proper edge-to-edge top HeaderBar with real Close/Maximize/Minimize window controls
            header = Adw.HeaderBar()
            header.set_show_end_title_buttons(True)
            power_btn = Gtk.Button(label="Power")
            power_btn.connect("clicked", lambda _: subprocess.Popen(["berry-power"]))
            header.pack_end(power_btn)
            root.append(header)

            self.toast_overlay = Adw.ToastOverlay()
            self.toast_overlay.set_vexpand(True)

            body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            body.set_vexpand(True)

            # Left Sidebar (Search + 6 pages) — 100% compatible with libadwaita 1.2 (Bookworm)
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            sidebar.set_size_request(235, -1)
            sidebar.set_margin_top(14)
            sidebar.set_margin_bottom(14)
            sidebar.set_margin_start(12)
            sidebar.set_margin_end(12)

            self.search_entry = Gtk.SearchEntry(placeholder_text="Filter settings...")
            sidebar.append(self.search_entry)

            self.nav_list = Gtk.ListBox()
            self.nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
            self.nav_list.add_css_class("navigation-sidebar")

            pages_meta = [
                ("hardware", "Hardware Hub", "cpu temp ram power undervoltage ssh vnc i2c spi pcie w1 uart"),
                ("gpio", "40-Pin GPIO Board", "gpio pinout header 3v3 5v gnd sda scl mosi miso pwm pinctrl"),
                ("display", "Display & Kiosk", "screen resolution scale rotation touch 7-inch 4k kiosk autostart"),
                ("network", "Network & Wi-Fi", "wifi wireless ssid password ethernet ip nmcli"),
                ("persona", "Workspace Mode", "beginner desktop maker dock bar layout persona"),
                ("audio", "Audio & Input", "volume sound speaker mute mouse touchpad natural scroll speed"),
            ]
            self.nav_rows: list[tuple[Gtk.ListBoxRow, str, str]] = []
            for pid, title, kw in pages_meta:
                row = Gtk.ListBoxRow()
                row.set_name(pid)
                lbl = Gtk.Label(label=title, xalign=0)
                lbl.set_margin_top(10)
                lbl.set_margin_bottom(10)
                lbl.set_margin_start(12)
                lbl.set_margin_end(8)
                row.set_child(lbl)
                self.nav_list.append(row)
                self.nav_rows.append((row, title.lower(), kw))

            sidebar.append(self.nav_list)
            body.append(sidebar)
            body.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

            # Right Content Stack
            self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
            self.stack.set_hexpand(True)
            self.stack.set_vexpand(True)

            self.stack.add_named(self._build_hardware_page(), "hardware")
            self.stack.add_named(self._build_gpio_page(), "gpio")
            self.stack.add_named(self._build_display_page(), "display")
            self.stack.add_named(self._build_network_page(), "network")
            self.stack.add_named(self._build_persona_page(), "persona")
            self.stack.add_named(self._build_audio_input_page(), "audio")

            body.append(self.stack)
            self.toast_overlay.set_child(body)
            root.append(self.toast_overlay)
            self.set_content(root)

            self.nav_list.connect("row-selected", self._on_nav_selected)
            self.search_entry.connect("search-changed", self._on_search_changed)

            self._select_page(start_page if start_page in {p[0] for p in pages_meta} else "hardware")
            GLib.timeout_add_seconds(3, self._refresh_telemetry)

        def _toast(self, message: str) -> None:
            self.toast_overlay.add_toast(Adw.Toast.new(message))

        def _select_page(self, page_id: str) -> None:
            for row, _, _ in self.nav_rows:
                if row.get_name() == page_id:
                    self.nav_list.select_row(row)
                    self.stack.set_visible_child_name(page_id)
                    return

        def _on_nav_selected(self, _: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
            if row is not None:
                self.stack.set_visible_child_name(row.get_name())

        def _on_search_changed(self, entry: Gtk.SearchEntry) -> None:
            q = entry.get_text().strip().lower()
            first_match: Gtk.ListBoxRow | None = None
            for row, label, kw in self.nav_rows:
                vis = (not q) or (q in label) or (q in kw)
                row.set_visible(vis)
                if vis and first_match is None:
                    first_match = row
            if q and first_match is not None:
                self.nav_list.select_row(first_match)
                self.stack.set_visible_child_name(first_match.get_name())

        def _scroll_page(self, box: Gtk.Box, max_width: int = 820) -> Gtk.Widget:
            clamp = Adw.Clamp(maximum_size=max_width)
            clamp.set_child(box)
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_child(clamp)
            return sc

        def _make_page_box(self) -> Gtk.Box:
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
            b.set_margin_top(22)
            b.set_margin_bottom(28)
            b.set_margin_start(24)
            b.set_margin_end(24)
            return b

        def _make_switch_row(
            self,
            title: str,
            subtitle: str,
            active: bool,
            on_toggle: Callable[[Gtk.Switch, bool], None],
        ) -> tuple[Adw.ActionRow, Gtk.Switch]:
            row = Adw.ActionRow(title=title, subtitle=subtitle)
            sw = Gtk.Switch(valign=Gtk.Align.CENTER)
            sw.set_active(active)
            guard = {"busy": False}

            def _changed(widget: Gtk.Switch, _pspec: object) -> None:
                if guard["busy"]:
                    return
                on_toggle(widget, widget.get_active())

            sw._berry_guard = guard  # type: ignore[attr-defined]
            sw.connect("notify::active", _changed)
            row.add_suffix(sw)
            row.set_activatable_widget(sw)
            return (row, sw)

        # --- Page 1: Hardware Hub ---
        def _build_hardware_page(self) -> Gtk.Widget:
            box = self._make_page_box()
            snap = get_hardware_snapshot()

            # 4-Tile Hero Dashboard
            grid = Gtk.Grid(column_spacing=12, row_spacing=12, column_homogeneous=True)

            def _tile(label: str, val: str, sub: str) -> tuple[Gtk.Box, Gtk.Label, Gtk.Label]:
                card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
                card.add_css_class("berry-hero-tile")
                l1 = Gtk.Label(label=label, xalign=0)
                l1.add_css_class("berry-metric-label")
                l2 = Gtk.Label(label=val, xalign=0)
                l2.add_css_class("berry-metric-value")
                l3 = Gtk.Label(label=sub, xalign=0, ellipsize=3)
                l3.add_css_class("dim-label")
                card.append(l1)
                card.append(l2)
                card.append(l3)
                return (card, l2, l3)

            temp_str = f"{snap.cpu_temp_c:.1f} °C" if snap.cpu_temp_c is not None else "-- °C"
            t_card, self.lbl_temp_val, self.lbl_temp_sub = _tile(
                "CPU TEMPERATURE", temp_str, "Passive / Fan nominal"
            )
            ram_str = f"{snap.ram_used_mb} MB" if snap.ram_total_mb else "-- MB"
            r_card, self.lbl_ram_val, self.lbl_ram_sub = _tile(
                "MEMORY IN USE", ram_str, f"of {snap.ram_total_mb} MB total"
            )
            pwr_val = "5.0V OK"
            pwr_sub = "No throttling events"
            if snap.throttle and snap.throttle.undervoltage_now:
                pwr_val = "LOW VOLT"
                pwr_sub = "Check USB-C power brick!"
            elif snap.throttle and snap.throttle.throttled_now:
                pwr_val = "THROTTLED"
                pwr_sub = "CPU thermal cap active"
            p_card, self.lbl_pwr_val, self.lbl_pwr_sub = _tile("POWER RAIL", pwr_val, pwr_sub)
            b_card, _, self.lbl_up_sub = _tile(
                "BOARD & UPTIME", snap.board_key.upper(), f"Kernel {snap.kernel} • Up {snap.uptime_str}"
            )

            grid.attach(t_card, 0, 0, 1, 1)
            grid.attach(r_card, 1, 0, 1, 1)
            grid.attach(p_card, 0, 1, 1, 1)
            grid.attach(b_card, 1, 1, 1, 1)
            box.append(grid)

            board_banner = Adw.PreferencesGroup(
                title=snap.board_model,
                description="Toggle Raspberry Pi buses and remote services directly. Root authentication is handled via PolicyKit.",
            )
            ifaces = [
                ("ssh", "SSH Server", "Encrypted terminal access on port 22"),
                ("vnc", "Wayland VNC Server (wayvnc)", "Remote desktop streaming for headless setups"),
                ("i2c", "I2C Bus (SDA1 / SCL1)", "OLED displays, RTC modules, and environmental sensors"),
                ("spi", "SPI Bus (MOSI / MISO / SCLK)", "High-speed e-Paper, TFT displays, and ADCs"),
                ("w1", "1-Wire Bus (GPIO 4)", "DS18B20 temperature probes via dtoverlay=w1-gpio"),
                ("uart", "Serial UART (TXD / RXD)", "Hardware UART console/serial on GPIO 14 & 15"),
                ("pcie", "PCIe External Lane", "NVMe M.2 HAT+ and PCIe peripherals (Raspberry Pi 5)"),
            ]
            for key, title, sub in ifaces:
                def _handle_toggle(sw: Gtk.Switch, desired: bool, k: str = key) -> None:
                    sw.set_sensitive(False)

                    def _done(result: object) -> None:
                        ok, msg = result  # type: ignore[misc]
                        sw.set_sensitive(True)
                        if not ok:
                            sw._berry_guard["busy"] = True  # type: ignore[attr-defined]
                            sw.set_active(not desired)
                            sw._berry_guard["busy"] = False  # type: ignore[attr-defined]
                        self._toast(str(msg))

                    run_bg(lambda: set_interface(k, desired), _done)

                row, _ = self._make_switch_row(title, sub, snap.interfaces.get(key, False), _handle_toggle)
                board_banner.add(row)

            box.append(board_banner)
            return self._scroll_page(box)

        # --- Page 2: Physical 40-Pin GPIO Board & Pin Inspector ---
        def _build_gpio_page(self) -> Gtk.Widget:
            outer = self._make_page_box()

            top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            heading_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            heading_box.set_hexpand(True)
            t_lbl = Gtk.Label(label="Interactive 40-Pin GPIO Header", xalign=0)
            t_lbl.add_css_class("title-3")
            s_lbl = Gtk.Label(
                label="Click any pin on the physical 2x20 header to inspect its electrical limits and live pinctrl state.",
                xalign=0,
            )
            s_lbl.add_css_class("dim-label")
            heading_box.append(t_lbl)
            heading_box.append(s_lbl)
            top_bar.append(heading_box)

            refresh_btn = Gtk.Button(label="Refresh Live Pins", valign=Gtk.Align.CENTER)
            top_bar.append(refresh_btn)
            outer.append(top_bar)

            split_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=18)

            # Left: Physical 2x20 PCB header
            pcb_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            pcb_frame.add_css_class("berry-pcb")
            pcb_grid = Gtk.Grid(column_spacing=10, row_spacing=5, column_homogeneous=True)

            self.live_gpio: dict[int, str] = read_live_gpio_states()

            # Right: Inspector Card
            inspector = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            inspector.add_css_class("berry-card")
            inspector.set_size_request(270, -1)
            inspector.set_valign(Gtk.Align.START)

            self.insp_title = Gtk.Label(label="Select a Pin", xalign=0)
            self.insp_title.add_css_class("title-3")
            self.insp_meta = Gtk.Label(label="Click any pad on the 40-pin header.", xalign=0, wrap=True)
            self.insp_meta.add_css_class("berry-mono")
            self.insp_state = Gtk.Label(label="Live state: --", xalign=0, wrap=True)
            self.insp_state.add_css_class("berry-mono")
            self.insp_notes = Gtk.Label(
                label="Warning: All Raspberry Pi GPIO pins use 3.3V logic. Connecting 5V directly to a GPIO pin will permanently damage the SoC.",
                xalign=0,
                wrap=True,
            )
            self.insp_notes.add_css_class("dim-label")

            inspector.append(self.insp_title)
            inspector.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            inspector.append(self.insp_meta)
            inspector.append(self.insp_state)
            inspector.append(self.insp_notes)

            def _inspect(pin: HeaderPin) -> None:
                self.insp_title.set_label(f"Pin {pin.physical} — {pin.label}")
                bcm_txt = f"BCM GPIO {pin.bcm}" if pin.bcm is not None else "Power / Ground Rail"
                self.insp_meta.set_label(f"Header Pin: {pin.physical}\nSoC Line:   {bcm_txt}\nFunction:   {pin.kind.upper()}")
                if pin.bcm is not None and pin.bcm in self.live_gpio:
                    self.insp_state.set_label(f"Live pinctrl:\n{self.live_gpio[pin.bcm]}")
                elif pin.bcm is not None:
                    self.insp_state.set_label("Live pinctrl: unavailable on host")
                else:
                    self.insp_state.set_label("Fixed power/ground rail (not switchable)")
                self.insp_notes.set_label(pin.notes)

            for idx in range(0, len(HEADER_40_PIN), 2):
                left_pin = HEADER_40_PIN[idx]
                right_pin = HEADER_40_PIN[idx + 1]
                r = idx // 2

                b_left = Gtk.Button(label=f"{left_pin.label}  [{left_pin.physical:02d}]")
                b_left.add_css_class("gpio-pin-btn")
                b_left.add_css_class(left_pin.css_class)
                b_left.connect("clicked", lambda _, p=left_pin: _inspect(p))

                b_right = Gtk.Button(label=f"[{right_pin.physical:02d}]  {right_pin.label}")
                b_right.add_css_class("gpio-pin-btn")
                b_right.add_css_class(right_pin.css_class)
                b_right.connect("clicked", lambda _, p=right_pin: _inspect(p))

                pcb_grid.attach(b_left, 0, r, 1, 1)
                pcb_grid.attach(b_right, 1, r, 1, 1)

            def _do_refresh(_: Gtk.Button) -> None:
                run_bg(
                    read_live_gpio_states,
                    lambda states: (
                        setattr(self, "live_gpio", states),
                        self._toast(f"Read live state for {len(states)} GPIO lines"),
                    ),
                )

            refresh_btn.connect("clicked", _do_refresh)
            _inspect(HEADER_40_PIN[2])  # Pre-select Pin 3 (GPIO2 SDA1)

            pcb_frame.append(pcb_grid)
            pcb_frame.set_hexpand(True)
            split_row.append(pcb_frame)
            split_row.append(inspector)
            outer.append(split_row)

            return self._scroll_page(outer, max_width=920)

        # --- Page 3: Display, Rotation & Kiosk ---
        def _build_display_page(self) -> Gtk.Widget:
            box = self._make_page_box()

            disp_group = Adw.PreferencesGroup(
                title="Display Scaling & Touchscreen Rotation",
                description="Settings persist in ~/.config/berry/displays.json across reboots.",
            )

            outputs = list_wayland_outputs()
            out_names = [o["name"] for o in outputs if o.get("name")] or ["HDMI-A-1"]

            out_row = Adw.ActionRow(title="Target Display", subtitle="Connected Wayland output")
            out_dd = Gtk.DropDown.new_from_strings(out_names)
            out_dd.set_valign(Gtk.Align.CENTER)
            out_row.add_suffix(out_dd)
            disp_group.add(out_row)

            scales = ["100% (1080p Desktop)", "125% (5\"-7\" Touchscreen)", "150% (QHD / HiDPI)", "200% (4K UHD)"]
            scale_vals = [1.0, 1.25, 1.5, 2.0]
            scale_row = Adw.ActionRow(title="UI Scale Factor", subtitle="Sharp fractional Wayland scaling")
            scale_dd = Gtk.DropDown.new_from_strings(scales)
            scale_dd.set_valign(Gtk.Align.CENTER)
            scale_row.add_suffix(scale_dd)
            disp_group.add(scale_row)

            rots = ["Normal (Landscape)", "90° Clockwise", "180° Inverted (Touchscreen Flip)", "270° Counter-Clockwise"]
            rot_vals = ["normal", "90", "180", "270"]
            rot_row = Adw.ActionRow(title="Orientation", subtitle="Rotates both screen output and touch matrix")
            rot_dd = Gtk.DropDown.new_from_strings(rots)
            rot_dd.set_valign(Gtk.Align.CENTER)
            rot_row.add_suffix(rot_dd)
            disp_group.add(rot_row)

            apply_row = Adw.ActionRow(
                title="Apply Display Settings",
                subtitle="Or reset to automatic EDID/DPI detection",
            )
            auto_btn = Gtk.Button(label="Auto-Detect", valign=Gtk.Align.CENTER)
            auto_btn.connect(
                "clicked",
                lambda _: run_bg(
                    lambda: subprocess.run(["/usr/local/bin/berry-autoscale.py", "--auto"], check=False),
                    lambda _: self._toast("Applied automatic EDID display scale"),
                ),
            )
            save_btn = Gtk.Button(label="Apply & Save", valign=Gtk.Align.CENTER)
            save_btn.add_css_class("suggested-action")

            def _apply_disp(_: Gtk.Button) -> None:
                name = out_names[out_dd.get_selected()]
                sc = scale_vals[scale_dd.get_selected()]
                tr = rot_vals[rot_dd.get_selected()]
                run_bg(lambda: apply_display_config(name, sc, tr), lambda r: self._toast(r[1]))  # type: ignore[index]

            save_btn.connect("clicked", _apply_disp)
            apply_row.add_suffix(auto_btn)
            apply_row.add_suffix(save_btn)
            disp_group.add(apply_row)
            box.append(disp_group)

            # Kiosk Mode helper (solves #1 Reddit labwc migration headache)
            kiosk_group = Adw.PreferencesGroup(
                title="Kiosk Mode & Boot URL",
                description="Launch Chromium fullscreen into a dashboard or signage URL on login. Leave empty to disable.",
            )
            kiosk_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            kiosk_box.set_margin_top(6)
            kiosk_entry = Gtk.Entry(placeholder_text="https://homeassistant.local:8123")
            kiosk_entry.set_text(read_kiosk_url())
            kiosk_entry.set_hexpand(True)
            kiosk_save = Gtk.Button(label="Save Kiosk")
            kiosk_save.connect(
                "clicked",
                lambda _: self._toast(save_kiosk_url(kiosk_entry.get_text())[1]),
            )
            kiosk_clear = Gtk.Button(label="Disable")
            kiosk_clear.connect(
                "clicked",
                lambda _: (kiosk_entry.set_text(""), self._toast(save_kiosk_url("")[1])),
            )
            kiosk_box.append(kiosk_entry)
            kiosk_box.append(kiosk_save)
            kiosk_box.append(kiosk_clear)
            kiosk_group.add(kiosk_box)
            box.append(kiosk_group)

            return self._scroll_page(box)

        # --- Page 4: Network & Wi-Fi ---
        def _build_network_page(self) -> Gtk.Widget:
            box = self._make_page_box()

            status_group = Adw.PreferencesGroup(title="Connection Status")
            self.ip_row = Adw.ActionRow(title="Local IP Addresses", subtitle=read_ip_summary())
            scan_btn = Gtk.Button(label="Scan Wi-Fi", valign=Gtk.Align.CENTER)
            self.ip_row.add_suffix(scan_btn)
            status_group.add(self.ip_row)
            box.append(status_group)

            self.wifi_list_box = Gtk.ListBox()
            self.wifi_list_box.set_selection_mode(Gtk.SelectionMode.NONE)
            self.wifi_list_box.add_css_class("boxed-list")

            wifi_group = Adw.PreferencesGroup(
                title="Available Wi-Fi Networks",
                description="Managed by NetworkManager.",
            )
            wifi_group.add(self.wifi_list_box)
            box.append(wifi_group)

            def _clear_wifi_rows() -> None:
                child = self.wifi_list_box.get_first_child()
                while child is not None:
                    nxt = child.get_next_sibling()
                    self.wifi_list_box.remove(child)
                    child = nxt

            def _prompt_wifi_connect(net: WifiNetwork) -> None:
                if net.security.lower() in ("open", "--", ""):
                    self._toast(f"Connecting to {net.ssid}...")
                    run_bg(
                        lambda: connect_wifi(net.ssid, None),
                        lambda r: (self._toast(r[1]), _trigger_scan()),  # type: ignore[index]
                    )
                    return

                dlg = Gtk.Window(transient_for=self, modal=True, title=f"Connect to {net.ssid}")
                dlg.set_default_size(380, 190)
                d_root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                d_root.append(Adw.HeaderBar())
                d_body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
                d_body.set_margin_top(16)
                d_body.set_margin_bottom(18)
                d_body.set_margin_start(18)
                d_body.set_margin_end(18)

                pwd = Gtk.PasswordEntry(show_peek_icon=True)
                pwd.props.placeholder_text = "Wi-Fi Password"
                d_body.append(Gtk.Label(label=f"Password for {net.ssid} ({net.security})", xalign=0))
                d_body.append(pwd)

                btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.END)
                c_btn = Gtk.Button(label="Cancel")
                c_btn.connect("clicked", lambda _: dlg.close())
                ok_btn = Gtk.Button(label="Connect")
                ok_btn.add_css_class("suggested-action")

                def _submit(_: object) -> None:
                    secret = pwd.get_text()
                    dlg.close()
                    self._toast(f"Connecting to {net.ssid}...")
                    run_bg(
                        lambda: connect_wifi(net.ssid, secret),
                        lambda r: (self._toast(r[1]), _trigger_scan()),  # type: ignore[index]
                    )

                ok_btn.connect("clicked", _submit)
                pwd.connect("activate", _submit)
                btn_row.append(c_btn)
                btn_row.append(ok_btn)
                d_body.append(btn_row)
                d_root.append(d_body)
                dlg.set_child(d_root)
                dlg.present()

            def _populate(nets: object) -> None:
                scan_btn.set_sensitive(True)
                self.ip_row.set_subtitle(read_ip_summary())
                _clear_wifi_rows()
                items: list[WifiNetwork] = nets  # type: ignore[assignment]
                if not items:
                    self.wifi_list_box.append(
                        Adw.ActionRow(
                            title="No Wi-Fi networks found",
                            subtitle="Check that your Pi's wireless radio is enabled.",
                        )
                    )
                    return
                for net in items[:16]:
                    badge = "Connected  •  " if net.active else ""
                    row = Adw.ActionRow(
                        title=net.ssid,
                        subtitle=f"{badge}Signal {net.signal}%  •  {net.security}",
                    )
                    btn = Gtk.Button(
                        label="Connected" if net.active else "Connect",
                        valign=Gtk.Align.CENTER,
                    )
                    btn.set_sensitive(not net.active)
                    if not net.active:
                        btn.connect("clicked", lambda _, n=net: _prompt_wifi_connect(n))
                    row.add_suffix(btn)
                    self.wifi_list_box.append(row)

            def _trigger_scan(*_: object) -> None:
                scan_btn.set_sensitive(False)
                run_bg(read_wifi_networks, _populate)

            scan_btn.connect("clicked", _trigger_scan)
            _trigger_scan()
            return self._scroll_page(box)

        # --- Page 5: Workspace Mode (Personas) ---
        def _build_persona_page(self) -> Gtk.Widget:
            box = self._make_page_box()
            group = Adw.PreferencesGroup(
                title="Workspace Mode",
                description="Changes the Waybar layout, floating dock, and animation profile live—no reboot required.",
            )
            modes = [
                (
                    "beginner",
                    "Beginner Mode",
                    "38px top bar + large 58px floating bottom dock, simplified controls, touch-friendly spacing.",
                ),
                (
                    "desktop",
                    "Desktop Mode (Default)",
                    "34px top system bar + 52px floating bottom dock with quick launchers and open windows.",
                ),
                (
                    "maker",
                    "Maker Mode (Ultra-Low RAM)",
                    "Single 28px engineering bar with live CPU %, RAM, °C, and IP. No bottom dock, animations off.",
                ),
            ]
            for pid, title, desc in modes:
                row = Adw.ActionRow(title=title, subtitle=desc)
                btn = Gtk.Button(label=f"Activate {title.split()[0]}", valign=Gtk.Align.CENTER)
                btn.add_css_class("suggested-action" if pid == "desktop" else "flat")

                def _switch(_: Gtk.Button, p: str = pid, t: str = title) -> None:
                    run_bg(
                        lambda: subprocess.run(["berry-firstboot", "--apply", p], check=False),
                        lambda _: self._toast(f"Switched to {t}"),
                    )

                btn.connect("clicked", _switch)
                row.add_suffix(btn)
                group.add(row)

            box.append(group)
            return self._scroll_page(box)

        # --- Page 6: Audio & Input ---
        def _build_audio_input_page(self) -> Gtk.Widget:
            box = self._make_page_box()

            vol, muted = get_audio_volume()
            audio_group = Adw.PreferencesGroup(title="Sound Output")

            vol_row = Adw.ActionRow(title="Output Volume", subtitle=f"{vol}%")
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 120, 5)
            scale.set_value(vol)
            scale.set_size_request(220, -1)
            scale.set_valign(Gtk.Align.CENTER)
            scale.connect(
                "value-changed",
                lambda s: (
                    vol_row.set_subtitle(f"{int(s.get_value())}%"),
                    set_audio_volume(int(s.get_value())),
                ),
            )
            vol_row.add_suffix(scale)
            audio_group.add(vol_row)

            mute_row, _ = self._make_switch_row(
                "Mute Audio",
                "Silence default PipeWire / PulseAudio output sink",
                muted,
                lambda _sw, active: set_audio_volume(int(scale.get_value()), muted=active),
            )
            audio_group.add(mute_row)
            box.append(audio_group)

            input_group = Adw.PreferencesGroup(
                title="Mouse & Touchpad",
                description="Writes to ~/.config/labwc/rc.xml and hot-reloads labwc.",
            )
            self._nat_scroll = False
            self._ptr_speed = 0.0

            def _apply_input() -> None:
                ok = update_labwc_input(self._nat_scroll, self._ptr_speed)
                self._toast("Updated labwc input config" if ok else "Saved input preference")

            ns_row, _ = self._make_switch_row(
                "Natural Scrolling",
                "Invert scroll direction to match touchscreens and trackpads",
                False,
                lambda _sw, active: (setattr(self, "_nat_scroll", active), _apply_input()),
            )
            input_group.add(ns_row)

            spd_row = Adw.ActionRow(title="Pointer Acceleration", subtitle="0.00 (Default)")
            spd_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, -0.8, 0.8, 0.1)
            spd_scale.set_value(0.0)
            spd_scale.set_size_request(200, -1)
            spd_scale.set_valign(Gtk.Align.CENTER)
            spd_scale.connect(
                "value-changed",
                lambda s: (
                    spd_row.set_subtitle(f"{s.get_value():+.2f}"),
                    setattr(self, "_ptr_speed", float(s.get_value())),
                    _apply_input(),
                ),
            )
            spd_row.add_suffix(spd_scale)
            input_group.add(spd_row)
            box.append(input_group)

            return self._scroll_page(box)

        def _refresh_telemetry(self) -> bool:
            snap = get_hardware_snapshot()
            if snap.cpu_temp_c is not None:
                self.lbl_temp_val.set_label(f"{snap.cpu_temp_c:.1f} °C")
                if snap.cpu_temp_c >= 80:
                    self.lbl_temp_sub.set_label("Hot — thermal limit near")
                elif snap.cpu_temp_c >= 68:
                    self.lbl_temp_sub.set_label("Warm under load")
                else:
                    self.lbl_temp_sub.set_label("Cool & nominal")
            if snap.ram_total_mb:
                self.lbl_ram_val.set_label(f"{snap.ram_used_mb} MB")
                self.lbl_ram_sub.set_label(f"of {snap.ram_total_mb} MB total")
            self.lbl_up_sub.set_label(f"Kernel {snap.kernel} • Up {snap.uptime_str}")
            return True

    class BerrySettingsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.settings")
            self.initial_page = initial_page

        def do_activate(self) -> None:
            apply_berry_theme()
            BerrySettingsWindow(self, self.initial_page).present()

    return BerrySettingsApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Settings & Hardware Hub")
    parser.add_argument("--page", default="hardware", help="Initial page (hardware|gpio|display|network|persona|audio)")
    parser.add_argument("--dump-snapshot", action="store_true", help="Print hardware snapshot and exit")
    args = parser.parse_args(argv)

    if args.dump_snapshot:
        print(get_hardware_snapshot())
        return 0

    try:
        return _run_gtk_app(args.page)
    except ImportError as exc:
        print(f"GTK4/libadwaita runtime not available on this host: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

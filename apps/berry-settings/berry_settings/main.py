"""Pi Hardware & System Control (raspi-config GUI replacement).

- Pure GTK4, 1024x600-optimized high-density industrial layout.
- Fixed 180px #181818 left sidebar + scrollable #121212 right panel.
- Tabs: Interfaces | GPIO Monitor | Display & Power | Network
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import threading
from typing import Callable

from berry_settings.drawer import _get_brightness_pct, _set_brightness_pct
from berry_settings.gpio import HEADER_40_PIN, HeaderPin, PinLiveState, read_live_gpio_states
from berry_settings.hardware import (
    WifiNetwork,
    apply_dhcp_auto,
    apply_display_config,
    apply_static_ip,
    connect_wifi,
    get_hardware_snapshot,
    list_wayland_outputs,
    read_kiosk_url,
    read_network_diagnostics,
    read_undervoltage_log,
    read_wifi_networks,
    save_kiosk_url,
    set_fan_threshold,
    set_interface,
)
from berry_settings.theme import apply_berry_theme


def _run_gtk_settings(initial_page: str) -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    def run_bg(task: Callable[[], object], on_done: Callable[[object], None]) -> None:
        def _worker() -> None:
            res = task()
            GLib.idle_add(lambda: (on_done(res) and False))

        threading.Thread(target=_worker, daemon=True).start()

    class HardwareControlWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application, start_page: str) -> None:
            super().__init__(application=app, title="Hardware & System Control")
            self.set_default_size(880, 530)

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

            body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            body.set_hexpand(True)
            body.set_vexpand(True)

            # 1. Fixed 180px Sidebar (#181818)
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            sidebar.set_size_request(180, -1)
            sidebar.add_css_class("berry-sidebar")

            brand = Gtk.Label(label="SYSTEM CONTROL", xalign=0)
            brand.add_css_class("section-header")
            brand.set_margin_top(10)
            brand.set_margin_bottom(10)
            brand.set_margin_start(12)
            sidebar.append(brand)
            sidebar.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.nav_buttons: dict[str, Gtk.Button] = {}
            tabs = [
                ("interfaces", "INTERFACES"),
                ("gpio", "GPIO MONITOR"),
                ("display", "DISPLAY & POWER"),
                ("network", "NETWORK"),
            ]
            for pid, label in tabs:
                btn = Gtk.Button()
                lbl = Gtk.Label(label=label, xalign=0)
                lbl.add_css_class("mono")
                btn.set_child(lbl)
                btn.add_css_class("nav-btn")
                btn.connect("clicked", lambda _b, p=pid: self._switch_page(p))
                sidebar.append(btn)
                self.nav_buttons[pid] = btn

            spacer = Gtk.Box()
            spacer.set_vexpand(True)
            sidebar.append(spacer)

            # Compact live board telemetry footer inside sidebar
            snap = get_hardware_snapshot()
            self.sb_telemetry = Gtk.Label(
                label=self._fmt_sidebar_stats(snap),
                xalign=0,
            )
            self.sb_telemetry.add_css_class("mono")
            self.sb_telemetry.add_css_class("text-secondary")
            self.sb_telemetry.set_margin_start(10)
            self.sb_telemetry.set_margin_end(8)
            self.sb_telemetry.set_margin_bottom(10)
            sidebar.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            sidebar.append(self.sb_telemetry)

            body.append(sidebar)

            # 2. Scrollable Right Panel + Bottom 26px Status Strip
            right_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            right_col.set_hexpand(True)
            right_col.set_vexpand(True)

            self.stack = Gtk.Stack()
            self.stack.set_hexpand(True)
            self.stack.set_vexpand(True)
            self.stack.add_named(self._build_interfaces_tab(), "interfaces")
            self.stack.add_named(self._build_gpio_tab(), "gpio")
            self.stack.add_named(self._build_display_power_tab(), "display")
            self.stack.add_named(self._build_network_tab(), "network")
            right_col.append(self.stack)

            right_col.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            status_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            status_bar.add_css_class("berry-topbar")
            status_bar.set_size_request(-1, 26)
            self.status_lbl = Gtk.Label(label=f"READY  |  {snap.board_model}  |  KERNEL {snap.kernel}", xalign=0)
            self.status_lbl.add_css_class("mono")
            self.status_lbl.add_css_class("text-secondary")
            self.status_lbl.set_margin_start(10)
            status_bar.append(self.status_lbl)
            right_col.append(status_bar)

            body.append(right_col)
            outer.append(body)
            self.set_child(outer)

            alias = {"hardware": "interfaces"}.get(start_page, start_page)
            self._switch_page(alias if alias in self.nav_buttons else "interfaces")
            GLib.timeout_add_seconds(3, self._tick_telemetry)

        def _fmt_sidebar_stats(self, snap: object) -> str:
            s = snap  # type: ignore[assignment]
            t = f"{s.cpu_temp_c:.1f}°C" if s.cpu_temp_c is not None else "--°C"
            return f"CPU : {t}\nRAM : {s.ram_used_mb}/{s.ram_total_mb}M\nUP  : {s.uptime_str}"

        def _set_status(self, msg: str) -> None:
            self.status_lbl.set_label(msg)

        def _switch_page(self, page_id: str) -> None:
            self.stack.set_visible_child_name(page_id)
            for pid, btn in self.nav_buttons.items():
                btn.remove_css_class("nav-btn")
                btn.remove_css_class("nav-btn-active")
                btn.add_css_class("nav-btn-active" if pid == page_id else "nav-btn")

        def _scroll(self, child: Gtk.Widget) -> Gtk.Widget:
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_child(child)
            return sc

        def _panel_box(self) -> Gtk.Box:
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            b.set_margin_top(12)
            b.set_margin_bottom(14)
            b.set_margin_start(14)
            b.set_margin_end(14)
            return b

        # --- TAB 1: INTERFACES ---
        def _build_interfaces_tab(self) -> Gtk.Widget:
            box = self._panel_box()
            snap = get_hardware_snapshot()

            hdr = Gtk.Label(label="HARDWARE BUSES & REMOTE INTERFACES", xalign=0)
            hdr.add_css_class("section-header")
            box.append(hdr)

            specs = [
                ("ssh", "SSH", "OpenSSH daemon (port 22)", "systemd: ssh.service"),
                ("vnc", "VNC", "Wayland remote desktop (wayvnc)", "systemd: wayvnc.service"),
                ("spi", "SPI", "Hardware SPI0/SPI1 bus", "config.txt: dtparam=spi=on"),
                ("i2c", "I2C", "Hardware I2C1 bus (GPIO 2/3)", "config.txt: dtparam=i2c_arm=on"),
                ("uart", "Serial / UART", "GPIO 14/15 hardware serial", "config.txt: enable_uart=1"),
                ("w1", "1-Wire", "Dallas 1-Wire probe bus (GPIO 4)", "config.txt: dtoverlay=w1-gpio"),
                ("pcie", "PCIe Lane", "External PCIe Gen2/NVMe (Pi 5)", "config.txt: dtparam=pciex1=on"),
            ]

            table = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            table.add_css_class("surface-block")

            for key, title, desc, param in specs:
                row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                row.add_css_class("row-line")

                meta = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
                meta.set_hexpand(True)
                t_lbl = Gtk.Label(label=f"{title}  —  {desc}", xalign=0)
                p_lbl = Gtk.Label(label=param, xalign=0)
                p_lbl.add_css_class("mono")
                p_lbl.add_css_class("text-muted")
                meta.append(t_lbl)
                meta.append(p_lbl)
                row.append(meta)

                is_on = snap.interfaces.get(key, False)
                btn = Gtk.Button(label="ON" if is_on else "OFF")
                btn.set_size_request(72, 32)
                btn.add_css_class("state-on" if is_on else "state-off")

                def _toggle(b: Gtk.Button, k: str = key) -> None:
                    desired = (b.get_label() or "OFF") == "OFF"
                    b.set_sensitive(False)
                    self._set_status(f"APPLYING {k.upper()} -> {'ON' if desired else 'OFF'}...")

                    def _done(res: object) -> None:
                        ok, msg = res  # type: ignore[misc]
                        final = desired if ok else (not desired)
                        b.set_label("ON" if final else "OFF")
                        b.remove_css_class("state-on")
                        b.remove_css_class("state-off")
                        b.add_css_class("state-on" if final else "state-off")
                        b.set_sensitive(True)
                        self._set_status(str(msg))

                    run_bg(lambda: set_interface(k, desired), _done)

                btn.connect("clicked", _toggle)
                row.append(btn)
                table.append(row)

            box.append(table)
            return self._scroll(box)

        # --- TAB 2: GPIO MONITOR (Compact 40-pin physical diagram + live HIGH/LOW & IN/OUT/PWM) ---
        def _build_gpio_tab(self) -> Gtk.Widget:
            box = self._panel_box()

            top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            hdr = Gtk.Label(label="40-PIN PHYSICAL HEADER  (3.3V LOGIC ONLY)", xalign=0)
            hdr.add_css_class("section-header")
            hdr.set_hexpand(True)
            top.append(hdr)

            refresh_btn = Gtk.Button(label="POLL PINS")
            refresh_btn.add_css_class("mono")
            top.append(refresh_btn)
            box.append(top)

            # Selected Pin Inspector Strip (dense mono bar at top so full 20-row header fits underneath)
            self.pin_inspector = Gtk.Label(
                label="PIN 03 | GPIO 2 (SDA1) | I2C1 Data (fixed 1.8k pull-up to 3.3V).",
                xalign=0,
                wrap=True,
            )
            self.pin_inspector.add_css_class("mono")
            self.pin_inspector.add_css_class("surface-elevated")
            box.append(self.pin_inspector)

            self.live_gpio: dict[int, PinLiveState] = read_live_gpio_states()
            self.pin_buttons: list[tuple[Gtk.Button, HeaderPin, bool]] = []

            board = Gtk.Grid(column_spacing=6, row_spacing=2, column_homogeneous=True)
            board.add_css_class("gpio-board")

            for idx in range(0, len(HEADER_40_PIN), 2):
                lp = HEADER_40_PIN[idx]
                rp = HEADER_40_PIN[idx + 1]
                r = idx // 2

                for col, pin, is_left in ((0, lp, True), (1, rp, False)):
                    btn = Gtk.Button(label=self._format_pin_cell(pin, is_left))
                    btn.add_css_class("gpio-cell")
                    btn.add_css_class(pin.css_class)
                    btn.connect("clicked", lambda _b, p=pin: self._inspect_pin(p))
                    board.attach(btn, col, r, 1, 1)
                    self.pin_buttons.append((btn, pin, is_left))

            def _poll(_: Gtk.Button) -> None:
                def _apply(states: object) -> None:
                    self.live_gpio = states  # type: ignore[assignment]
                    for b, p, left in self.pin_buttons:
                        b.set_label(self._format_pin_cell(p, left))
                    self._set_status(f"GPIO POLL OK: {len(self.live_gpio)} SOC LINES READ")

                run_bg(read_live_gpio_states, _apply)

            refresh_btn.connect("clicked", _poll)
            box.append(board)
            return self._scroll(box)

        def _format_pin_cell(self, pin: HeaderPin, is_left: bool) -> str:
            if pin.bcm is None:
                state_txt = "RAIL"
            elif pin.bcm in self.live_gpio:
                st = self.live_gpio[pin.bcm]
                state_txt = f"{st.mode:<3s} {st.level:<4s}"
            else:
                state_txt = f"BCM{pin.bcm:02d}   "

            if is_left:
                return f"{pin.physical:02d} | {pin.short:<5s} | {state_txt}"
            return f"{state_txt} | {pin.short:<5s} | {pin.physical:02d}"

        def _inspect_pin(self, pin: HeaderPin) -> None:
            st = self.live_gpio.get(pin.bcm) if pin.bcm is not None else None
            live_str = f"MODE={st.mode} LEVEL={st.level} ({st.raw})" if st else "FIXED RAIL / HOST SIM"
            self.pin_inspector.set_label(f"PIN {pin.physical:02d} | {pin.label} | {live_str}\n{pin.notes}")

        # --- TAB 3: DISPLAY & POWER ---
        def _build_display_power_tab(self) -> Gtk.Widget:
            box = self._panel_box()

            outputs = list_wayland_outputs()
            out_name = outputs[0]["name"] if (outputs and outputs[0].get("name")) else "HDMI-A-1"

            # Rotation & Scale block
            disp_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            disp_blk.add_css_class("surface-block")

            d_hdr = Gtk.Label(label=f"DISPLAY GEOMETRY  ({out_name})", xalign=0)
            d_hdr.add_css_class("section-header")
            disp_blk.append(d_hdr)

            self.sel_scale = 1.0
            self.sel_rot = "normal"

            rot_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            rot_lbl = Gtk.Label(label="ROTATION :", xalign=0)
            rot_lbl.add_css_class("mono")
            rot_lbl.set_size_request(100, -1)
            rot_row.append(rot_lbl)

            for title, val in (("0°", "normal"), ("90°", "90"), ("180°", "180"), ("270°", "270")):
                rb = Gtk.Button(label=title)
                rb.add_css_class("mono")
                rb.connect(
                    "clicked",
                    lambda _b, v=val: (
                        setattr(self, "sel_rot", v),
                        run_bg(
                            lambda: apply_display_config(out_name, self.sel_scale, self.sel_rot),
                            lambda r: self._set_status(r[1]),  # type: ignore[index]
                        ),
                    ),
                )
                rot_row.append(rb)
            disp_blk.append(rot_row)

            sc_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            sc_lbl = Gtk.Label(label="UI SCALE :", xalign=0)
            sc_lbl.add_css_class("mono")
            sc_lbl.set_size_request(100, -1)
            sc_row.append(sc_lbl)

            for title, sval in (("1.0x (1024x600/1080p)", 1.0), ("1.25x", 1.25), ("1.5x", 1.5), ("2.0x (4K)", 2.0)):
                sb = Gtk.Button(label=title)
                sb.add_css_class("mono")
                sb.connect(
                    "clicked",
                    lambda _b, sv=sval: (
                        setattr(self, "sel_scale", sv),
                        run_bg(
                            lambda: apply_display_config(out_name, self.sel_scale, self.sel_rot),
                            lambda r: self._set_status(r[1]),  # type: ignore[index]
                        ),
                    ),
                )
                sc_row.append(sb)
            disp_blk.append(sc_row)

            # Backlight slider
            br_pct = _get_brightness_pct()
            bl_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            bl_lbl = Gtk.Label(label="BACKLIGHT:", xalign=0)
            bl_lbl.add_css_class("mono")
            bl_lbl.set_size_request(100, -1)
            bl_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 5, 100, 5)
            bl_scale.set_hexpand(True)
            bl_scale.set_draw_value(False)
            bl_scale.set_value(br_pct if br_pct is not None else 100)
            bl_scale.set_sensitive(br_pct is not None)
            bl_scale.connect("value-changed", lambda s: _set_brightness_pct(int(s.get_value())))
            bl_row.append(bl_lbl)
            bl_row.append(bl_scale)
            disp_blk.append(bl_row)

            # Fan threshold row
            fan_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            fan_lbl = Gtk.Label(label="PWM FAN  :", xalign=0)
            fan_lbl.add_css_class("mono")
            fan_lbl.set_size_request(100, -1)
            fan_row.append(fan_lbl)
            for tc in (60, 70, 80):
                fb = Gtk.Button(label=f"{tc}°C")
                fb.add_css_class("mono")
                fb.connect(
                    "clicked",
                    lambda _b, t=tc: run_bg(lambda: set_fan_threshold(t), lambda r: self._set_status(r[1])),  # type: ignore[index]
                )
                fan_row.append(fb)
            disp_blk.append(fan_row)

            # Kiosk URL
            k_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            k_lbl = Gtk.Label(label="KIOSK URL:", xalign=0)
            k_lbl.add_css_class("mono")
            k_lbl.set_size_request(100, -1)
            k_ent = Gtk.Entry(placeholder_text="https://dashboard.local (blank = off)")
            k_ent.set_text(read_kiosk_url())
            k_ent.set_hexpand(True)
            k_ent.add_css_class("mono")
            k_btn = Gtk.Button(label="SAVE")
            k_btn.add_css_class("mono")
            k_btn.connect("clicked", lambda _: self._set_status(save_kiosk_url(k_ent.get_text())[1]))
            k_row.append(k_lbl)
            k_row.append(k_ent)
            k_row.append(k_btn)
            disp_blk.append(k_row)

            box.append(disp_blk)

            # Undervoltage & Throttling Log
            uv_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            uv_blk.add_css_class("surface-block")
            uv_hdr = Gtk.Label(label="UNDERVOLTAGE & THROTTLING DIAGNOSTIC LOG", xalign=0)
            uv_hdr.add_css_class("section-header")
            uv_blk.append(uv_hdr)

            uv_txt = Gtk.Label(label="\n".join(read_undervoltage_log()), xalign=0, selectable=True)
            uv_txt.add_css_class("mono")
            uv_txt.add_css_class("text-secondary")
            uv_blk.append(uv_txt)
            box.append(uv_blk)

            return self._scroll(box)

        # --- TAB 4: NETWORK (Diagnostics, Wi-Fi Connect, Static IP) ---
        def _build_network_tab(self) -> Gtk.Widget:
            box = self._panel_box()

            diag = read_network_diagnostics()
            self.active_conn_name = diag["conn"]

            diag_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            diag_blk.add_css_class("surface-block")
            d_hdr = Gtk.Label(label="ACTIVE INTERFACE DIAGNOSTICS", xalign=0)
            d_hdr.add_css_class("section-header")
            diag_blk.append(d_hdr)

            self.diag_lbl = Gtk.Label(
                label=(
                    f"IFACE : {diag['iface']:<12s}  PROFILE : {diag['conn'] or '--'}\n"
                    f"IPV4  : {diag['ip']:<16s}  GATEWAY : {diag['gw']}  DNS : {diag['dns']}"
                ),
                xalign=0,
                selectable=True,
            )
            self.diag_lbl.add_css_class("mono")
            diag_blk.append(self.diag_lbl)
            box.append(diag_blk)

            # Static IP Configuration Block
            sip_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            sip_blk.add_css_class("surface-block")
            s_hdr = Gtk.Label(label="IPV4 CONFIGURATION (STATIC / DHCP)", xalign=0)
            s_hdr.add_css_class("section-header")
            sip_blk.append(s_hdr)

            fields_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            e_ip = Gtk.Entry(placeholder_text="IP/CIDR (192.168.1.50/24)")
            e_ip.add_css_class("mono")
            e_ip.set_hexpand(True)
            e_gw = Gtk.Entry(placeholder_text="Gateway (192.168.1.1)")
            e_gw.add_css_class("mono")
            e_dns = Gtk.Entry(placeholder_text="DNS (1.1.1.1)")
            e_dns.add_css_class("mono")
            fields_row.append(e_ip)
            fields_row.append(e_gw)
            fields_row.append(e_dns)
            sip_blk.append(fields_row)

            act_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            btn_static = Gtk.Button(label="APPLY STATIC IP")
            btn_static.add_css_class("accent-active")
            btn_static.add_css_class("mono")
            btn_dhcp = Gtk.Button(label="RESTORE DHCP")
            btn_dhcp.add_css_class("mono")

            btn_static.connect(
                "clicked",
                lambda _: run_bg(
                    lambda: apply_static_ip(self.active_conn_name, e_ip.get_text(), e_gw.get_text(), e_dns.get_text()),
                    lambda r: (self._set_status(r[1]), self._refresh_net_diag()),  # type: ignore[index]
                ),
            )
            btn_dhcp.connect(
                "clicked",
                lambda _: run_bg(
                    lambda: apply_dhcp_auto(self.active_conn_name),
                    lambda r: (self._set_status(r[1]), self._refresh_net_diag()),  # type: ignore[index]
                ),
            )
            act_row.append(btn_static)
            act_row.append(btn_dhcp)
            sip_blk.append(act_row)
            box.append(sip_blk)

            # Wi-Fi List + Inline Password Bar
            wifi_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            wifi_blk.add_css_class("surface-block")

            w_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            w_hdr = Gtk.Label(label="WIRELESS NETWORKS", xalign=0)
            w_hdr.add_css_class("section-header")
            w_hdr.set_hexpand(True)
            scan_btn = Gtk.Button(label="RESCAN")
            scan_btn.add_css_class("mono")
            w_top.append(w_hdr)
            w_top.append(scan_btn)
            wifi_blk.append(w_top)

            conn_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.wifi_ssid_ent = Gtk.Entry(placeholder_text="SSID")
            self.wifi_ssid_ent.add_css_class("mono")
            self.wifi_pwd_ent = Gtk.PasswordEntry(show_peek_icon=True)
            self.wifi_pwd_ent.props.placeholder_text = "PSK / Password (empty if open)"
            self.wifi_pwd_ent.set_hexpand(True)
            join_btn = Gtk.Button(label="JOIN")
            join_btn.add_css_class("mono")
            conn_bar.append(self.wifi_ssid_ent)
            conn_bar.append(self.wifi_pwd_ent)
            conn_bar.append(join_btn)
            wifi_blk.append(conn_bar)

            self.wifi_list = Gtk.ListBox()
            self.wifi_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
            wifi_blk.append(self.wifi_list)
            box.append(wifi_blk)

            self.current_nets: list[WifiNetwork] = []

            def _on_row_pick(_lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
                if row is not None and 0 <= row.get_index() < len(self.current_nets):
                    self.wifi_ssid_ent.set_text(self.current_nets[row.get_index()].ssid)

            self.wifi_list.connect("row-selected", _on_row_pick)

            def _render_nets(nets: object) -> None:
                scan_btn.set_sensitive(True)
                self._refresh_net_diag()
                child = self.wifi_list.get_first_child()
                while child is not None:
                    nxt = child.get_next_sibling()
                    self.wifi_list.remove(child)
                    child = nxt
                self.current_nets = nets  # type: ignore[assignment]
                if not self.current_nets:
                    lbl = Gtk.Label(label="No WLAN networks detected.", xalign=0)
                    lbl.add_css_class("mono")
                    lbl.add_css_class("text-muted")
                    self.wifi_list.append(lbl)
                    return
                for n in self.current_nets[:14]:
                    tag = "*ACTIVE" if n.active else "       "
                    r_lbl = Gtk.Label(
                        label=f"{tag}  {n.signal:3d}%  {n.security:<10s}  {n.ssid}",
                        xalign=0,
                    )
                    r_lbl.add_css_class("mono")
                    if n.active:
                        r_lbl.add_css_class("text-ok")
                    self.wifi_list.append(r_lbl)

            def _do_scan(*_: object) -> None:
                scan_btn.set_sensitive(False)
                run_bg(read_wifi_networks, _render_nets)

            def _do_join(*_: object) -> None:
                ssid = self.wifi_ssid_ent.get_text().strip()
                pwd = self.wifi_pwd_ent.get_text() or None
                if not ssid:
                    return
                self._set_status(f"CONNECTING TO {ssid}...")
                run_bg(lambda: connect_wifi(ssid, pwd), lambda r: (self._set_status(r[1]), _do_scan()))  # type: ignore[index]

            scan_btn.connect("clicked", _do_scan)
            join_btn.connect("clicked", _do_join)
            _do_scan()

            return self._scroll(box)

        def _refresh_net_diag(self) -> None:
            d = read_network_diagnostics()
            self.active_conn_name = d["conn"]
            self.diag_lbl.set_label(
                f"IFACE : {d['iface']:<12s}  PROFILE : {d['conn'] or '--'}\n"
                f"IPV4  : {d['ip']:<16s}  GATEWAY : {d['gw']}  DNS : {d['dns']}"
            )

        def _tick_telemetry(self) -> bool:
            snap = get_hardware_snapshot()
            self.sb_telemetry.set_label(self._fmt_sidebar_stats(snap))
            return True

    class HardwareControlApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.settings")

        def do_activate(self) -> None:
            apply_berry_theme()
            HardwareControlWindow(self, initial_page).present()

    return HardwareControlApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Pi Hardware & System Control")
    parser.add_argument("--page", default="interfaces", help="Initial tab (interfaces|gpio|display|network)")
    parser.add_argument("--dump-snapshot", action="store_true", help="Print hardware snapshot and exit")
    args = parser.parse_args(argv)

    if args.dump_snapshot:
        print(get_hardware_snapshot())
        return 0

    try:
        return _run_gtk_settings(args.page)
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

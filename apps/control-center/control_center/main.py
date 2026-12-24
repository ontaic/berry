"""Berry OS Unified Control Center — 6-Tab Zero-Terminal Settings GUI (Pure GTK4)."""

from __future__ import annotations

import argparse
import importlib.util
import subprocess
import sys
import threading
from pathlib import Path
from typing import Callable

from control_center.backends import (
    AudioSink,
    BtDevice,
    GPIO_40_HEADER,
    VpnProfile,
    WifiEntry,
    apply_display_live,
    apply_static_ip,
    connect_wifi,
    get_volume,
    import_vpn_config,
    is_wifi_powersave_disabled,
    list_audio_sinks,
    list_displays,
    list_vpn_profiles,
    persist_display_script,
    poll_gpio_pinctrl,
    read_net_status,
    read_pi_health,
    restore_dhcp,
    scan_bluetooth_devices,
    scan_wifi,
    set_default_audio_sink,
    set_fan_temp,
    set_pi_toggle,
    set_volume,
    set_vpn_active,
    set_wifi_powersave_disabled,
    start_wifi_hotspot,
    stop_wifi_hotspot,
    stream_helper_task,
    toggle_bluetooth_device,
)
from control_center.theme_loader import load_or_reload_theme


def _load_theme_applier():
    candidates = (
        Path(__file__).resolve().parents[3] / "scripts" / "theme-apply.py",
        Path("/usr/local/bin/berry-theme-apply"),
    )
    for c in candidates:
        if c.exists():
            spec = importlib.util.spec_from_file_location("berry_theme_apply", c)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    return None


def _run_control_center(initial_tab: str) -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    def run_bg(task: Callable[[], object], on_done: Callable[[object], None]) -> None:
        def _worker() -> None:
            res = task()
            GLib.idle_add(lambda: (on_done(res) and False))

        threading.Thread(target=_worker, daemon=True).start()

    class ControlCenterWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application, start_tab: str) -> None:
            super().__init__(application=app, title="Berry Control Center")
            self.set_default_size(900, 540)

            self._revert_timer_id: int | None = None
            self._revert_seconds = 0

            outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            body = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            body.set_hexpand(True)
            body.set_vexpand(True)

            # Fixed 185px Sidebar
            sidebar = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            sidebar.set_size_request(185, -1)
            sidebar.add_css_class("berry-sidebar")

            hdr = Gtk.Label(label="CONTROL CENTER", xalign=0)
            hdr.add_css_class("section-header")
            hdr.set_margin_top(10)
            hdr.set_margin_bottom(10)
            hdr.set_margin_start(12)
            sidebar.append(hdr)
            sidebar.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.nav_btns: dict[str, Gtk.Button] = {}
            tabs = [
                ("network", "Network & VPN"),
                ("audio", "Audio & Bluetooth"),
                ("display", "Display & Touch"),
                ("hardware", "Pi Hardware & GPIO"),
                ("theme", "Customization"),
                ("updater", "System Updater"),
            ]
            for tid, label in tabs:
                b = Gtk.Button()
                l = Gtk.Label(label=label, xalign=0)
                b.set_child(l)
                b.add_css_class("nav-btn")
                b.connect("clicked", lambda _b, t=tid: self._switch_tab(t))
                sidebar.append(b)
                self.nav_btns[tid] = b

            body.append(sidebar)

            right = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            right.set_hexpand(True)
            right.set_vexpand(True)

            self.stack = Gtk.Stack()
            self.stack.set_hexpand(True)
            self.stack.set_vexpand(True)
            self.stack.add_named(self._build_network_tab(), "network")
            self.stack.add_named(self._build_audio_bt_tab(), "audio")
            self.stack.add_named(self._build_display_tab(), "display")
            self.stack.add_named(self._build_hardware_tab(), "hardware")
            self.stack.add_named(self._build_theme_tab(), "theme")
            self.stack.add_named(self._build_updater_tab(), "updater")
            right.append(self.stack)

            right.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            sbar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            sbar.add_css_class("berry-topbar")
            sbar.set_size_request(-1, 28)
            self.status_lbl = Gtk.Label(label="Ready", xalign=0)
            self.status_lbl.add_css_class("mono")
            self.status_lbl.add_css_class("text-secondary")
            self.status_lbl.set_margin_start(10)
            sbar.append(self.status_lbl)
            right.append(sbar)

            body.append(right)
            outer.append(body)
            self.set_child(outer)

            self._switch_tab(start_tab if start_tab in self.nav_btns else "network")

        def _status(self, text: str) -> None:
            self.status_lbl.set_label(text)

        def _switch_tab(self, tab_id: str) -> None:
            self.stack.set_visible_child_name(tab_id)
            for k, btn in self.nav_btns.items():
                btn.remove_css_class("nav-btn")
                btn.remove_css_class("nav-btn-active")
                btn.add_css_class("nav-btn-active" if k == tab_id else "nav-btn")

        def _scroll(self, widget: Gtk.Widget) -> Gtk.Widget:
            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_child(widget)
            return sc

        def _vbox(self) -> Gtk.Box:
            b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            b.set_margin_top(14)
            b.set_margin_bottom(16)
            b.set_margin_start(16)
            b.set_margin_end(16)
            return b

        # =====================================================================
        # TAB 1: ZERO-PAIN NETWORK MANAGER
        # =====================================================================
        def _build_network_tab(self) -> Gtk.Widget:
            box = self._vbox()

            st = read_net_status()
            self.active_con_name = st["active_con"]

            # Simultaneous Ethernet + Wi-Fi Status + 1-Click Disable Wi-Fi Power Saving
            top_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            top_blk.add_css_class("surface-block")
            h1 = Gtk.Label(label="CONNECTION STATUS  (SIMULTANEOUS WI-FI + ETHERNET)", xalign=0)
            h1.add_css_class("section-header")
            top_blk.append(h1)

            self.net_summary_lbl = Gtk.Label(
                label=f"Ethernet : {st['eth']}    |    Wi-Fi : {st['wifi']}\nGateway  : {st['gw']}    |    DNS   : {st['dns']}",
                xalign=0,
                selectable=True,
            )
            self.net_summary_lbl.add_css_class("mono")
            top_blk.append(self.net_summary_lbl)

            ps_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            ps_txt = Gtk.Label(
                label="Disable Wi-Fi Power Saving (prevents Pi Wi-Fi drops & SSH lag)",
                xalign=0,
            )
            ps_txt.set_hexpand(True)
            ps_off = is_wifi_powersave_disabled()
            ps_btn = Gtk.Button(label="DISABLED (FAST)" if ps_off else "DEFAULT")
            ps_btn.add_css_class("state-on" if ps_off else "state-off")

            def _tog_ps(b: Gtk.Button) -> None:
                want_disable = b.get_label() == "DEFAULT"
                b.set_sensitive(False)

                def _done(res: object) -> None:
                    ok, msg = res  # type: ignore[misc]
                    state = want_disable if ok else (not want_disable)
                    b.set_label("DISABLED (FAST)" if state else "DEFAULT")
                    b.remove_css_class("state-on")
                    b.remove_css_class("state-off")
                    b.add_css_class("state-on" if state else "state-off")
                    b.set_sensitive(True)
                    self._status(str(msg))

                run_bg(lambda: set_wifi_powersave_disabled(want_disable), _done)

            ps_btn.connect("clicked", _tog_ps)
            ps_row.append(ps_txt)
            ps_row.append(ps_btn)
            top_blk.append(ps_row)
            box.append(top_blk)

            # Wi-Fi Scanner & Connect
            wf_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            wf_blk.add_css_class("surface-block")
            wf_hdr_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            wf_h = Gtk.Label(label="WI-FI NETWORKS", xalign=0)
            wf_h.add_css_class("section-header")
            wf_h.set_hexpand(True)
            scan_b = Gtk.Button(label="Scan Wi-Fi")
            wf_hdr_row.append(wf_h)
            wf_hdr_row.append(scan_b)
            wf_blk.append(wf_hdr_row)

            join_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.wf_ssid = Gtk.Entry(placeholder_text="Select or type SSID")
            self.wf_pwd = Gtk.PasswordEntry(show_peek_icon=True)
            self.wf_pwd.props.placeholder_text = "Wi-Fi Password (leave empty if open)"
            self.wf_pwd.set_hexpand(True)
            join_b = Gtk.Button(label="Connect")
            join_b.add_css_class("accent-btn")
            join_row.append(self.wf_ssid)
            join_row.append(self.wf_pwd)
            join_row.append(join_b)
            wf_blk.append(join_row)

            self.wf_listbox = Gtk.ListBox()
            wf_blk.append(self.wf_listbox)
            box.append(wf_blk)

            self._wifi_items: list[WifiEntry] = []
            self.wf_listbox.connect(
                "row-selected",
                lambda _lb, r: self.wf_ssid.set_text(self._wifi_items[r.get_index()].ssid)
                if (r and 0 <= r.get_index() < len(self._wifi_items))
                else None,
            )

            def _render_wifi(items: object) -> None:
                scan_b.set_sensitive(True)
                self._refresh_net_header()
                child = self.wf_listbox.get_first_child()
                while child is not None:
                    nxt = child.get_next_sibling()
                    self.wf_listbox.remove(child)
                    child = nxt
                self._wifi_items = items  # type: ignore[assignment]
                if not self._wifi_items:
                    self.wf_listbox.append(Gtk.Label(label="No Wi-Fi networks found.", xalign=0))
                    return
                for n in self._wifi_items[:12]:
                    tag = "[CONNECTED] " if n.active else ""
                    l = Gtk.Label(label=f"{tag}{n.ssid}   ({n.signal}% • {n.security})", xalign=0)
                    l.add_css_class("mono")
                    if n.active:
                        l.add_css_class("text-ok")
                    self.wf_listbox.append(l)

            def _scan(*_: object) -> None:
                scan_b.set_sensitive(False)
                run_bg(scan_wifi, _render_wifi)

            scan_b.connect("clicked", _scan)
            join_b.connect(
                "clicked",
                lambda _: (
                    self._status(f"Connecting to {self.wf_ssid.get_text()}..."),
                    run_bg(
                        lambda: connect_wifi(self.wf_ssid.get_text().strip(), self.wf_pwd.get_text() or None),
                        lambda r: (self._status(r[1]), _scan()),  # type: ignore[index]
                    ),
                ),
            )
            _scan()

            # Static IP Block
            sip_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            sip_blk.add_css_class("surface-block")
            sh = Gtk.Label(label="STATIC IPV4 / AUTOMATIC DHCP", xalign=0)
            sh.add_css_class("section-header")
            sip_blk.append(sh)

            s_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            e_ip = Gtk.Entry(placeholder_text="192.168.1.50/24")
            e_ip.add_css_class("mono")
            e_ip.set_hexpand(True)
            e_gw = Gtk.Entry(placeholder_text="Gateway 192.168.1.1")
            e_gw.add_css_class("mono")
            e_dns = Gtk.Entry(placeholder_text="DNS 1.1.1.1")
            e_dns.add_css_class("mono")
            b_sip = Gtk.Button(label="Set Static")
            b_dhcp = Gtk.Button(label="Auto DHCP")
            b_sip.connect(
                "clicked",
                lambda _: run_bg(
                    lambda: apply_static_ip(self.active_con_name, e_ip.get_text(), e_gw.get_text(), e_dns.get_text()),
                    lambda r: (self._status(r[1]), self._refresh_net_header()),  # type: ignore[index]
                ),
            )
            b_dhcp.connect(
                "clicked",
                lambda _: run_bg(
                    lambda: restore_dhcp(self.active_con_name),
                    lambda r: (self._status(r[1]), self._refresh_net_header()),  # type: ignore[index]
                ),
            )
            for w in (e_ip, e_gw, e_dns, b_sip, b_dhcp):
                s_row.append(w)
            sip_blk.append(s_row)
            box.append(sip_blk)

            # 1-Click Hotspot + WireGuard/OpenVPN Import
            hv_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            hv_blk.add_css_class("surface-block")
            hvh = Gtk.Label(label="1-CLICK WI-FI HOTSPOT & WIREGUARD / OPENVPN", xalign=0)
            hvh.add_css_class("section-header")
            hv_blk.append(hvh)

            hs_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            hs_ssid = Gtk.Entry(placeholder_text="Hotspot Name (e.g. BerryPi)")
            hs_pwd = Gtk.PasswordEntry(show_peek_icon=True)
            hs_pwd.props.placeholder_text = "Hotspot Password (8+ chars)"
            hs_pwd.set_hexpand(True)
            hs_start = Gtk.Button(label="Start Hotspot")
            hs_stop = Gtk.Button(label="Stop")
            hs_start.connect(
                "clicked",
                lambda _: run_bg(
                    lambda: start_wifi_hotspot(hs_ssid.get_text(), hs_pwd.get_text()),
                    lambda r: self._status(r[1]),  # type: ignore[index]
                ),
            )
            hs_stop.connect("clicked", lambda _: run_bg(stop_wifi_hotspot, lambda r: self._status(r[1])))  # type: ignore[index]
            for w in (hs_ssid, hs_pwd, hs_start, hs_stop):
                hs_row.append(w)
            hv_blk.append(hs_row)

            vpn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            vpn_path_ent = Gtk.Entry(placeholder_text="Path to WireGuard .conf or OpenVPN .ovpn")
            vpn_path_ent.add_css_class("mono")
            vpn_path_ent.set_hexpand(True)
            vpn_imp_b = Gtk.Button(label="Import VPN .conf")
            vpn_row.append(vpn_path_ent)
            vpn_row.append(vpn_imp_b)
            hv_blk.append(vpn_row)

            self.vpn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            hv_blk.append(self.vpn_box)

            def _refresh_vpns() -> None:
                child = self.vpn_box.get_first_child()
                while child is not None:
                    nxt = child.get_next_sibling()
                    self.vpn_box.remove(child)
                    child = nxt
                for vp in list_vpn_profiles():
                    vr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    vl = Gtk.Label(label=f"{vp.name}  [{vp.vpn_type.upper()}]", xalign=0)
                    vl.add_css_class("mono")
                    vl.set_hexpand(True)
                    vb = Gtk.Button(label="DISCONNECT" if vp.active else "CONNECT")
                    vb.add_css_class("state-on" if vp.active else "mono")
                    vb.connect(
                        "clicked",
                        lambda _b, n=vp.name, act=vp.active: run_bg(
                            lambda: set_vpn_active(n, not act),
                            lambda r: (self._status(r[1]), _refresh_vpns()),  # type: ignore[index]
                        ),
                    )
                    vr.append(vl)
                    vr.append(vb)
                    self.vpn_box.append(vr)

            vpn_imp_b.connect(
                "clicked",
                lambda _: run_bg(
                    lambda: import_vpn_config(Path(vpn_path_ent.get_text().strip()).expanduser()),
                    lambda r: (self._status(r[1]), _refresh_vpns()),  # type: ignore[index]
                ),
            )
            _refresh_vpns()
            box.append(hv_blk)

            return self._scroll(box)

        def _refresh_net_header(self) -> None:
            st = read_net_status()
            self.active_con_name = st["active_con"]
            self.net_summary_lbl.set_label(
                f"Ethernet : {st['eth']}    |    Wi-Fi : {st['wifi']}\nGateway  : {st['gw']}    |    DNS   : {st['dns']}"
            )

        # =====================================================================
        # TAB 2: AUDIO OUTPUT SWITCHER & BLUETOOTH PAIRING
        # =====================================================================
        def _build_audio_bt_tab(self) -> Gtk.Widget:
            box = self._vbox()

            aud_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            aud_blk.add_css_class("surface-block")
            ah = Gtk.Label(label="AUDIO OUTPUT (HDMI / 3.5MM / USB / BLUETOOTH)", xalign=0)
            ah.add_css_class("section-header")
            aud_blk.append(ah)

            vol, muted = get_volume()
            v_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            v_lbl = Gtk.Label(label=f"Volume {vol}%", xalign=0)
            v_lbl.add_css_class("mono")
            v_lbl.set_size_request(110, -1)
            v_sc = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 120, 5)
            v_sc.set_draw_value(False)
            v_sc.set_hexpand(True)
            v_sc.set_value(vol)
            v_sc.connect(
                "value-changed",
                lambda s: (v_lbl.set_label(f"Volume {int(s.get_value())}%"), set_volume(int(s.get_value()))),
            )
            mute_b = Gtk.Button(label="MUTED" if muted else "MUTE")
            mute_b.connect(
                "clicked",
                lambda b: (
                    set_volume(int(v_sc.get_value()), muted=(b.get_label() == "MUTE")),
                    b.set_label("MUTED" if b.get_label() == "MUTE" else "MUTE"),
                ),
            )
            v_row.append(v_lbl)
            v_row.append(v_sc)
            v_row.append(mute_b)
            aud_blk.append(v_row)

            self.sinks_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            aud_blk.append(self.sinks_box)

            def _render_sinks(sinks_obj: object) -> None:
                child = self.sinks_box.get_first_child()
                while child is not None:
                    nxt = child.get_next_sibling()
                    self.sinks_box.remove(child)
                    child = nxt
                sinks: list[AudioSink] = sinks_obj  # type: ignore[assignment]
                if not sinks:
                    self.sinks_box.append(Gtk.Label(label="No PipeWire/PulseAudio output sinks detected.", xalign=0))
                    return
                for sk in sinks:
                    sr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    sl = Gtk.Label(label=sk.description, xalign=0)
                    sl.set_hexpand(True)
                    sb = Gtk.Button(label="ACTIVE" if sk.is_default else "USE OUTPUT")
                    sb.add_css_class("state-on" if sk.is_default else "mono")
                    sb.connect(
                        "clicked",
                        lambda _b, n=sk.name: run_bg(
                            lambda: set_default_audio_sink(n),
                            lambda r: (self._status(r[1]), run_bg(list_audio_sinks, _render_sinks)),  # type: ignore[index]
                        ),
                    )
                    sr.append(sl)
                    sr.append(sb)
                    self.sinks_box.append(sr)

            run_bg(list_audio_sinks, _render_sinks)
            box.append(aud_blk)

            # Bluetooth Manager
            bt_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            bt_blk.add_css_class("surface-block")
            bt_top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            bh = Gtk.Label(label="BLUETOOTH DEVICES", xalign=0)
            bh.add_css_class("section-header")
            bh.set_hexpand(True)
            bt_scan_b = Gtk.Button(label="Scan Nearby Bluetooth")
            bt_top.append(bh)
            bt_top.append(bt_scan_b)
            bt_blk.append(bt_top)

            self.bt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            bt_blk.append(self.bt_box)

            def _render_bt(devs_obj: object) -> None:
                bt_scan_b.set_sensitive(True)
                child = self.bt_box.get_first_child()
                while child is not None:
                    nxt = child.get_next_sibling()
                    self.bt_box.remove(child)
                    child = nxt
                devs: list[BtDevice] = devs_obj  # type: ignore[assignment]
                if not devs:
                    self.bt_box.append(Gtk.Label(label="No Bluetooth devices discovered yet. Click Scan.", xalign=0))
                    return
                for dv in devs:
                    dr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    dl = Gtk.Label(label=f"{dv.name}  ({dv.mac})", xalign=0)
                    dl.set_hexpand(True)
                    db = Gtk.Button(label="DISCONNECT" if dv.connected else "PAIR & CONNECT")
                    db.add_css_class("state-on" if dv.connected else "mono")
                    db.connect(
                        "clicked",
                        lambda _b, m=dv.mac, c=dv.connected: (
                            self._status(f"Bluetooth {m}..."),
                            run_bg(
                                lambda: toggle_bluetooth_device(m, not c),
                                lambda r: (self._status(r[1]), run_bg(lambda: scan_bluetooth_devices(False), _render_bt)),  # type: ignore[index]
                            ),
                        ),
                    )
                    dr.append(dl)
                    dr.append(db)
                    self.bt_box.append(dr)

            bt_scan_b.connect(
                "clicked",
                lambda _: (
                    bt_scan_b.set_sensitive(False),
                    self._status("Scanning Bluetooth for 4 seconds..."),
                    run_bg(lambda: scan_bluetooth_devices(True), _render_bt),
                ),
            )
            run_bg(lambda: scan_bluetooth_devices(False), _render_bt)
            box.append(bt_blk)

            return self._scroll(box)

        # =====================================================================
        # TAB 3: DISPLAY, ROTATION & 10-SECOND AUTO-REVERT SAFETY TIMER
        # =====================================================================
        def _build_display_tab(self) -> Gtk.Widget:
            box = self._vbox()
            outs = list_displays()
            disp = outs[0]

            self._prev_disp = (disp.name, disp.current_mode, disp.current_scale, disp.current_transform)
            self._pending_disp = self._prev_disp

            # Safety Confirmation Banner (hidden until Apply is clicked)
            self.revert_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            self.revert_banner.add_css_class("alert-warn")
            self.revert_banner.set_visible(False)
            self.revert_lbl = Gtk.Label(label="", xalign=0)
            self.revert_lbl.set_hexpand(True)
            keep_b = Gtk.Button(label="Keep Display Settings")
            keep_b.add_css_class("accent-btn")
            rev_now_b = Gtk.Button(label="Revert Now")
            self.revert_banner.append(self.revert_lbl)
            self.revert_banner.append(keep_b)
            self.revert_banner.append(rev_now_b)
            box.append(self.revert_banner)

            blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            blk.add_css_class("surface-block")
            dh = Gtk.Label(label=f"DISPLAY CONFIGURATION  ({disp.name})", xalign=0)
            dh.add_css_class("section-header")
            blk.append(dh)

            # Resolution dropdown
            r_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            r_lbl = Gtk.Label(label="Resolution", xalign=0)
            r_lbl.set_size_request(130, -1)
            mode_dd = Gtk.DropDown.new_from_strings(disp.modes)
            if disp.current_mode in disp.modes:
                mode_dd.set_selected(disp.modes.index(disp.current_mode))
            r_row.append(r_lbl)
            r_row.append(mode_dd)
            blk.append(r_row)

            # Scale dropdown
            sc_labels = ["100% (Native 1024x600 / 1080p)", "125% (Compact HiDPI)", "150% (QHD)", "200% (4K UHD)"]
            sc_vals = [1.0, 1.25, 1.5, 2.0]
            s_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            s_lbl = Gtk.Label(label="UI Scaling", xalign=0)
            s_lbl.set_size_request(130, -1)
            scale_dd = Gtk.DropDown.new_from_strings(sc_labels)
            s_row.append(s_lbl)
            s_row.append(scale_dd)
            blk.append(s_row)

            # Rotation dropdown
            rot_labels = ["0° (Normal Landscape)", "90° (Portrait Right)", "180° (Inverted Touchscreen)", "270° (Portrait Left)"]
            rot_vals = ["normal", "90", "180", "270"]
            t_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            t_lbl = Gtk.Label(label="Rotation", xalign=0)
            t_lbl.set_size_request(130, -1)
            rot_dd = Gtk.DropDown.new_from_strings(rot_labels)
            t_row.append(t_lbl)
            t_row.append(rot_dd)
            blk.append(t_row)

            apply_b = Gtk.Button(label="Apply Display Settings (10s Auto-Revert Safety)")
            apply_b.add_css_class("accent-btn")
            blk.append(apply_b)
            box.append(blk)

            def _cancel_timer() -> None:
                if self._revert_timer_id is not None:
                    GLib.source_remove(self._revert_timer_id)
                    self._revert_timer_id = None
                self.revert_banner.set_visible(False)

            def _do_revert(*_: object) -> None:
                _cancel_timer()
                oname, omode, oscale, otrans = self._prev_disp
                apply_display_live(oname, omode, oscale, otrans)
                self._status("Reverted to previous display configuration.")

            def _do_keep(*_: object) -> None:
                _cancel_timer()
                self._prev_disp = self._pending_disp
                persist_display_script(*self._pending_disp)
                self._status("Display settings confirmed and saved for boot.")

            def _tick_countdown() -> bool:
                self._revert_seconds -= 1
                if self._revert_seconds <= 0:
                    _do_revert()
                    return False
                self.revert_lbl.set_label(f"Keep new display settings? Auto-reverting in {self._revert_seconds}s...")
                return True

            def _on_apply(_: Gtk.Button) -> None:
                _cancel_timer()
                m = disp.modes[mode_dd.get_selected()]
                sc = sc_vals[scale_dd.get_selected()]
                tr = rot_vals[rot_dd.get_selected()]
                self._pending_disp = (disp.name, m, sc, tr)
                ok, msg = apply_display_live(disp.name, m, sc, tr)
                self._status(msg)
                if ok:
                    self._revert_seconds = 10
                    self.revert_lbl.set_label("Keep new display settings? Auto-reverting in 10s...")
                    self.revert_banner.set_visible(True)
                    self._revert_timer_id = GLib.timeout_add_seconds(1, _tick_countdown)

            apply_b.connect("clicked", _on_apply)
            keep_b.connect("clicked", _do_keep)
            rev_now_b.connect("clicked", _do_revert)

            # On-Screen Keyboard Toggle Block
            osk_blk = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            osk_blk.add_css_class("surface-block")
            ol = Gtk.Label(label="Touchscreen On-Screen Keyboard (wvkbd)", xalign=0)
            ol.set_hexpand(True)
            ob = Gtk.Button(label="Toggle Keyboard")
            ob.connect("clicked", lambda _: subprocess.Popen(["/usr/local/bin/berry-osk"]))
            osk_blk.append(ol)
            osk_blk.append(ob)
            box.append(osk_blk)

            return self._scroll(box)

        # =====================================================================
        # TAB 4: PI HARDWARE HUB & 40-PIN GPIO
        # =====================================================================
        def _build_hardware_tab(self) -> Gtk.Widget:
            box = self._vbox()
            rep = read_pi_health()

            # Plain-English Alert Banner
            alert = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            alert.add_css_class(f"alert-{rep.level}")
            temp_txt = f"  •  CPU {rep.temp_c:.1f}°C" if rep.temp_c is not None else ""
            ah = Gtk.Label(label=f"{rep.headline}{temp_txt}  ({rep.board})", xalign=0)
            ah.add_css_class("mono")
            ad = Gtk.Label(label=rep.detail, xalign=0, wrap=True)
            ad.add_css_class("text-secondary")
            alert.append(ah)
            alert.append(ad)
            box.append(alert)

            # Pi Hardware Toggles
            t_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            t_blk.add_css_class("surface-block")
            th = Gtk.Label(label="RASPBERRY PI INTERFACES & FAN", xalign=0)
            th.add_css_class("section-header")
            th.set_margin_bottom(6)
            t_blk.append(th)

            items = [
                ("ssh", "SSH Remote Terminal", "Encrypted SSH access on port 22"),
                ("vnc", "VNC Remote Desktop", "Wayland screen sharing (wayvnc)"),
                ("spi", "SPI Bus", "High-speed SPI displays & peripherals"),
                ("i2c", "I2C Bus", "Sensors, OLED screens, and RTC HATs"),
                ("uart", "Serial UART", "GPIO 14/15 serial console"),
                ("camera", "CSI Camera Auto-Detect", "Official Raspberry Pi Camera modules"),
                ("w1", "1-Wire Probe Bus", "GPIO 4 temperature sensors"),
                ("pcie", "PCIe External Bus", "NVMe M.2 SSD HAT+ (Pi 5)"),
            ]
            for key, title, sub in items:
                r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                r.add_css_class("row-line")
                l = Gtk.Label(label=f"{title}  —  {sub}", xalign=0)
                l.set_hexpand(True)
                on = rep.states.get(key, False)
                b = Gtk.Button(label="ON" if on else "OFF")
                b.set_size_request(72, 32)
                b.add_css_class("state-on" if on else "state-off")

                def _click(btn: Gtk.Button, k: str = key) -> None:
                    want = btn.get_label() == "OFF"
                    btn.set_sensitive(False)

                    def _done(res: object) -> None:
                        ok, msg = res  # type: ignore[misc]
                        st = want if ok else (not want)
                        btn.set_label("ON" if st else "OFF")
                        btn.remove_css_class("state-on")
                        btn.remove_css_class("state-off")
                        btn.add_css_class("state-on" if st else "state-off")
                        btn.set_sensitive(True)
                        self._status(str(msg))

                    run_bg(lambda: set_pi_toggle(k, want), _done)

                b.connect("clicked", _click)
                r.append(l)
                r.append(b)
                t_blk.append(r)

            fan_r = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            fan_r.set_margin_top(8)
            fl = Gtk.Label(label="Active Fan Turn-On Temperature:", xalign=0)
            fl.set_hexpand(True)
            fan_r.append(fl)
            for tc in (60, 70, 80):
                fb = Gtk.Button(label=f"{tc}°C")
                fb.connect("clicked", lambda _b, t=tc: run_bg(lambda: set_fan_temp(t), lambda r: self._status(r[1])))  # type: ignore[index]
                fan_r.append(fb)
            t_blk.append(fan_r)
            box.append(t_blk)

            # Compact 40-Pin GPIO Grid
            g_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            g_blk.add_css_class("surface-block")
            gh = Gtk.Label(label="40-PIN GPIO LIVE VIEWER  (3.3V MAX LOGIC)", xalign=0)
            gh.add_css_class("section-header")
            g_blk.append(gh)

            live = poll_gpio_pinctrl()
            grid = Gtk.Grid(column_spacing=6, row_spacing=2, column_homogeneous=True)
            for idx in range(0, 40, 2):
                for col, pin in ((0, GPIO_40_HEADER[idx]), (1, GPIO_40_HEADER[idx + 1])):
                    phys, short, full_lbl, bcm, css = pin
                    st = live.get(bcm, "RAIL" if bcm is None else f"BCM{bcm:02d}")
                    txt = f"{phys:02d} {short:<5s} [{st}]" if col == 0 else f"[{st}] {short:<5s} {phys:02d}"
                    cell = Gtk.Button(label=txt)
                    cell.add_css_class("gpio-cell")
                    cell.add_css_class(css)
                    cell.set_tooltip_text(full_lbl)
                    grid.attach(cell, col, idx // 2, 1, 1)
            g_blk.append(grid)
            box.append(g_blk)

            return self._scroll(box)

        # =====================================================================
        # TAB 5: DEEP, EFFORTLESS CUSTOMIZATION (LIVE WITHOUT REBOOT)
        # =====================================================================
        def _build_theme_tab(self) -> Gtk.Widget:
            box = self._vbox()
            applier = _load_theme_applier()

            blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            blk.add_css_class("surface-block")
            h = Gtk.Label(label="LIVE APPEARANCE & PANEL CUSTOMIZATION", xalign=0)
            h.add_css_class("section-header")
            blk.append(h)

            def _apply(**kwargs: object) -> None:
                if applier is not None:
                    applier.apply_customization(**kwargs)
                    load_or_reload_theme()
                    self._status("Updated theme & panel live.")

            # Theme Preset Row
            p_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            pl = Gtk.Label(label="Theme Mode:", xalign=0)
            pl.set_size_request(140, -1)
            p_row.append(pl)
            for pid, label in (("dark", "Dark (#121212)"), ("oled", "OLED Pitch (#000000)"), ("light", "Light (#F7F7F7)")):
                b = Gtk.Button(label=label)
                b.connect("clicked", lambda _b, p=pid: _apply(preset=p))
                p_row.append(b)
            blk.append(p_row)

            # Accent Color Swatches + Custom Hex
            a_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            al = Gtk.Label(label="Accent Color:", xalign=0)
            al.set_size_request(140, -1)
            a_row.append(al)
            for name, hx in (
                ("Orange", "#FF3600"),
                ("Blue", "#2563EB"),
                ("Green", "#16A34A"),
                ("Amber", "#D97706"),
                ("Crimson", "#E11D48"),
            ):
                ab = Gtk.Button(label=name)
                ab.connect("clicked", lambda _b, c=hx: _apply(accent=c))
                a_row.append(ab)
            hex_ent = Gtk.Entry(placeholder_text="#RRGGBB")
            hex_ent.set_max_length(7)
            hex_ent.add_css_class("mono")
            hex_b = Gtk.Button(label="Set Hex")
            hex_b.connect("clicked", lambda _: _apply(accent=hex_ent.get_text().strip()))
            a_row.append(hex_ent)
            a_row.append(hex_b)
            blk.append(a_row)

            # Panel Position & Sizing
            pos_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            pos_l = Gtk.Label(label="Panel Position:", xalign=0)
            pos_l.set_size_request(140, -1)
            pos_row.append(pos_l)
            for pos in ("top", "bottom"):
                pb = Gtk.Button(label=pos.capitalize())
                pb.connect("clicked", lambda _b, p=pos: _apply(panel_pos=p))
                pos_row.append(pb)
            blk.append(pos_row)

            den_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            den_l = Gtk.Label(label="Panel Sizing:", xalign=0)
            den_l.set_size_request(140, -1)
            den_row.append(den_l)
            for did, dlbl in (("compact", "Compact (30px)"), ("default", "Standard (32px)"), ("touch", "Touch (38px)")):
                db = Gtk.Button(label=dlbl)
                db.connect("clicked", lambda _b, d=did: _apply(density=d))
                den_row.append(db)
            blk.append(den_row)

            # Modular Top-Bar Telemetry Checkboxes
            mod_blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            mod_blk.add_css_class("surface-block")
            mh = Gtk.Label(label="TOP-BAR TELEMETRY MODULES", xalign=0)
            mh.add_css_class("section-header")
            mod_blk.append(mh)

            self.mod_checks: dict[str, Gtk.CheckButton] = {}
            mods_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            for mk, mlbl in (("cpu", "CPU Temp"), ("ram", "RAM"), ("net", "IP / VPN"), ("bat", "Battery"), ("audio", "Volume"), ("osk", "OSK")):
                cb = Gtk.CheckButton(label=mlbl, active=True)
                cb.connect(
                    "toggled",
                    lambda _: _apply(visible_modules={k: c.get_active() for k, c in self.mod_checks.items()}),
                )
                self.mod_checks[mk] = cb
                mods_row.append(cb)
            mod_blk.append(mods_row)

            box.append(blk)
            box.append(mod_blk)
            return self._scroll(box)

        # =====================================================================
        # TAB 6: 1-CLICK SYSTEM UPDATER & CLEANER
        # =====================================================================
        def _build_updater_tab(self) -> Gtk.Widget:
            box = self._vbox()

            blk = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            blk.add_css_class("surface-block")
            uh = Gtk.Label(label="1-CLICK SYSTEM UPDATER & CLEANER  (APT + FLATPAK)", xalign=0)
            uh.add_css_class("section-header")
            blk.append(uh)

            desc = Gtk.Label(
                label="Safely installs security & package updates across Debian/Raspberry Pi OS and Flathub without terminal commands.",
                xalign=0,
                wrap=True,
            )
            desc.add_css_class("text-secondary")
            blk.append(desc)

            self.upd_progress = Gtk.ProgressBar()
            self.upd_progress.set_fraction(0.0)
            blk.append(self.upd_progress)

            btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_upd = Gtk.Button(label="Update All Packages")
            btn_upd.add_css_class("accent-btn")
            btn_cln = Gtk.Button(label="Clean Unused Packages & Cache")
            btn_log = Gtk.Button(label="Show / Hide Log")
            btns.append(btn_upd)
            btns.append(btn_cln)
            btns.append(btn_log)
            blk.append(btns)

            log_sc = Gtk.ScrolledWindow()
            log_sc.set_min_content_height(210)
            log_sc.set_visible(False)
            self.log_view = Gtk.TextView(editable=False, monospace=True)
            log_sc.set_child(self.log_view)
            blk.append(log_sc)

            btn_log.connect("clicked", lambda _: log_sc.set_visible(not log_sc.get_visible()))

            def _start_job(action: str) -> None:
                btn_upd.set_sensitive(False)
                btn_cln.set_sensitive(False)
                self.upd_progress.set_fraction(0.1)
                buf = self.log_view.get_buffer()
                buf.set_text("")
                pulsing = {"active": True}

                def _pulse() -> bool:
                    if pulsing["active"]:
                        self.upd_progress.pulse()
                        return True
                    return False

                GLib.timeout_add(160, _pulse)

                def _append(line: str) -> None:
                    def _ui() -> bool:
                        end_it = buf.get_end_iter()
                        buf.insert(end_it, line + "\n")
                        self._status(line[:72])
                        return False

                    GLib.idle_add(_ui)

                def _done(res: object) -> None:
                    pulsing["active"] = False
                    ok, msg = res  # type: ignore[misc]
                    self.upd_progress.set_fraction(1.0 if ok else 0.0)
                    btn_upd.set_sensitive(True)
                    btn_cln.set_sensitive(True)
                    self._status(str(msg))

                run_bg(lambda: stream_helper_task(action, _append), _done)

            btn_upd.connect("clicked", lambda _: _start_job("sys-update"))
            btn_cln.connect("clicked", lambda _: _start_job("sys-clean"))

            box.append(blk)
            return self._scroll(box)

    class ControlApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.control")

        def do_activate(self) -> None:
            load_or_reload_theme()
            ControlCenterWindow(self, initial_tab).present()

    return ControlApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Control Center")
    parser.add_argument("--tab", "--page", dest="tab", default="network", help="Initial tab")
    args = parser.parse_args(argv)
    try:
        return _run_control_center(args.tab)
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Berry Settings & Hardware Hub — GTK4 + libadwaita entrypoint."""

from __future__ import annotations

import argparse
import subprocess
import sys

from berry_settings.gpio import HEADER_40_PIN, read_live_gpio_states
from berry_settings.hardware import (
    get_hardware_snapshot,
    read_wifi_networks,
    set_interface,
)


def _run_gtk_app(initial_page: str) -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk

    class BerrySettingsWindow(Adw.ApplicationWindow):
        def __init__(self, app: Adw.Application, start_page: str) -> None:
            super().__init__(application=app, title="Berry Settings")
            self.set_default_size(980, 660)

            self.split = Adw.NavigationSplitView()
            self.set_content(self.split)

            self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
            self.stack.add_named(self._build_hardware_hub(), "hardware")
            self.stack.add_named(self._build_gpio_page(), "gpio")
            self.stack.add_named(self._build_display_page(), "display")
            self.stack.add_named(self._build_persona_page(), "persona")
            self.stack.add_named(self._build_network_page(), "network")

            # Sidebar with live search filter
            sidebar_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            sidebar_box.set_margin_top(12)
            sidebar_box.set_margin_bottom(12)
            sidebar_box.set_margin_start(12)
            sidebar_box.set_margin_end(12)

            self.search_entry = Gtk.SearchEntry(placeholder_text="Search settings...")
            sidebar_box.append(self.search_entry)

            self.nav_list = Gtk.ListBox()
            self.nav_list.add_css_class("navigation-sidebar")
            self.pages = [
                ("hardware", "Hardware Hub", "cpu temp power ssh vnc i2c spi pcie"),
                ("gpio", "GPIO Pinout", "gpio 40-pin header pins sda scl mosi"),
                ("display", "Display & Scaling", "screen scale dpi touch 4k monitor"),
                ("persona", "Workspace Mode", "beginner desktop maker persona layout"),
                ("network", "Network & Wi-Fi", "wifi ethernet ip nmcli"),
            ]
            self.nav_rows: list[tuple[Gtk.ListBoxRow, str, str]] = []
            for page_id, label, keywords in self.pages:
                row = Gtk.ListBoxRow()
                row.set_name(page_id)
                lbl = Gtk.Label(label=label, xalign=0)
                lbl.set_margin_top(9)
                lbl.set_margin_bottom(9)
                lbl.set_margin_start(10)
                row.set_child(lbl)
                self.nav_list.append(row)
                self.nav_rows.append((row, label.lower(), keywords))

            self.nav_list.connect("row-selected", self._on_nav_selected)
            self.search_entry.connect("search-changed", self._on_search_changed)

            sidebar_box.append(self.nav_list)
            self.split.set_sidebar(Adw.NavigationPage.new(sidebar_box, "Berry Settings"))
            self.split.set_content(Adw.NavigationPage.new(self.stack, "Hardware Hub"))

            self._select_page(start_page)
            GLib.timeout_add_seconds(3, self._refresh_telemetry)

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
            query = entry.get_text().strip().lower()
            for row, label, keywords in self.nav_rows:
                visible = (not query) or (query in label) or (query in keywords)
                row.set_visible(visible)

        def _wrap_page(self, child: Gtk.Widget) -> Gtk.Widget:
            clamp = Adw.Clamp(maximum_size=780)
            clamp.set_child(child)
            return Gtk.ScrolledWindow(child=clamp)

        def _page_box(self) -> Gtk.Box:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
            box.set_margin_top(20)
            box.set_margin_bottom(20)
            box.set_margin_start(20)
            box.set_margin_end(20)
            return box

        def _build_hardware_hub(self) -> Gtk.Widget:
            box = self._page_box()
            snap = get_hardware_snapshot()

            telemetry_group = Adw.PreferencesGroup(
                title="Live Hardware Telemetry",
                description=snap.board_model,
            )
            self.temp_row = Adw.ActionRow(
                title="CPU Temperature",
                subtitle=f"{snap.cpu_temp_c:.1f} °C" if snap.cpu_temp_c is not None else "Unavailable",
            )
            telemetry_group.add(self.temp_row)

            power_status = "Healthy (5V nominal)"
            if snap.throttle and snap.throttle.undervoltage_now:
                power_status = "Undervoltage detected — check power supply"
            elif snap.throttle and snap.throttle.throttled_now:
                power_status = "Thermal throttling active"
            self.power_row = Adw.ActionRow(title="Power & Throttling", subtitle=power_status)
            telemetry_group.add(self.power_row)
            box.append(telemetry_group)

            iface_group = Adw.PreferencesGroup(
                title="Interfaces & Buses",
                description="One-click toggles backed by PolicyKit. No raspi-config needed.",
            )
            labels = {
                "ssh": ("SSH Server", "Remote shell access over the network"),
                "vnc": ("VNC Remote Desktop", "Wayland screen sharing via wayvnc"),
                "i2c": ("I2C Bus", "Sensors, OLEDs, and HAT peripherals"),
                "spi": ("SPI Bus", "High-speed displays and ADC/DAC modules"),
                "pcie": ("PCIe Interface", "NVMe SSDs and PCIe HATs (Pi 5)"),
            }
            for key, (title, subtitle) in labels.items():
                row = Adw.SwitchRow(title=title, subtitle=subtitle)
                row.set_active(snap.interfaces.get(key, False))
                row.connect("notify::active", lambda r, _, k=key: set_interface(k, r.get_active()))
                iface_group.add(row)
            box.append(iface_group)

            return self._wrap_page(box)

        def _build_gpio_page(self) -> Gtk.Widget:
            box = self._page_box()
            group = Adw.PreferencesGroup(
                title="40-Pin GPIO Header",
                description="Live pinout reference and pin state readout via pinctrl.",
            )
            live = read_live_gpio_states()

            grid = Gtk.Grid(column_spacing=12, row_spacing=6, column_homogeneous=True)
            for idx in range(0, len(HEADER_40_PIN), 2):
                left_pin = HEADER_40_PIN[idx]
                right_pin = HEADER_40_PIN[idx + 1]
                row_num = idx // 2

                for col, pin in ((0, left_pin), (1, right_pin)):
                    state = f" [{live[pin.bcm]}]" if (pin.bcm is not None and pin.bcm in live) else ""
                    btn = Gtk.Label(
                        label=f"Pin {pin.physical:02d}  {pin.label}{state}",
                        xalign=0,
                    )
                    btn.add_css_class("berry-mono")
                    btn.add_css_class("berry-card")
                    grid.attach(btn, col, row_num, 1, 1)

            group.add(grid)
            box.append(group)
            return self._wrap_page(box)

        def _build_display_page(self) -> Gtk.Widget:
            box = self._page_box()
            group = Adw.PreferencesGroup(
                title="Display & Auto-Scaling",
                description="Automatically scales 5\"-7\" touchscreens up to 4K monitors.",
            )
            auto_row = Adw.ActionRow(
                title="Re-run Auto-Scale",
                subtitle="Detect connected display EDID and apply recommended scale",
            )
            btn = Gtk.Button(label="Apply Auto-Scale", valign=Gtk.Align.CENTER)
            btn.add_css_class("suggested-action")
            btn.connect("clicked", lambda _: subprocess.run(["/usr/local/bin/berry-autoscale.py"], check=False))
            auto_row.add_suffix(btn)
            group.add(auto_row)
            box.append(group)
            return self._wrap_page(box)

        def _build_persona_page(self) -> Gtk.Widget:
            box = self._page_box()
            group = Adw.PreferencesGroup(
                title="Workspace Mode",
                description="Switch layouts anytime. Writes plain-text configs in ~/.config/.",
            )
            for pid, title, desc in (
                ("beginner", "Beginner", "Larger bar, simplified dock, guardrails enabled."),
                ("desktop", "Desktop", "Clean daily-driver layout with full controls."),
                ("maker", "Maker", "Minimal bar, animations off, lowest idle RAM."),
            ):
                row = Adw.ActionRow(title=title, subtitle=desc)
                btn = Gtk.Button(label="Use Mode", valign=Gtk.Align.CENTER)
                btn.connect(
                    "clicked",
                    lambda _, p=pid: subprocess.run(["berry-firstboot", "--apply", p], check=False),
                )
                row.add_suffix(btn)
                group.add(row)
            box.append(group)
            return self._wrap_page(box)

        def _build_network_page(self) -> Gtk.Widget:
            box = self._page_box()
            group = Adw.PreferencesGroup(
                title="Wi-Fi Networks",
                description="Detected via NetworkManager (nmcli).",
            )
            networks = read_wifi_networks()
            if not networks:
                group.add(Adw.ActionRow(title="No Wi-Fi networks detected", subtitle="Connect Ethernet or enable Wi-Fi radio."))
            else:
                for ssid, signal, security in networks[:12]:
                    group.add(Adw.ActionRow(title=ssid, subtitle=f"Signal: {signal}%  •  {security}"))
            box.append(group)
            return self._wrap_page(box)

        def _refresh_telemetry(self) -> bool:
            snap = get_hardware_snapshot()
            if snap.cpu_temp_c is not None:
                self.temp_row.set_subtitle(f"{snap.cpu_temp_c:.1f} °C")
            return True

    class BerrySettingsApp(Adw.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.settings")
            self.initial_page = initial_page

        def do_activate(self) -> None:
            Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            win = BerrySettingsWindow(self, self.initial_page)
            win.present()

    return BerrySettingsApp().run([])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Berry Settings & Hardware Hub")
    parser.add_argument("--page", default="hardware", help="Initial page (hardware|gpio|display|persona|network)")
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

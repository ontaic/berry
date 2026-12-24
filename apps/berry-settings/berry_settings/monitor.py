"""Berry System & Process Monitor — 4-Core CPU Bars, Thermal Gauge, Mem/Swap, and Process KILL."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from berry_settings.hardware import read_cpu_temp_c
from berry_settings.theme import apply_berry_theme

STAT_PATH = Path("/proc/stat")
MEMINFO_PATH = Path("/proc/meminfo")


@dataclass(frozen=True)
class ProcessEntry:
    pid: int
    user: str
    cpu_pct: float
    mem_pct: float
    command: str


class CpuCoreSampler:
    def __init__(self) -> None:
        self._prev: dict[str, tuple[int, int]] = {}

    def sample_cores(self) -> list[int]:
        if not STAT_PATH.exists():
            return [0, 0, 0, 0]
        usages: list[int] = []
        for line in STAT_PATH.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if not parts or not parts[0].startswith("cpu") or parts[0] == "cpu":
                continue
            name = parts[0]
            nums = [int(x) for x in parts[1:8]]
            idle = nums[3] + nums[4]
            total = sum(nums)
            prev_idle, prev_total = self._prev.get(name, (0, 0))
            self._prev[name] = (idle, total)
            dt = total - prev_total
            if dt <= 0 or prev_total == 0:
                usages.append(0)
            else:
                pct = int(round(100.0 * (1.0 - (idle - prev_idle) / dt)))
                usages.append(max(0, min(100, pct)))
        return usages[:8] or [0, 0, 0, 0]


def sample_mem_and_swap() -> tuple[float, float, float, float]:
    """Return (mem_used_gb, mem_tot_gb, swap_used_gb, swap_tot_gb)."""
    if not MEMINFO_PATH.exists():
        return (0.0, 1.0, 0.0, 0.0)
    vals: dict[str, int] = {}
    for ln in MEMINFO_PATH.read_text(encoding="utf-8", errors="ignore").splitlines():
        if ":" in ln:
            k, rest = ln.split(":", 1)
            tok = rest.strip().split()[0]
            if tok.isdigit():
                vals[k.strip()] = int(tok)
    g = 1024.0 * 1024.0
    m_tot = vals.get("MemTotal", 0) / g
    m_avail = vals.get("MemAvailable", vals.get("MemFree", 0)) / g
    s_tot = vals.get("SwapTotal", 0) / g
    s_free = vals.get("SwapFree", 0) / g
    return (max(0.0, m_tot - m_avail), m_tot, max(0.0, s_tot - s_free), s_tot)


def list_processes() -> list[ProcessEntry]:
    try:
        res = subprocess.run(
            ["ps", "-eo", "pid=,user=,%cpu=,%mem=,comm=", "--sort=-%cpu"],
            capture_output=True,
            text=True,
            check=True,
            timeout=3,
        )
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return []

    procs: list[ProcessEntry] = []
    for line in res.stdout.splitlines()[:120]:
        parts = line.strip().split(None, 4)
        if len(parts) < 5:
            continue
        try:
            procs.append(
                ProcessEntry(
                    pid=int(parts[0]),
                    user=parts[1][:10],
                    cpu_pct=float(parts[2]),
                    mem_pct=float(parts[3]),
                    command=parts[4],
                )
            )
        except ValueError:
            continue
    return procs


def kill_process(pid: int, force: bool = False) -> tuple[bool, str]:
    sig = signal.SIGKILL if force else signal.SIGTERM
    try:
        os.kill(pid, sig)
        return (True, f"Sent {'SIGKILL' if force else 'SIGTERM'} to PID {pid}")
    except PermissionError:
        flag = "-9" if force else "-15"
        res = subprocess.run(["pkexec", "kill", flag, str(pid)], check=False)
        if res.returncode == 0:
            return (True, f"Root killed PID {pid}")
        return (False, f"Permission denied for PID {pid}")
    except ProcessLookupError:
        return (False, f"PID {pid} already exited")


def _run_monitor() -> int:
    import gi

    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    sampler = CpuCoreSampler()
    sampler.sample_cores()  # Prime delta baseline

    class MonitorWindow(Gtk.ApplicationWindow):
        def __init__(self, app: Gtk.Application) -> None:
            super().__init__(application=app, title="System & Process Monitor")
            self.set_default_size(840, 520)

            self.filter_text = ""
            self.visible_procs: list[ProcessEntry] = []
            self.selected_pid: int | None = None

            root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)

            # 1. Top Telemetry Strip (Per-Core CPU Bars + Thermal + Mem/Swap)
            top_strip = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            top_strip.add_css_class("berry-topbar")
            top_strip.set_margin_top(8)
            top_strip.set_margin_bottom(8)
            top_strip.set_margin_start(10)
            top_strip.set_margin_end(10)

            self.cores_grid = Gtk.Grid(column_spacing=10, row_spacing=4, column_homogeneous=True)
            self.core_bars: list[tuple[Gtk.Label, Gtk.ProgressBar]] = []
            for i in range(4):
                cell = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                lbl = Gtk.Label(label=f"C{i}   0%", xalign=0)
                lbl.add_css_class("mono")
                pb = Gtk.ProgressBar()
                pb.set_hexpand(True)
                pb.set_valign(Gtk.Align.CENTER)
                pb.add_css_class("bar-ok")
                cell.append(lbl)
                cell.append(pb)
                self.cores_grid.attach(cell, i % 2, i // 2, 1, 1)
                self.core_bars.append((lbl, pb))
            top_strip.append(self.cores_grid)

            gauges_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12, homogeneous=True)

            mem_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.mem_lbl = Gtk.Label(label="MEM 0.0/0.0G", xalign=0)
            self.mem_lbl.add_css_class("mono")
            self.mem_pb = Gtk.ProgressBar()
            self.mem_pb.set_hexpand(True)
            self.mem_pb.set_valign(Gtk.Align.CENTER)
            mem_box.append(self.mem_lbl)
            mem_box.append(self.mem_pb)
            gauges_row.append(mem_box)

            swp_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            self.swp_lbl = Gtk.Label(label="SWP 0.0/0.0G", xalign=0)
            self.swp_lbl.add_css_class("mono")
            self.swp_pb = Gtk.ProgressBar()
            self.swp_pb.set_hexpand(True)
            self.swp_pb.set_valign(Gtk.Align.CENTER)
            swp_box.append(self.swp_lbl)
            swp_box.append(self.swp_pb)
            gauges_row.append(swp_box)

            self.therm_lbl = Gtk.Label(label="THERMAL: --°C [NOMINAL]", xalign=1)
            self.therm_lbl.add_css_class("mono")
            gauges_row.append(self.therm_lbl)

            top_strip.append(gauges_row)
            root.append(top_strip)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            # 2. Filter & Process Action Bar
            act_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            act_bar.set_margin_top(6)
            act_bar.set_margin_bottom(6)
            act_bar.set_margin_start(8)
            act_bar.set_margin_end(8)

            self.search_entry = Gtk.Entry(placeholder_text="Filter by PID, user, or command...")
            self.search_entry.add_css_class("mono")
            self.search_entry.set_hexpand(True)
            self.search_entry.connect("changed", lambda e: (setattr(self, "filter_text", e.get_text().strip().lower()), self._refresh_procs()))
            act_bar.append(self.search_entry)

            btn_term = Gtk.Button(label="SIGTERM")
            btn_term.add_css_class("mono")
            btn_term.connect("clicked", lambda _: self._signal_selected(force=False))
            act_bar.append(btn_term)

            btn_kill = Gtk.Button(label="KILL -9")
            btn_kill.add_css_class("danger-btn")
            btn_kill.connect("clicked", lambda _: self._signal_selected(force=True))
            act_bar.append(btn_kill)

            root.append(act_bar)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            # 3. Table Column Header
            th = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            th.add_css_class("berry-topbar")
            th.set_size_request(-1, 26)
            for txt, width, exp in (
                ("  PID", 72, False),
                ("USER", 96, False),
                ("CPU%", 68, False),
                ("MEM%", 68, False),
                ("COMMAND", -1, True),
            ):
                l = Gtk.Label(label=txt, xalign=0)
                l.add_css_class("section-header")
                if exp:
                    l.set_hexpand(True)
                else:
                    l.set_size_request(width, -1)
                th.append(l)
            root.append(th)
            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

            self.listbox = Gtk.ListBox()
            self.listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
            self.listbox.connect("row-selected", self._on_select)

            sc = Gtk.ScrolledWindow()
            sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            sc.set_vexpand(True)
            sc.set_child(self.listbox)
            root.append(sc)

            root.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
            self.status_lbl = Gtk.Label(label="READY", xalign=0)
            self.status_lbl.add_css_class("mono")
            self.status_lbl.add_css_class("text-secondary")
            self.status_lbl.set_margin_start(8)
            self.status_lbl.set_margin_top(3)
            self.status_lbl.set_margin_bottom(3)
            root.append(self.status_lbl)

            self.set_child(root)
            self._tick()
            GLib.timeout_add(2500, self._tick)

        def _on_select(self, _lb: Gtk.ListBox, row: Gtk.ListBoxRow | None) -> None:
            if row is not None and 0 <= row.get_index() < len(self.visible_procs):
                self.selected_pid = self.visible_procs[row.get_index()].pid

        def _signal_selected(self, force: bool) -> None:
            if self.selected_pid is None:
                self.status_lbl.set_label("SELECT A PROCESS ROW FIRST")
                return
            _, msg = kill_process(self.selected_pid, force=force)
            self.status_lbl.set_label(msg)
            self._refresh_procs()

        def _tick(self) -> bool:
            cores = sampler.sample_cores()
            for idx, (lbl, pb) in enumerate(self.core_bars):
                pct = cores[idx] if idx < len(cores) else 0
                lbl.set_label(f"C{idx} {pct:3d}%")
                pb.set_fraction(pct / 100.0)
                for cls in ("bar-ok", "bar-warn", "bar-crit"):
                    pb.remove_css_class(cls)
                pb.add_css_class("bar-crit" if pct >= 90 else ("bar-warn" if pct >= 70 else "bar-ok"))

            m_u, m_t, s_u, s_t = sample_mem_and_swap()
            self.mem_lbl.set_label(f"MEM {m_u:.1f}/{m_t:.1f}G")
            self.mem_pb.set_fraction((m_u / m_t) if m_t > 0 else 0.0)
            self.swp_lbl.set_label(f"SWP {s_u:.1f}/{s_t:.1f}G")
            self.swp_pb.set_fraction((s_u / s_t) if s_t > 0 else 0.0)

            tc = read_cpu_temp_c()
            if tc is not None:
                tag = "CRIT" if tc >= 80 else ("WARN" if tc >= 70 else "OK")
                self.therm_lbl.set_label(f"TEMP {tc:.1f}°C [{tag}]")

            self._refresh_procs()
            return True

        def _refresh_procs(self) -> None:
            all_p = list_processes()
            q = self.filter_text
            self.visible_procs = [
                p
                for p in all_p
                if (not q) or (q in str(p.pid)) or (q in p.user.lower()) or (q in p.command.lower())
            ][:65]

            child = self.listbox.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.listbox.remove(child)
                child = nxt

            reselect_idx = 0
            for i, p in enumerate(self.visible_procs):
                if p.pid == self.selected_pid:
                    reselect_idx = i
                row = Gtk.ListBoxRow()
                hb = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                hb.set_size_request(-1, 28)

                for txt, w, exp in (
                    (f"{p.pid:6d}", 72, False),
                    (p.user, 96, False),
                    (f"{p.cpu_pct:5.1f}", 68, False),
                    (f"{p.mem_pct:5.1f}", 68, False),
                    (p.command, -1, True),
                ):
                    l = Gtk.Label(label=txt, xalign=0, ellipsize=3 if exp else 0)
                    l.add_css_class("mono")
                    if exp:
                        l.set_hexpand(True)
                    else:
                        l.set_size_request(w, -1)
                    hb.append(l)
                row.set_child(hb)
                self.listbox.append(row)

            sel = self.listbox.get_row_at_index(reselect_idx)
            if sel is not None:
                self.listbox.select_row(sel)

    class MonitorApp(Gtk.Application):
        def __init__(self) -> None:
            super().__init__(application_id="com.ontaic.berry.monitor")

        def do_activate(self) -> None:
            apply_berry_theme()
            MonitorWindow(self).present()

    return MonitorApp().run([])


def main() -> int:
    try:
        return _run_monitor()
    except ImportError as exc:
        print(f"GTK4 runtime unavailable: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

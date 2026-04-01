from __future__ import annotations

import os
import queue
import threading
import traceback
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from network_ai.analyzer import analyze_capture
from network_ai.collector import CaptureConfig, collect_samples, write_capture_csv
from network_ai.report import write_reports
from network_ai.simulator import generate_demo_capture


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
REPORT_DIR = BASE_DIR / "reports"
DATA_CACHE_PREFIXES = ("demo_", "live_", "wrapper_demo", "gui_cli_check")
DATA_CACHE_EXACT_NAMES = {"demo_capture.csv", "latest_capture.csv"}
REPORT_CACHE_PREFIXES = ("demo_", "live_", "analysis_", "wrapper_demo", "gui_cli_check")
REPORT_CACHE_EXACT_NAMES = {
    "demo_report.html",
    "demo_report.md",
    "demo_analysis.json",
    "latest_report.html",
    "latest_report.md",
    "latest_analysis.json",
}
REPORT_CACHE_SUFFIXES = {".html", ".md", ".json"}


@dataclass(slots=True)
class WorkflowResult:
    title: str
    csv_path: Path
    markdown_path: Path
    html_path: Path
    json_path: Path
    analysis: dict[str, object]


def launch_gui() -> int:
    app = BandwidthMonitorApp()
    app.run()
    return 0


class BandwidthMonitorApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("Bandwidth Monitor + AI Analysis")
        self.root.geometry("1080x760")
        self.root.minsize(960, 700)
        self.root.configure(bg="#eef4fb")

        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.worker_thread: threading.Thread | None = None
        self.pending_finish_ts: float | None = None
        self.last_result: WorkflowResult | None = None

        self._build_style()
        self._build_layout()
        self.root.after(150, self._poll_result_queue)
        self.root.after(1000, self._tick_timer)

    def run(self) -> None:
        self.root.mainloop()

    def _build_style(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("App.TFrame", background="#eef4fb")
        style.configure("Card.TFrame", background="#ffffff")
        style.configure(
            "HeroTitle.TLabel",
            background="#eef4fb",
            foreground="#102033",
            font=("Segoe UI Semibold", 22),
        )
        style.configure(
            "HeroBody.TLabel",
            background="#eef4fb",
            foreground="#5b6b80",
            font=("Segoe UI", 10),
        )
        style.configure(
            "Section.TLabel",
            background="#ffffff",
            foreground="#102033",
            font=("Segoe UI Semibold", 12),
        )
        style.configure(
            "Body.TLabel",
            background="#ffffff",
            foreground="#445568",
            font=("Segoe UI", 10),
        )
        style.configure("Primary.TButton", font=("Segoe UI Semibold", 10))
        style.configure("Secondary.TButton", font=("Segoe UI", 10))
        style.configure(
            "Status.TLabel",
            background="#ffffff",
            foreground="#1e4fd4",
            font=("Segoe UI Semibold", 10),
        )

    def _build_layout(self) -> None:
        outer = ttk.Frame(self.root, style="App.TFrame", padding=22)
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(1, weight=1)

        hero = ttk.Frame(outer, style="App.TFrame")
        hero.grid(row=0, column=0, sticky="ew", pady=(0, 18))
        hero.columnconfigure(0, weight=1)
        ttk.Label(hero, text="Bandwidth Monitor + AI Analysis", style="HeroTitle.TLabel").grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(
            hero,
            text=(
                "Run a classroom-friendly network monitoring demo, capture real traffic, "
                "or analyze an existing CSV without touching the command line."
            ),
            style="HeroBody.TLabel",
            wraplength=820,
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))

        body = ttk.Frame(outer, style="App.TFrame")
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        self._build_workflow_panel(body)
        self._build_result_panel(body)

    def _build_workflow_panel(self, parent: ttk.Frame) -> None:
        panel = ttk.Frame(parent, style="Card.TFrame", padding=18)
        panel.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(1, weight=1)

        ttk.Label(panel, text="Workflow", style="Section.TLabel").grid(row=0, column=0, sticky="w")

        notebook = ttk.Notebook(panel)
        notebook.grid(row=1, column=0, sticky="nsew", pady=(12, 0))

        self._build_demo_tab(notebook)
        self._build_monitor_tab(notebook)
        self._build_analyze_tab(notebook)

    def _build_demo_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=16, style="Card.TFrame")
        tab.columnconfigure(1, weight=1)
        notebook.add(tab, text="Quick Demo")

        ttk.Label(tab, text="Generate sample traffic data and a report.", style="Body.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 12)
        )

        self.demo_samples_var = tk.IntVar(value=48)
        self.demo_interval_var = tk.IntVar(value=5)
        self.demo_seed_var = tk.IntVar(value=7)

        self._add_labeled_spinbox(tab, 1, "Samples", self.demo_samples_var, 12, 300)
        self._add_labeled_spinbox(tab, 2, "Interval (sec)", self.demo_interval_var, 1, 60)
        self._add_labeled_spinbox(tab, 3, "Random seed", self.demo_seed_var, 1, 999)

        ttk.Button(
            tab,
            text="Run Demo",
            style="Primary.TButton",
            command=self._start_demo_workflow,
        ).grid(row=4, column=0, sticky="w", pady=(16, 0))

    def _build_monitor_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=16, style="Card.TFrame")
        tab.columnconfigure(1, weight=1)
        notebook.add(tab, text="Live Monitor")

        ttk.Label(
            tab,
            text="Capture real bandwidth usage from this Windows machine and create an AI report.",
            style="Body.TLabel",
            wraplength=520,
        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        self.monitor_samples_var = tk.IntVar(value=30)
        self.monitor_interval_var = tk.IntVar(value=2)
        self.monitor_active_only_var = tk.BooleanVar(value=True)

        self._add_labeled_spinbox(tab, 1, "Samples", self.monitor_samples_var, 5, 300)
        self._add_labeled_spinbox(tab, 2, "Interval (sec)", self.monitor_interval_var, 1, 60)

        ttk.Checkbutton(
            tab,
            text="Capture only active interfaces",
            variable=self.monitor_active_only_var,
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Button(
            tab,
            text="Start Live Monitor",
            style="Primary.TButton",
            command=self._start_monitor_workflow,
        ).grid(row=4, column=0, sticky="w", pady=(16, 0))

    def _build_analyze_tab(self, notebook: ttk.Notebook) -> None:
        tab = ttk.Frame(notebook, padding=16, style="Card.TFrame")
        tab.columnconfigure(1, weight=1)
        notebook.add(tab, text="Analyze CSV")

        ttk.Label(tab, text="Open a previous capture CSV and regenerate the reports.", style="Body.TLabel").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=(0, 12)
        )

        self.analyze_input_var = tk.StringVar(value=str(DATA_DIR / "latest_capture.csv"))

        ttk.Label(tab, text="CSV file", style="Body.TLabel").grid(row=1, column=0, sticky="w", pady=6)
        ttk.Entry(tab, textvariable=self.analyze_input_var).grid(row=1, column=1, sticky="ew", padx=(12, 8))
        ttk.Button(tab, text="Browse", style="Secondary.TButton", command=self._browse_capture_csv).grid(
            row=1, column=2, sticky="ew"
        )

        ttk.Button(
            tab,
            text="Analyze File",
            style="Primary.TButton",
            command=self._start_analyze_workflow,
        ).grid(row=2, column=0, sticky="w", pady=(16, 0))

    def _build_result_panel(self, parent: ttk.Frame) -> None:
        panel = ttk.Frame(parent, style="Card.TFrame", padding=18)
        panel.grid(row=0, column=1, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(2, weight=1)

        ttk.Label(panel, text="Result", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        self.status_var = tk.StringVar(value="Ready. Choose a workflow on the left.")
        ttk.Label(panel, textvariable=self.status_var, style="Status.TLabel", wraplength=320).grid(
            row=1, column=0, sticky="w", pady=(8, 12)
        )

        self.output_text = tk.Text(
            panel,
            height=18,
            wrap="word",
            bg="#f8fbff",
            fg="#183044",
            relief="flat",
            font=("Consolas", 10),
            padx=12,
            pady=12,
        )
        self.output_text.grid(row=2, column=0, sticky="nsew")
        self.output_text.insert(
            "1.0",
            "Summary will appear here after you run a workflow.\n\n"
            "Recommended first step:\n"
            "1. Click Quick Demo\n"
            "2. Press Run Demo\n"
            "3. Open the HTML report",
        )
        self.output_text.configure(state="disabled")

        button_row = ttk.Frame(panel, style="Card.TFrame")
        button_row.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        for index in range(4):
            button_row.columnconfigure(index, weight=1)

        self.open_html_button = ttk.Button(
            button_row,
            text="Open HTML Report",
            style="Secondary.TButton",
            command=self._open_last_html,
            state="disabled",
        )
        self.open_html_button.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.open_csv_button = ttk.Button(
            button_row,
            text="Open CSV",
            style="Secondary.TButton",
            command=self._open_last_csv,
            state="disabled",
        )
        self.open_csv_button.grid(row=0, column=1, sticky="ew", padx=(0, 8))

        self.clear_cache_button = ttk.Button(
            button_row,
            text="ล้าง Cache",
            style="Secondary.TButton",
            command=self._clear_cache_files,
        )
        self.clear_cache_button.grid(row=0, column=2, sticky="ew", padx=(0, 8))

        self.open_folder_button = ttk.Button(
            button_row,
            text="Open Reports Folder",
            style="Secondary.TButton",
            command=lambda: self._open_path(REPORT_DIR),
        )
        self.open_folder_button.grid(row=0, column=3, sticky="ew")

        self.progress = ttk.Progressbar(panel, mode="indeterminate")
        self.progress.grid(row=4, column=0, sticky="ew", pady=(12, 0))

    def _add_labeled_spinbox(
        self,
        parent: ttk.Frame,
        row: int,
        label: str,
        variable: tk.IntVar,
        minimum: int,
        maximum: int,
    ) -> None:
        ttk.Label(parent, text=label, style="Body.TLabel").grid(row=row, column=0, sticky="w", pady=6)
        spinbox = ttk.Spinbox(parent, from_=minimum, to=maximum, textvariable=variable, width=10)
        spinbox.grid(row=row, column=1, sticky="w", pady=6, padx=(12, 0))

    def _browse_capture_csv(self) -> None:
        selected = filedialog.askopenfilename(
            title="Select capture CSV",
            initialdir=str(DATA_DIR),
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if selected:
            self.analyze_input_var.set(selected)

    def _start_demo_workflow(self) -> None:
        samples = max(self.demo_samples_var.get(), 1)
        interval = max(self.demo_interval_var.get(), 1)
        seed = max(self.demo_seed_var.get(), 1)
        self._start_background_job(
            title="Quick Demo",
            estimated_seconds=samples * interval,
            worker=lambda: self._run_demo(samples, interval, seed),
        )

    def _start_monitor_workflow(self) -> None:
        samples = max(self.monitor_samples_var.get(), 1)
        interval = max(self.monitor_interval_var.get(), 1)
        active_only = self.monitor_active_only_var.get()
        self._start_background_job(
            title="Live Monitor",
            estimated_seconds=samples * interval,
            worker=lambda: self._run_monitor(samples, interval, active_only),
        )

    def _start_analyze_workflow(self) -> None:
        capture_path = Path(self.analyze_input_var.get()).expanduser()
        self._start_background_job(
            title="Analyze CSV",
            estimated_seconds=None,
            worker=lambda: self._run_analyze(capture_path),
        )

    def _start_background_job(
        self,
        title: str,
        worker,
        estimated_seconds: int | None,
    ) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showwarning("Busy", "A workflow is already running. Wait for it to finish first.")
            return

        self.last_result = None
        if estimated_seconds:
            self.pending_finish_ts = datetime.now().timestamp() + estimated_seconds
        else:
            self.pending_finish_ts = None

        self.status_var.set(f"{title} started. Please wait...")
        self._set_output_text(f"{title} is running...\n\nThis may take a little while for live capture.")
        self.progress.start(12)
        self._set_report_buttons(enabled=False)

        def job_wrapper() -> None:
            try:
                result = worker()
            except Exception as exc:  # noqa: BLE001
                self.result_queue.put(("error", (title, exc, traceback.format_exc())))
                return
            self.result_queue.put(("success", result))

        self.worker_thread = threading.Thread(target=job_wrapper, daemon=True)
        self.worker_thread.start()

    def _run_demo(self, samples: int, interval: int, seed: int) -> WorkflowResult:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = DATA_DIR / f"demo_{stamp}.csv"
        markdown_path = REPORT_DIR / f"demo_{stamp}.md"
        html_path = REPORT_DIR / f"demo_{stamp}.html"
        json_path = REPORT_DIR / f"demo_{stamp}.json"

        records = generate_demo_capture(sample_count=samples, interval_seconds=interval, seed=seed)
        write_capture_csv(records, csv_path)
        analysis = analyze_capture(csv_path)
        write_reports(analysis, markdown_path, html_path, json_path)
        return WorkflowResult("Quick Demo", csv_path, markdown_path, html_path, json_path, analysis)

    def _run_monitor(self, samples: int, interval: int, active_only: bool) -> WorkflowResult:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        csv_path = DATA_DIR / f"live_{stamp}.csv"
        markdown_path = REPORT_DIR / f"live_{stamp}.md"
        html_path = REPORT_DIR / f"live_{stamp}.html"
        json_path = REPORT_DIR / f"live_{stamp}.json"

        config = CaptureConfig(
            interval_seconds=interval,
            sample_count=samples,
            include_inactive=not active_only,
        )
        records, _backend = collect_samples(config)
        write_capture_csv(records, csv_path)
        analysis = analyze_capture(csv_path)
        write_reports(analysis, markdown_path, html_path, json_path)
        return WorkflowResult("Live Monitor", csv_path, markdown_path, html_path, json_path, analysis)

    def _run_analyze(self, capture_path: Path) -> WorkflowResult:
        if not capture_path.exists():
            raise FileNotFoundError(capture_path)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        markdown_path = REPORT_DIR / f"analysis_{stamp}.md"
        html_path = REPORT_DIR / f"analysis_{stamp}.html"
        json_path = REPORT_DIR / f"analysis_{stamp}.json"

        analysis = analyze_capture(capture_path)
        write_reports(analysis, markdown_path, html_path, json_path)
        return WorkflowResult("Analyze CSV", capture_path, markdown_path, html_path, json_path, analysis)

    def _poll_result_queue(self) -> None:
        try:
            while True:
                status, payload = self.result_queue.get_nowait()
                self.progress.stop()
                self.pending_finish_ts = None
                if status == "success":
                    self._handle_success(payload)
                else:
                    self._handle_error(payload)
        except queue.Empty:
            pass
        finally:
            self.root.after(150, self._poll_result_queue)

    def _tick_timer(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive() and self.pending_finish_ts:
            remaining = max(int(self.pending_finish_ts - datetime.now().timestamp()), 0)
            self.status_var.set(f"Working... estimated remaining time: about {remaining} sec")
        self.root.after(1000, self._tick_timer)

    def _handle_success(self, result: WorkflowResult) -> None:
        self.last_result = result
        overview = result.analysis["overview"]
        patterns = result.analysis["patterns"]
        insights = result.analysis["insights"]
        profile_labels = patterns.get("traffic_profile_labels", patterns["traffic_profile"])
        summary = [
            f"งานที่รัน: {result.title}",
            f"CSV: {result.csv_path}",
            f"รายงาน HTML: {result.html_path}",
            "",
            f"ค่าเฉลี่ยการรับส่งข้อมูล: {overview['avg_total_mbps']:.2f} Mbps",
            f"ค่าสูงสุดของการรับส่งข้อมูล: {overview['peak_total_mbps']:.2f} Mbps",
            f"โปรไฟล์การใช้งาน: {', '.join(profile_labels)}",
            "",
            "ข้อค้นพบจาก AI:",
        ]
        summary.extend(f"- {item}" for item in insights[:4])
        self._set_output_text("\n".join(summary))
        self.status_var.set(f"{result.title} completed successfully.")
        self._set_report_buttons(enabled=True)
        messagebox.showinfo("Completed", f"{result.title} finished.\n\nHTML report:\n{result.html_path}")

    def _handle_error(self, payload: tuple[str, Exception, str]) -> None:
        title, error, trace_text = payload
        self.status_var.set(f"{title} failed.")
        self._set_output_text(f"{title} failed.\n\n{error}\n\n{trace_text}")
        self._set_report_buttons(enabled=False)
        messagebox.showerror("Workflow failed", f"{title} failed:\n\n{error}")

    def _set_output_text(self, content: str) -> None:
        self.output_text.configure(state="normal")
        self.output_text.delete("1.0", "end")
        self.output_text.insert("1.0", content)
        self.output_text.configure(state="disabled")

    def _set_report_buttons(self, enabled: bool) -> None:
        state = "normal" if enabled else "disabled"
        self.open_html_button.configure(state=state)
        self.open_csv_button.configure(state=state)

    def _clear_cache_files(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            messagebox.showwarning("Busy", "A workflow is running. Wait for it to finish before clearing cache.")
            return

        cache_files = self._collect_cache_files()
        if not cache_files:
            messagebox.showinfo("ล้าง Cache", "ไม่พบไฟล์ cache ที่ต้องลบ")
            return

        total_bytes = sum(path.stat().st_size for path in cache_files if path.exists())
        total_mb = total_bytes / 1_000_000
        confirmed = messagebox.askyesno(
            "ยืนยันการล้าง Cache",
            (
                f"ต้องการลบไฟล์ cache ที่โปรแกรมสร้างเองจำนวน {len(cache_files)} ไฟล์ "
                f"(ประมาณ {total_mb:.2f} MB) หรือไม่?\n\n"
                "ระบบจะลบเฉพาะไฟล์ CSV/HTML/MD/JSON ที่สร้างจากการรันโปรแกรม "
                "และจะไม่ลบไฟล์สรุปโปรเจกต์หรือ PDF"
            ),
        )
        if not confirmed:
            return

        deleted = 0
        failed: list[str] = []
        for path in cache_files:
            try:
                path.unlink(missing_ok=True)
                deleted += 1
            except OSError as exc:
                failed.append(f"{path.name}: {exc}")

        if self.last_result and (
            self.last_result.csv_path in cache_files
            or self.last_result.html_path in cache_files
            or self.last_result.markdown_path in cache_files
            or self.last_result.json_path in cache_files
        ):
            self.last_result = None
            self._set_report_buttons(enabled=False)

        message_lines = [
            f"ลบไฟล์ cache แล้ว {deleted} ไฟล์",
            f"ขนาดที่เคลียร์ประมาณ {total_mb:.2f} MB",
        ]
        if failed:
            message_lines.append("")
            message_lines.append("ไฟล์ที่ลบไม่สำเร็จ:")
            message_lines.extend(failed[:6])

        self.status_var.set(f"ล้าง cache แล้ว {deleted} ไฟล์")
        self._set_output_text("\n".join(message_lines))
        messagebox.showinfo("ล้าง Cache เสร็จแล้ว", "\n".join(message_lines))

    def _collect_cache_files(self) -> list[Path]:
        cache_files: list[Path] = []
        for path in DATA_DIR.iterdir():
            if not path.is_file():
                continue
            if self._is_generated_data_cache(path):
                cache_files.append(path)

        for path in REPORT_DIR.iterdir():
            if not path.is_file():
                continue
            if self._is_generated_report_cache(path):
                cache_files.append(path)

        cache_files.sort(key=lambda item: (str(item.parent), item.name))
        return cache_files

    def _is_generated_data_cache(self, path: Path) -> bool:
        if path.name in DATA_CACHE_EXACT_NAMES:
            return True
        return path.suffix.lower() == ".csv" and path.stem.startswith(DATA_CACHE_PREFIXES)

    def _is_generated_report_cache(self, path: Path) -> bool:
        if path.name in REPORT_CACHE_EXACT_NAMES:
            return True
        return path.suffix.lower() in REPORT_CACHE_SUFFIXES and path.stem.startswith(REPORT_CACHE_PREFIXES)

    def _open_last_html(self) -> None:
        if self.last_result:
            self._open_path(self.last_result.html_path)

    def _open_last_csv(self) -> None:
        if self.last_result:
            self._open_path(self.last_result.csv_path)

    def _open_path(self, path: Path) -> None:
        if not path.exists():
            messagebox.showwarning("Missing file", f"File not found:\n{path}")
            return
        try:
            os.startfile(path)  # type: ignore[attr-defined]
        except AttributeError:
            webbrowser.open(path.as_uri())

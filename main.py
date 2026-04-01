from __future__ import annotations

import argparse
import sys
from pathlib import Path

from network_ai.analyzer import analyze_capture
from network_ai.collector import CaptureConfig, collect_samples, write_capture_csv
from network_ai.gui import launch_gui
from network_ai.report import write_reports
from network_ai.simulator import generate_demo_capture


DEFAULT_CAPTURE_PATH = Path("data/latest_capture.csv")
DEFAULT_MARKDOWN_REPORT = Path("reports/latest_report.md")
DEFAULT_HTML_REPORT = Path("reports/latest_report.html")
DEFAULT_JSON_REPORT = Path("reports/latest_analysis.json")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Bandwidth Monitor + AI analysis for a networking mini project."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    monitor_parser = subparsers.add_parser(
        "monitor", help="Capture real bandwidth usage from the current machine."
    )
    monitor_parser.add_argument("--samples", type=int, default=30, help="Number of samples to capture.")
    monitor_parser.add_argument("--interval", type=int, default=2, help="Seconds between samples.")
    monitor_parser.add_argument("--output", default=str(DEFAULT_CAPTURE_PATH), help="CSV output path.")
    monitor_parser.add_argument(
        "--active-only", action="store_true", help="Skip inactive interfaces in the capture file."
    )
    monitor_parser.add_argument(
        "--skip-analysis", dest="analyze", action="store_false", help="Skip report generation."
    )
    monitor_parser.add_argument("--markdown", default=str(DEFAULT_MARKDOWN_REPORT))
    monitor_parser.add_argument("--html", default=str(DEFAULT_HTML_REPORT))
    monitor_parser.add_argument("--json", default=str(DEFAULT_JSON_REPORT))
    monitor_parser.set_defaults(analyze=True)

    analyze_parser = subparsers.add_parser(
        "analyze", help="Analyze an existing capture CSV and build reports."
    )
    analyze_parser.add_argument("--input", default=str(DEFAULT_CAPTURE_PATH), help="Input CSV path.")
    analyze_parser.add_argument("--markdown", default=str(DEFAULT_MARKDOWN_REPORT))
    analyze_parser.add_argument("--html", default=str(DEFAULT_HTML_REPORT))
    analyze_parser.add_argument("--json", default=str(DEFAULT_JSON_REPORT))

    simulate_parser = subparsers.add_parser(
        "simulate",
        help="Generate deterministic sample data for demos without waiting on real traffic.",
    )
    simulate_parser.add_argument("--samples", type=int, default=48)
    simulate_parser.add_argument("--interval", type=int, default=5)
    simulate_parser.add_argument("--seed", type=int, default=7)
    simulate_parser.add_argument("--output", default="data/demo_capture.csv")
    simulate_parser.add_argument("--skip-analysis", dest="analyze", action="store_false")
    simulate_parser.add_argument("--markdown", default="reports/demo_report.md")
    simulate_parser.add_argument("--html", default="reports/demo_report.html")
    simulate_parser.add_argument("--json", default="reports/demo_analysis.json")
    simulate_parser.set_defaults(analyze=True)

    subparsers.add_parser("gui", help="Launch the desktop GUI.")

    return parser


def run_monitor(args: argparse.Namespace) -> int:
    config = CaptureConfig(
        interval_seconds=max(args.interval, 1),
        sample_count=max(args.samples, 1),
        include_inactive=not args.active_only,
    )
    records, backend = collect_samples(config)
    output_path = Path(args.output)
    write_capture_csv(records, output_path)
    print(f"Captured {len(records)} records using {backend} -> {output_path}")

    if args.analyze:
        analysis = analyze_capture(output_path)
        report_paths = write_reports(
            analysis,
            markdown_path=Path(args.markdown),
            html_path=Path(args.html),
            json_path=Path(args.json),
        )
        print_report_summary(report_paths, analysis)
    return 0


def run_analyze(args: argparse.Namespace) -> int:
    analysis = analyze_capture(Path(args.input))
    report_paths = write_reports(
        analysis,
        markdown_path=Path(args.markdown),
        html_path=Path(args.html),
        json_path=Path(args.json),
    )
    print_report_summary(report_paths, analysis)
    return 0


def run_simulate(args: argparse.Namespace) -> int:
    records = generate_demo_capture(
        sample_count=max(args.samples, 1),
        interval_seconds=max(args.interval, 1),
        seed=args.seed,
    )
    output_path = Path(args.output)
    write_capture_csv(records, output_path)
    print(f"Generated {len(records)} synthetic records -> {output_path}")

    if args.analyze:
        analysis = analyze_capture(output_path)
        report_paths = write_reports(
            analysis,
            markdown_path=Path(args.markdown),
            html_path=Path(args.html),
            json_path=Path(args.json),
        )
        print_report_summary(report_paths, analysis)
    return 0


def print_report_summary(report_paths: dict[str, Path], analysis: dict[str, object]) -> None:
    overview = analysis["overview"]
    insights = analysis["insights"]
    profile_labels = analysis["patterns"].get("traffic_profile_labels", analysis["patterns"]["traffic_profile"])
    print(f"รายงาน Markdown: {report_paths['markdown']}")
    print(f"รายงาน HTML: {report_paths['html']}")
    print(f"ไฟล์ JSON: {report_paths['json']}")
    print(
        "สรุป: "
        f"avg={overview['avg_total_mbps']:.2f} Mbps, "
        f"peak={overview['peak_total_mbps']:.2f} Mbps, "
        f"profile={', '.join(profile_labels)}"
    )
    if insights:
        print(f"ข้อค้นพบหลัก: {insights[0]}")


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]

    if not argv:
        return launch_gui()

    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "gui":
            return launch_gui()
        if args.command == "monitor":
            return run_monitor(args)
        if args.command == "analyze":
            return run_analyze(args)
        if args.command == "simulate":
            return run_simulate(args)
    except FileNotFoundError as exc:
        print(f"Missing file: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"Runtime error: {exc}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"Input error: {exc}", file=sys.stderr)
        return 1

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

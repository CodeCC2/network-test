from __future__ import annotations

import csv
import re
import shutil
import statistics
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


TYPEPERF_COUNTERS = [
    r"\Network Interface(*)\Bytes Received/sec",
    r"\Network Interface(*)\Bytes Sent/sec",
]

TYPEPERF_PATTERN = re.compile(
    r"^\\\\[^\\]+\\Network Interface\((.+)\)\\Bytes (Received|Sent)/sec$",
    re.IGNORECASE,
)

CSV_FIELDNAMES = [
    "timestamp",
    "sample_index",
    "interval_seconds",
    "interface",
    "download_bps",
    "upload_bps",
    "total_bps",
    "backend",
]


@dataclass(slots=True)
class CaptureConfig:
    interval_seconds: int = 2
    sample_count: int = 30
    include_inactive: bool = True


def collect_samples(config: CaptureConfig) -> tuple[list[dict[str, object]], str]:
    last_error: Exception | None = None

    if shutil.which("typeperf"):
        try:
            records = _collect_with_typeperf(config)
            if records:
                for record in records:
                    record["backend"] = "typeperf"
                return records, "typeperf"
        except Exception as exc:
            last_error = exc

    try:
        records = _collect_with_netstat(config)
        for record in records:
            record["backend"] = "netstat"
        return records, "netstat"
    except Exception as exc:
        if last_error is not None:
            raise RuntimeError(
                f"Failed to capture with typeperf ({last_error}) and netstat ({exc})."
            ) from exc
        raise RuntimeError(f"Failed to capture network statistics: {exc}") from exc


def write_capture_csv(records: list[dict[str, object]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDNAMES)
        writer.writeheader()
        for record in records:
            writer.writerow(record)


def _collect_with_typeperf(config: CaptureConfig) -> list[dict[str, object]]:
    command = [
        "typeperf",
        *TYPEPERF_COUNTERS,
        "-si",
        str(config.interval_seconds),
        "-sc",
        str(config.sample_count),
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="ignore",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or "typeperf failed")

    rows = _parse_typeperf_csv(result.stdout)
    if len(rows) < 2:
        raise RuntimeError("typeperf did not return any samples")

    header = rows[0]
    mappings = _build_typeperf_column_map(header)
    records: list[dict[str, object]] = []

    for sample_index, row in enumerate(rows[1:], start=1):
        if len(row) != len(header):
            continue
        timestamp = _normalize_typeperf_timestamp(row[0])
        per_interface: dict[str, dict[str, float]] = {}

        for column_index, raw_value in enumerate(row[1:], start=1):
            mapping = mappings.get(column_index)
            if mapping is None:
                continue
            interface_name, metric_name = mapping
            per_interface.setdefault(interface_name, {"download_bps": 0.0, "upload_bps": 0.0})
            per_interface[interface_name][metric_name] = max(_safe_float(raw_value), 0.0)

        for interface_name, values in per_interface.items():
            total_bps = values["download_bps"] + values["upload_bps"]
            if not config.include_inactive and total_bps <= 0:
                continue
            records.append(
                {
                    "timestamp": timestamp,
                    "sample_index": sample_index,
                    "interval_seconds": config.interval_seconds,
                    "interface": interface_name,
                    "download_bps": round(values["download_bps"], 3),
                    "upload_bps": round(values["upload_bps"], 3),
                    "total_bps": round(total_bps, 3),
                    "backend": "typeperf",
                }
            )

    if not records:
        raise RuntimeError("typeperf returned only inactive interfaces")
    return records


def _collect_with_netstat(config: CaptureConfig) -> list[dict[str, object]]:
    snapshots: list[tuple[str, int, int]] = []
    for index in range(config.sample_count + 1):
        received_bytes, sent_bytes = _read_netstat_totals()
        timestamp = datetime.now().isoformat(timespec="seconds")
        snapshots.append((timestamp, received_bytes, sent_bytes))
        if index < config.sample_count:
            time.sleep(config.interval_seconds)

    records: list[dict[str, object]] = []
    for sample_index in range(1, len(snapshots)):
        previous = snapshots[sample_index - 1]
        current = snapshots[sample_index]
        delta_received = max(current[1] - previous[1], 0)
        delta_sent = max(current[2] - previous[2], 0)
        download_bps = delta_received / config.interval_seconds
        upload_bps = delta_sent / config.interval_seconds

        records.append(
            {
                "timestamp": current[0],
                "sample_index": sample_index,
                "interval_seconds": config.interval_seconds,
                "interface": "system_total",
                "download_bps": round(download_bps, 3),
                "upload_bps": round(upload_bps, 3),
                "total_bps": round(download_bps + upload_bps, 3),
                "backend": "netstat",
            }
        )

    return records


def _read_netstat_totals() -> tuple[int, int]:
    result = subprocess.run(
        ["netstat", "-e"],
        capture_output=True,
        text=True,
        check=False,
        encoding="utf-8",
        errors="ignore",
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "netstat failed")

    for line in result.stdout.splitlines():
        stripped = line.strip()
        if not stripped.startswith("Bytes"):
            continue
        parts = stripped.split()
        if len(parts) < 3:
            continue
        return int(parts[1]), int(parts[2])
    raise RuntimeError("Could not parse netstat output")


def _parse_typeperf_csv(stdout: str) -> list[list[str]]:
    quoted_lines = [line.strip() for line in stdout.splitlines() if line.strip().startswith('"')]
    return list(csv.reader(quoted_lines))


def _build_typeperf_column_map(header: list[str]) -> dict[int, tuple[str, str]]:
    mappings: dict[int, tuple[str, str]] = {}
    for column_index, column_name in enumerate(header[1:], start=1):
        match = TYPEPERF_PATTERN.match(column_name)
        if match is None:
            continue
        interface_name, direction = match.groups()
        metric_name = "download_bps" if direction.lower() == "received" else "upload_bps"
        mappings[column_index] = (interface_name, metric_name)
    return mappings


def _normalize_typeperf_timestamp(raw_timestamp: str) -> str:
    candidates: list[datetime] = []
    now = datetime.now()
    for fmt in (
        "%m/%d/%Y %H:%M:%S.%f",
        "%d/%m/%Y %H:%M:%S.%f",
        "%m/%d/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M:%S",
    ):
        try:
            candidates.append(datetime.strptime(raw_timestamp, fmt))
        except ValueError:
            continue
    if not candidates:
        return raw_timestamp
    chosen = min(candidates, key=lambda value: abs((value - now).total_seconds()))
    return chosen.isoformat(timespec="seconds")


def _safe_float(raw_value: str) -> float:
    try:
        return float(raw_value)
    except ValueError:
        values = [segment for segment in re.split(r"[^0-9.]+", raw_value) if segment]
        return statistics.fmean(float(segment) for segment in values) if values else 0.0

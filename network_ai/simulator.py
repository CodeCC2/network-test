from __future__ import annotations

import random
from datetime import datetime, timedelta


def generate_demo_capture(
    sample_count: int = 48,
    interval_seconds: int = 5,
    seed: int = 7,
) -> list[dict[str, object]]:
    randomizer = random.Random(seed)
    start = datetime.now() - timedelta(seconds=sample_count * interval_seconds)
    records: list[dict[str, object]] = []

    for sample_index in range(1, sample_count + 1):
        phase = sample_index / max(sample_count, 1)
        wifi_down, wifi_up = _phase_traffic(phase, sample_index, randomizer)
        vpn_down = max(wifi_down * randomizer.uniform(0.02, 0.06), 2_000.0)
        vpn_up = max(wifi_up * randomizer.uniform(0.01, 0.05), 1_000.0)
        timestamp = (start + timedelta(seconds=sample_index * interval_seconds)).isoformat(timespec="seconds")
        records.extend(
            [
                _build_record(timestamp, sample_index, interval_seconds, "Wi-Fi", wifi_down, wifi_up),
                _build_record(timestamp, sample_index, interval_seconds, "VPN Adapter", vpn_down, vpn_up),
            ]
        )

    return records


def _phase_traffic(phase: float, sample_index: int, randomizer: random.Random) -> tuple[float, float]:
    if phase < 0.2:
        download_bps = randomizer.uniform(30_000, 180_000)
        upload_bps = randomizer.uniform(10_000, 60_000)
    elif phase < 0.5:
        download_bps = randomizer.uniform(800_000, 3_500_000)
        upload_bps = randomizer.uniform(120_000, 550_000)
        if sample_index % 6 == 0:
            download_bps *= randomizer.uniform(1.8, 2.8)
    elif phase < 0.75:
        download_bps = randomizer.uniform(7_000_000, 15_000_000)
        upload_bps = randomizer.uniform(200_000, 900_000)
    else:
        download_bps = randomizer.uniform(500_000, 2_500_000)
        upload_bps = randomizer.uniform(2_500_000, 7_500_000)
        if sample_index % 5 == 0:
            upload_bps *= randomizer.uniform(1.2, 1.9)

    jitter = randomizer.uniform(0.9, 1.1)
    return download_bps * jitter, upload_bps * jitter


def _build_record(
    timestamp: str,
    sample_index: int,
    interval_seconds: int,
    interface: str,
    download_bps: float,
    upload_bps: float,
) -> dict[str, object]:
    return {
        "timestamp": timestamp,
        "sample_index": sample_index,
        "interval_seconds": interval_seconds,
        "interface": interface,
        "download_bps": round(download_bps, 3),
        "upload_bps": round(upload_bps, 3),
        "total_bps": round(download_bps + upload_bps, 3),
        "backend": "simulated",
    }

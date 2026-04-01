from __future__ import annotations

import csv
import statistics
from collections import defaultdict
from datetime import datetime
from pathlib import Path


TRAFFIC_PROFILE_LABELS = {
    "download-heavy": "เน้นดาวน์โหลด",
    "upload-heavy": "เน้นอัปโหลด",
    "balanced": "สมดุล",
    "bursty": "ผันผวนสูง",
    "steady-high-load": "ใช้งานสูงต่อเนื่อง",
    "stable": "ค่อนข้างคงที่",
    "mostly-idle": "ส่วนใหญ่ไม่มีการใช้งาน",
}


def analyze_capture(capture_path: Path) -> dict[str, object]:
    records = load_capture(capture_path)
    if not records:
        raise ValueError(f"No records found in {capture_path}")

    overall_series = _aggregate_overall_series(records)
    interface_summary = _summarize_interfaces(records, overall_series)
    overview = _build_overview(overall_series)
    patterns = _detect_patterns(overall_series, overview)
    insights = _build_insights(overview, patterns, interface_summary)
    recommendations = _build_recommendations(overview, patterns)
    spikes = _extract_spikes(overall_series, patterns["spike_threshold_bps"])

    return {
        "source_file": str(capture_path),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "overview": overview,
        "patterns": patterns,
        "insights": insights,
        "recommendations": recommendations,
        "top_interfaces": interface_summary,
        "spikes": spikes,
        "series": [
            {
                **point,
                "download_mbps": _bps_to_mbps(point["download_bps"]),
                "upload_mbps": _bps_to_mbps(point["upload_bps"]),
                "total_mbps": _bps_to_mbps(point["total_bps"]),
            }
            for point in overall_series
        ],
        "methodology": [
            "เก็บข้อมูลแบนด์วิดท์จาก Windows performance counters หรือ netstat",
            "วิเคราะห์ด้วยค่าเฉลี่ย ส่วนเบี่ยงเบนมาตรฐาน เปอร์เซ็นไทล์ และ run-length analysis",
            "สรุปผลในรูปแบบที่อธิบายได้โดยไม่ต้องพึ่ง AI API ภายนอก",
        ],
    }


def load_capture(capture_path: Path) -> list[dict[str, object]]:
    with capture_path.open("r", newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        records: list[dict[str, object]] = []
        for row in reader:
            records.append(
                {
                    "timestamp": row["timestamp"],
                    "sample_index": int(row["sample_index"]),
                    "interval_seconds": float(row["interval_seconds"]),
                    "interface": row["interface"],
                    "download_bps": float(row["download_bps"]),
                    "upload_bps": float(row["upload_bps"]),
                    "total_bps": float(row["total_bps"]),
                    "backend": row.get("backend", "unknown"),
                }
            )
    return records


def _aggregate_overall_series(records: list[dict[str, object]]) -> list[dict[str, object]]:
    buckets: dict[int, dict[str, object]] = {}
    for record in sorted(records, key=lambda item: (item["sample_index"], item["interface"])):
        sample_index = int(record["sample_index"])
        if sample_index not in buckets:
            buckets[sample_index] = {
                "timestamp": record["timestamp"],
                "sample_index": sample_index,
                "interval_seconds": float(record["interval_seconds"]),
                "download_bps": 0.0,
                "upload_bps": 0.0,
                "total_bps": 0.0,
            }
        buckets[sample_index]["download_bps"] += float(record["download_bps"])
        buckets[sample_index]["upload_bps"] += float(record["upload_bps"])
        buckets[sample_index]["total_bps"] += float(record["total_bps"])
    return [buckets[key] for key in sorted(buckets)]


def _build_overview(series: list[dict[str, object]]) -> dict[str, object]:
    total_download_bytes = sum(point["download_bps"] * point["interval_seconds"] for point in series)
    total_upload_bytes = sum(point["upload_bps"] * point["interval_seconds"] for point in series)
    total_values = [float(point["total_bps"]) for point in series]
    peak_point = max(series, key=lambda point: point["total_bps"])
    peak_total_bps = float(peak_point["total_bps"])
    idle_threshold = max(50_000.0, peak_total_bps * 0.04)
    active_ratio = 1.0 - (
        sum(1 for value in total_values if value <= idle_threshold) / max(len(total_values), 1)
    )

    return {
        "samples": len(series),
        "duration_seconds": round(sum(float(point["interval_seconds"]) for point in series), 2),
        "avg_download_mbps": round(_bps_to_mbps(statistics.fmean(point["download_bps"] for point in series)), 3),
        "avg_upload_mbps": round(_bps_to_mbps(statistics.fmean(point["upload_bps"] for point in series)), 3),
        "avg_total_mbps": round(_bps_to_mbps(statistics.fmean(total_values)), 3),
        "peak_total_mbps": round(_bps_to_mbps(peak_total_bps), 3),
        "peak_timestamp": peak_point["timestamp"],
        "peak_sample_index": peak_point["sample_index"],
        "p95_total_mbps": round(_bps_to_mbps(_percentile(total_values, 95)), 3),
        "total_download_mb": round(total_download_bytes / 1_000_000, 3),
        "total_upload_mb": round(total_upload_bytes / 1_000_000, 3),
        "active_ratio": round(active_ratio, 3),
    }


def _summarize_interfaces(
    records: list[dict[str, object]], overall_series: list[dict[str, object]]
) -> list[dict[str, object]]:
    totals_by_interface: dict[str, dict[str, float]] = defaultdict(
        lambda: {"bytes": 0.0, "peak_bps": 0.0, "avg_bps": 0.0, "samples": 0}
    )

    for record in records:
        interface_name = str(record["interface"])
        total_bytes = float(record["total_bps"]) * float(record["interval_seconds"])
        totals_by_interface[interface_name]["bytes"] += total_bytes
        totals_by_interface[interface_name]["peak_bps"] = max(
            totals_by_interface[interface_name]["peak_bps"], float(record["total_bps"])
        )
        totals_by_interface[interface_name]["avg_bps"] += float(record["total_bps"])
        totals_by_interface[interface_name]["samples"] += 1

    overall_total_bytes = sum(point["total_bps"] * point["interval_seconds"] for point in overall_series) or 1.0
    summary: list[dict[str, object]] = []
    for interface_name, metrics in totals_by_interface.items():
        avg_bps = metrics["avg_bps"] / max(metrics["samples"], 1)
        summary.append(
            {
                "interface": interface_name,
                "traffic_share_percent": round((metrics["bytes"] / overall_total_bytes) * 100.0, 2),
                "total_mb": round(metrics["bytes"] / 1_000_000, 3),
                "avg_mbps": round(_bps_to_mbps(avg_bps), 3),
                "peak_mbps": round(_bps_to_mbps(metrics["peak_bps"]), 3),
            }
        )
    summary.sort(key=lambda item: item["total_mb"], reverse=True)
    return summary


def _detect_patterns(series: list[dict[str, object]], overview: dict[str, object]) -> dict[str, object]:
    totals = [float(point["total_bps"]) for point in series]
    mean_total = statistics.fmean(totals)
    stdev_total = statistics.pstdev(totals) if len(totals) > 1 else 0.0
    p75_total = _percentile(totals, 75)
    p95_total = _percentile(totals, 95)
    spike_threshold = max(mean_total + (2 * stdev_total), p95_total, 300_000.0)
    sustained_threshold = max(p75_total, mean_total * 1.35, 500_000.0)
    idle_threshold = max(50_000.0, max(totals, default=0.0) * 0.04)

    spike_count = sum(1 for value in totals if value >= spike_threshold)
    longest_high_run = _longest_run(totals, lambda value: value >= sustained_threshold)
    longest_idle_run = _longest_run(totals, lambda value: value <= idle_threshold)
    idle_ratio = sum(1 for value in totals if value <= idle_threshold) / max(len(totals), 1)
    coefficient_of_variation = stdev_total / mean_total if mean_total else 0.0

    download_upload_ratio = overview["total_download_mb"] / max(overview["total_upload_mb"], 0.001)
    traffic_profile: list[str] = []
    if download_upload_ratio > 2.0:
        traffic_profile.append("download-heavy")
    elif download_upload_ratio < 0.7:
        traffic_profile.append("upload-heavy")
    else:
        traffic_profile.append("balanced")

    if coefficient_of_variation > 1.0 or spike_count >= max(3, len(totals) // 8):
        traffic_profile.append("bursty")
    elif longest_high_run >= max(4, len(totals) // 5):
        traffic_profile.append("steady-high-load")
    else:
        traffic_profile.append("stable")

    if idle_ratio > 0.55:
        traffic_profile.append("mostly-idle")

    return {
        "traffic_profile": traffic_profile,
        "traffic_profile_labels": [TRAFFIC_PROFILE_LABELS[item] for item in traffic_profile],
        "download_upload_ratio": round(download_upload_ratio, 3),
        "coefficient_of_variation": round(coefficient_of_variation, 3),
        "spike_count": spike_count,
        "spike_threshold_bps": round(spike_threshold, 3),
        "spike_threshold_mbps": round(_bps_to_mbps(spike_threshold), 3),
        "sustained_threshold_bps": round(sustained_threshold, 3),
        "sustained_threshold_mbps": round(_bps_to_mbps(sustained_threshold), 3),
        "longest_high_run": longest_high_run,
        "idle_ratio": round(idle_ratio, 3),
        "longest_idle_run": longest_idle_run,
    }


def _build_insights(
    overview: dict[str, object],
    patterns: dict[str, object],
    interface_summary: list[dict[str, object]],
) -> list[str]:
    profile_labels = patterns.get("traffic_profile_labels", patterns["traffic_profile"])
    insights = [
        (
            f"ทราฟฟิกเฉลี่ยอยู่ที่ {overview['avg_total_mbps']:.2f} Mbps และสูงสุดที่ "
            f"{overview['peak_total_mbps']:.2f} Mbps ใน sample {overview['peak_sample_index']}"
        ),
        (
            f"รูปแบบการใช้งานอยู่ในกลุ่ม {', '.join(profile_labels)} โดยปริมาณดาวน์โหลดมากกว่าอัปโหลด "
            f"{patterns['download_upload_ratio']:.2f} เท่า"
        ),
    ]

    if patterns["spike_count"] > 0:
        insights.append(
            f"พบจุดพุ่งสูง {patterns['spike_count']} ครั้ง เกิน {patterns['spike_threshold_mbps']:.2f} Mbps "
            "ซึ่งอาจเกิดจากการอัปเดตระบบ การสตรีม หรือการดาวน์โหลดไฟล์ขนาดใหญ่"
        )

    if patterns["longest_high_run"] >= 3:
        insights.append(
            f"ทราฟฟิกสูงกว่า {patterns['sustained_threshold_mbps']:.2f} Mbps ต่อเนื่อง "
            f"{patterns['longest_high_run']} sample"
        )

    if interface_summary:
        busiest = interface_summary[0]
        insights.append(
            f"อะแดปเตอร์ {busiest['interface']} รับภาระทราฟฟิก {busiest['traffic_share_percent']:.1f}% ของทั้งหมด"
        )

    if overview["active_ratio"] < 0.4:
        insights.append("ข้อมูลส่วนใหญ่ใกล้กับสถานะ idle จึงควรเก็บข้อมูลให้นานขึ้นเพื่อให้การวิเคราะห์แม่นยำขึ้น")

    return insights


def _build_recommendations(
    overview: dict[str, object],
    patterns: dict[str, object],
) -> list[str]:
    recommendations: list[str] = []

    if "bursty" in patterns["traffic_profile"]:
        recommendations.append(
            "ควรตรวจสอบการอัปเดตอัตโนมัติ การซิงก์คลาวด์ หรือการดาวน์โหลดเบื้องหลัง หากไม่ต้องการให้ทราฟฟิกพุ่งสูงเป็นช่วง ๆ"
        )

    if patterns["longest_high_run"] >= 4:
        recommendations.append(
            "หากช่วงใช้งานหนักต่อเนื่องส่งผลต่อผู้ใช้อื่น ควรย้ายงานโอนถ่ายข้อมูลขนาดใหญ่ไปทำในช่วงที่มีผู้ใช้น้อย"
        )

    if "upload-heavy" in patterns["traffic_profile"]:
        recommendations.append(
            "ทราฟฟิกที่เน้นอัปโหลดมักมาจากการสำรองข้อมูลขึ้นคลาวด์ กล้องวงจรปิด หรือวิดีโอคอล ควรตรวจสอบแอปเหล่านี้ก่อน"
        )

    if "download-heavy" in patterns["traffic_profile"]:
        recommendations.append(
            "ทราฟฟิกที่เน้นดาวน์โหลดมักมาจากการสตรีมและการอัปเดตโปรแกรม สามารถใช้ QoS หรือจำกัดแบนด์วิดท์เพื่อป้องกันผลกระทบต่อแอปที่ต้องการ latency ต่ำ"
        )

    if overview["samples"] < 20:
        recommendations.append(
            "ควรเก็บข้อมูลอย่างน้อย 20 ถึง 30 sample เพื่อให้ baseline และการตรวจจับความผิดปกติมีความน่าเชื่อถือมากขึ้น"
        )

    if not recommendations:
        recommendations.append("ลักษณะการใช้งานโดยรวมค่อนข้างคงที่ ควรเก็บข้อมูลในช่วงเวลาอื่นเพิ่มเพื่อเปรียบเทียบช่วงที่ใช้งานมากและน้อย")

    return recommendations


def _extract_spikes(series: list[dict[str, object]], spike_threshold_bps: float) -> list[dict[str, object]]:
    spikes = [
        {
            "timestamp": point["timestamp"],
            "sample_index": point["sample_index"],
            "total_mbps": round(_bps_to_mbps(point["total_bps"]), 3),
        }
        for point in series
        if point["total_bps"] >= spike_threshold_bps
    ]
    return spikes[:8]


def _longest_run(values: list[float], predicate) -> int:
    longest = 0
    current = 0
    for value in values:
        if predicate(value):
            current += 1
            longest = max(longest, current)
        else:
            current = 0
    return longest


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * (percentile / 100.0)
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    weight = rank - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * weight


def _bps_to_mbps(bytes_per_second: float) -> float:
    return (bytes_per_second * 8.0) / 1_000_000.0

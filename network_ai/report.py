from __future__ import annotations

import json
from html import escape
from pathlib import Path


def write_reports(
    analysis: dict[str, object],
    markdown_path: Path,
    html_path: Path,
    json_path: Path,
) -> dict[str, Path]:
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    markdown_path.write_text(build_markdown_report(analysis), encoding="utf-8")
    html_path.write_text(build_html_report(analysis), encoding="utf-8")
    json_path.write_text(json.dumps(analysis, indent=2, ensure_ascii=False), encoding="utf-8")

    return {"markdown": markdown_path, "html": html_path, "json": json_path}


def build_markdown_report(analysis: dict[str, object]) -> str:
    overview = analysis["overview"]
    patterns = analysis["patterns"]
    profile_labels = patterns.get("traffic_profile_labels", patterns["traffic_profile"])
    top_interfaces = analysis["top_interfaces"]
    spikes = analysis["spikes"]

    lines = [
        "# รายงานวิเคราะห์การใช้งานแบนด์วิดท์ด้วย AI",
        "",
        f"- วันที่สร้างรายงาน: `{analysis['generated_at']}`",
        f"- ไฟล์ข้อมูลต้นทาง: `{analysis['source_file']}`",
        "",
        "## ภาพรวม",
        "",
        "| รายการ | ค่า |",
        "| --- | --- |",
        f"| จำนวนตัวอย่าง | {overview['samples']} |",
        f"| ระยะเวลา | {overview['duration_seconds']} วินาที |",
        f"| ค่าเฉลี่ยการรับส่งข้อมูล | {overview['avg_total_mbps']:.2f} Mbps |",
        f"| ค่าสูงสุดของการรับส่งข้อมูล | {overview['peak_total_mbps']:.2f} Mbps |",
        f"| ค่าเปอร์เซ็นไทล์ 95 | {overview['p95_total_mbps']:.2f} Mbps |",
        f"| ปริมาณดาวน์โหลดรวม | {overview['total_download_mb']:.2f} MB |",
        f"| ปริมาณอัปโหลดรวม | {overview['total_upload_mb']:.2f} MB |",
        f"| สัดส่วนช่วงที่มีการใช้งาน | {overview['active_ratio'] * 100:.1f}% |",
        "",
        "## ข้อค้นพบจาก AI",
        "",
    ]
    lines.extend(f"- {insight}" for insight in analysis["insights"])

    lines.extend(
        [
            "",
            "## สรุปรูปแบบการใช้งาน",
            "",
            f"- โปรไฟล์ทราฟฟิก: `{', '.join(profile_labels)}`",
            f"- สัดส่วนดาวน์โหลดต่ออัปโหลด: `{patterns['download_upload_ratio']}`",
            f"- เกณฑ์จุดพุ่งสูง: `{patterns['spike_threshold_mbps']:.2f} Mbps`",
            f"- จำนวนจุดพุ่งสูง: `{patterns['spike_count']}`",
            f"- ช่วงใช้งานสูงต่อเนื่องยาวที่สุด: `{patterns['longest_high_run']}` sample",
            f"- ช่วงเงียบต่อเนื่องยาวที่สุด: `{patterns['longest_idle_run']}` sample",
            "",
            "## ข้อเสนอแนะ",
            "",
        ]
    )
    lines.extend(f"- {item}" for item in analysis["recommendations"])

    lines.extend(
        [
            "",
            "## อันดับการใช้งานของอะแดปเตอร์",
            "",
            "| อะแดปเตอร์ | สัดส่วน | ปริมาณทราฟฟิกรวม | เฉลี่ย | สูงสุด |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    for item in top_interfaces:
        lines.append(
            f"| {item['interface']} | {item['traffic_share_percent']:.2f}% | "
            f"{item['total_mb']:.2f} MB | {item['avg_mbps']:.2f} Mbps | {item['peak_mbps']:.2f} Mbps |"
        )

    lines.extend(["", "## จุดที่ทราฟฟิกพุ่งสูง", "", "| Sample | เวลา | การรับส่งข้อมูลรวม |", "| --- | --- | --- |"])
    if spikes:
        for spike in spikes:
            lines.append(
                f"| {spike['sample_index']} | {spike['timestamp']} | {spike['total_mbps']:.2f} Mbps |"
            )
    else:
        lines.append("| - | ไม่พบจุดพุ่งสูงที่เด่นชัด | - |")

    lines.extend(["", "## วิธีวิเคราะห์", ""])
    lines.extend(f"- {item}" for item in analysis["methodology"])
    return "\n".join(lines) + "\n"


def build_html_report(analysis: dict[str, object]) -> str:
    overview = analysis["overview"]
    patterns = analysis["patterns"]
    profile_labels = patterns.get("traffic_profile_labels", patterns["traffic_profile"])
    top_interfaces = analysis["top_interfaces"]
    chart = _build_chart(analysis["series"])

    insight_items = "".join(f"<li>{escape(item)}</li>" for item in analysis["insights"])
    recommendation_items = "".join(f"<li>{escape(item)}</li>" for item in analysis["recommendations"])
    interface_rows = "".join(
        "<tr>"
        f"<td>{escape(item['interface'])}</td>"
        f"<td>{item['traffic_share_percent']:.2f}%</td>"
        f"<td>{item['total_mb']:.2f} MB</td>"
        f"<td>{item['avg_mbps']:.2f} Mbps</td>"
        f"<td>{item['peak_mbps']:.2f} Mbps</td>"
        "</tr>"
        for item in top_interfaces
    )
    spike_rows = "".join(
        "<tr>"
        f"<td>{item['sample_index']}</td>"
        f"<td>{escape(item['timestamp'])}</td>"
        f"<td>{item['total_mbps']:.2f} Mbps</td>"
        "</tr>"
        for item in analysis["spikes"]
    )
    if not spike_rows:
        spike_rows = "<tr><td colspan='3'>No major spikes detected.</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>รายงานวิเคราะห์การใช้งานแบนด์วิดท์ด้วย AI</title>
  <style>
    :root {{
      --bg: #f4f7fb;
      --panel: #ffffff;
      --ink: #102033;
      --muted: #5b6b80;
      --line: #d7e0ec;
      --blue: #2166f3;
      --accent: #f97316;
      --shadow: 0 18px 50px rgba(16, 32, 51, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Leelawadee UI", "Noto Sans Thai", "Segoe UI", Tahoma, Geneva, Verdana, sans-serif;
      background:
        radial-gradient(circle at top right, rgba(33, 102, 243, 0.12), transparent 28%),
        linear-gradient(180deg, #eef4ff 0%, var(--bg) 30%, #f6f9fc 100%);
      color: var(--ink);
    }}
    .wrap {{ max-width: 1180px; margin: 0 auto; padding: 40px 24px 72px; }}
    .hero {{ display: grid; gap: 14px; margin-bottom: 28px; }}
    .hero h1 {{ margin: 0; font-size: clamp(2rem, 4vw, 3.2rem); line-height: 1.05; }}
    .hero p {{ margin: 0; color: var(--muted); max-width: 860px; font-size: 1.02rem; }}
    .meta {{ display: flex; flex-wrap: wrap; gap: 10px; color: var(--muted); font-size: 0.95rem; }}
    .meta span {{
      background: rgba(255, 255, 255, 0.9);
      border: 1px solid var(--line);
      border-radius: 999px;
      padding: 8px 14px;
      box-shadow: var(--shadow);
    }}
    .grid {{ display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); margin-bottom: 22px; }}
    .card {{
      background: var(--panel);
      border: 1px solid rgba(215, 224, 236, 0.9);
      border-radius: 22px;
      padding: 20px;
      box-shadow: var(--shadow);
    }}
    .metric-label {{ color: var(--muted); font-size: 0.92rem; }}
    .metric-value {{ margin-top: 8px; font-size: 1.9rem; font-weight: 700; }}
    .metric-note {{ margin-top: 8px; color: var(--muted); font-size: 0.9rem; }}
    .two-col {{ display: grid; gap: 18px; grid-template-columns: 1.3fr 0.9fr; margin-bottom: 22px; }}
    .section-title {{ display: flex; justify-content: space-between; align-items: baseline; gap: 12px; margin-bottom: 16px; }}
    .section-title h2 {{ margin: 0; font-size: 1.1rem; }}
    .section-title p {{ margin: 0; color: var(--muted); font-size: 0.92rem; }}
    ul {{ margin: 0; padding-left: 18px; }}
    li + li {{ margin-top: 8px; }}
    table {{ width: 100%; border-collapse: collapse; font-size: 0.95rem; }}
    th, td {{ text-align: left; padding: 12px 10px; border-bottom: 1px solid var(--line); }}
    th {{ color: var(--muted); font-weight: 600; font-size: 0.86rem; letter-spacing: 0.02em; text-transform: uppercase; }}
    .pill {{
      display: inline-flex;
      gap: 8px;
      margin: 6px 8px 0 0;
      padding: 8px 12px;
      border-radius: 999px;
      background: rgba(33, 102, 243, 0.08);
      color: var(--blue);
      font-size: 0.88rem;
      font-weight: 600;
    }}
    .chart-shell {{
      background: linear-gradient(180deg, rgba(33, 102, 243, 0.05), rgba(249, 115, 22, 0.03));
      border: 1px solid var(--line);
      border-radius: 18px;
      padding: 14px;
    }}
    .legend {{ display: flex; gap: 16px; margin-bottom: 10px; color: var(--muted); font-size: 0.9rem; }}
    .legend span::before {{
      content: "";
      display: inline-block;
      width: 14px;
      height: 14px;
      margin-right: 8px;
      border-radius: 999px;
      vertical-align: -2px;
    }}
    .legend .download::before {{ background: var(--blue); }}
    .legend .upload::before {{ background: var(--accent); }}
    .footer {{ margin-top: 18px; color: var(--muted); font-size: 0.9rem; }}
    @media (max-width: 900px) {{ .two-col {{ grid-template-columns: 1fr; }} }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="hero">
      <h1>รายงานวิเคราะห์การใช้งานแบนด์วิดท์ด้วย AI</h1>
      <p>รายงานนี้สรุปข้อมูลการดาวน์โหลดและอัปโหลด ตรวจจับรูปแบบการใช้งานเครือข่าย และแปลงข้อมูลดิบให้เป็นคำอธิบายที่เข้าใจง่ายสำหรับการนำเสนอในมินิโปรเจกต์</p>
      <div class="meta">
        <span>วันที่สร้างรายงาน: {escape(analysis['generated_at'])}</span>
        <span>แหล่งข้อมูล: {escape(analysis['source_file'])}</span>
        <span>โปรไฟล์การใช้งาน: {escape(', '.join(profile_labels))}</span>
      </div>
    </section>
    <section class="grid">
      <article class="card">
        <div class="metric-label">ค่าเฉลี่ยการรับส่งข้อมูล</div>
        <div class="metric-value">{overview['avg_total_mbps']:.2f} Mbps</div>
        <div class="metric-note">จาก {overview['samples']} sample ภายใน {overview['duration_seconds']} วินาที</div>
      </article>
      <article class="card">
        <div class="metric-label">ค่าสูงสุดของการรับส่งข้อมูล</div>
        <div class="metric-value">{overview['peak_total_mbps']:.2f} Mbps</div>
        <div class="metric-note">พบที่ sample {overview['peak_sample_index']}</div>
      </article>
      <article class="card">
        <div class="metric-label">ปริมาณดาวน์โหลดรวม</div>
        <div class="metric-value">{overview['total_download_mb']:.2f} MB</div>
        <div class="metric-note">อัปโหลดรวม: {overview['total_upload_mb']:.2f} MB</div>
      </article>
      <article class="card">
        <div class="metric-label">ระดับกิจกรรมของเครือข่าย</div>
        <div class="metric-value">{overview['active_ratio'] * 100:.0f}%</div>
        <div class="metric-note">สัดส่วน sample ที่สูงกว่าเกณฑ์ idle</div>
      </article>
    </section>
    <section class="two-col">
      <article class="card">
        <div class="section-title">
          <div>
            <h2>กราฟการรับส่งข้อมูลตามเวลา</h2>
            <p>แสดงความเร็วการดาวน์โหลดและอัปโหลดในหน่วย Mbps ของแต่ละช่วงเวลา</p>
          </div>
        </div>
        <div class="chart-shell">
          <div class="legend">
            <span class="download">ดาวน์โหลด</span>
            <span class="upload">อัปโหลด</span>
          </div>
          {chart}
        </div>
        <div class="footer">
          ค่า P95: {overview['p95_total_mbps']:.2f} Mbps และเกณฑ์จุดพุ่งสูง: {patterns['spike_threshold_mbps']:.2f} Mbps
        </div>
      </article>
      <article class="card">
        <div class="section-title">
          <div>
            <h2>สรุปรูปแบบการใช้งาน</h2>
            <p>ป้ายสรุปที่ได้จากการตรวจจับความผิดปกติทางสถิติแบบ Local</p>
          </div>
        </div>
        <div>{"".join(f"<span class='pill'>{escape(item)}</span>" for item in profile_labels)}</div>
        <table style="margin-top: 16px;">
          <tbody>
            <tr><th>สัดส่วนดาวน์โหลดต่ออัปโหลด</th><td>{patterns['download_upload_ratio']:.2f}x</td></tr>
            <tr><th>จำนวนจุดพุ่งสูง</th><td>{patterns['spike_count']}</td></tr>
            <tr><th>ช่วงใช้งานสูงต่อเนื่องยาวที่สุด</th><td>{patterns['longest_high_run']} sample</td></tr>
            <tr><th>ช่วงเงียบต่อเนื่องยาวที่สุด</th><td>{patterns['longest_idle_run']} sample</td></tr>
            <tr><th>คะแนนความผันผวน</th><td>{patterns['coefficient_of_variation']:.2f}</td></tr>
          </tbody>
        </table>
      </article>
    </section>
    <section class="two-col">
      <article class="card">
        <div class="section-title">
          <div>
            <h2>ข้อค้นพบจาก AI</h2>
            <p>สรุปผลเชิงวิเคราะห์ที่สร้างจากข้อมูลที่ตรวจวัดได้จริง</p>
          </div>
        </div>
        <ul>{insight_items}</ul>
      </article>
      <article class="card">
        <div class="section-title">
          <div>
            <h2>ข้อเสนอแนะ</h2>
            <p>แนวทางปรับปรุงหรือจุดที่ควรตรวจสอบเพิ่มเติมจากผลการวิเคราะห์</p>
          </div>
        </div>
        <ul>{recommendation_items}</ul>
      </article>
    </section>
    <section class="two-col">
      <article class="card">
        <div class="section-title">
          <div>
            <h2>อันดับการใช้งานของอะแดปเตอร์</h2>
            <p>แสดงว่าอะแดปเตอร์ใดรับภาระทราฟฟิกมากที่สุดในช่วงที่เก็บข้อมูล</p>
          </div>
        </div>
        <table>
          <thead>
            <tr><th>อะแดปเตอร์</th><th>สัดส่วน</th><th>รวม</th><th>เฉลี่ย</th><th>สูงสุด</th></tr>
          </thead>
          <tbody>{interface_rows}</tbody>
        </table>
      </article>
      <article class="card">
        <div class="section-title">
          <div>
            <h2>จุดที่ทราฟฟิกพุ่งสูง</h2>
            <p>ช่วงเวลาที่การรับส่งข้อมูลสูงเกินเกณฑ์ที่ระบบกำหนด</p>
          </div>
        </div>
        <table>
          <thead>
            <tr><th>Sample</th><th>เวลา</th><th>รวม</th></tr>
          </thead>
          <tbody>{spike_rows}</tbody>
        </table>
      </article>
    </section>
  </div>
</body>
</html>
"""


def _build_chart(series: list[dict[str, object]]) -> str:
    width = 860
    height = 280
    padding_x = 28
    padding_y = 20
    plot_width = width - (padding_x * 2)
    plot_height = height - (padding_y * 2)

    if not series:
        return f"<svg viewBox='0 0 {width} {height}'><text x='32' y='40'>ไม่มีข้อมูล</text></svg>"

    download_values = [float(point["download_mbps"]) for point in series]
    upload_values = [float(point["upload_mbps"]) for point in series]
    maximum = max(download_values + upload_values + [1.0])

    def polyline(values: list[float]) -> str:
        coordinates: list[str] = []
        count = len(values)
        for index, value in enumerate(values):
            x = padding_x + (index * plot_width / max(count - 1, 1))
            y = padding_y + plot_height - ((value / maximum) * plot_height)
            coordinates.append(f"{x:.1f},{y:.1f}")
        return " ".join(coordinates)

    grid_lines = []
    for step in range(5):
        y = padding_y + (plot_height * step / 4)
        grid_lines.append(
            f"<line x1='{padding_x}' y1='{y:.1f}' x2='{width - padding_x}' y2='{y:.1f}' stroke='#d7e0ec' stroke-dasharray='4 6' />"
        )
    labels = []
    for step in range(5):
        value = maximum * (1 - step / 4)
        y = padding_y + (plot_height * step / 4)
        labels.append(f"<text x='0' y='{y + 4:.1f}' fill='#5b6b80' font-size='11'>{value:.1f}</text>")

    return (
        f"<svg viewBox='0 0 {width} {height}' role='img' aria-label='กราฟแบนด์วิดท์'>"
        + "".join(grid_lines)
        + "".join(labels)
        + f"<polyline fill='none' stroke='#2166f3' stroke-width='4' stroke-linecap='round' stroke-linejoin='round' points='{polyline(download_values)}' />"
        + f"<polyline fill='none' stroke='#f97316' stroke-width='4' stroke-linecap='round' stroke-linejoin='round' points='{polyline(upload_values)}' />"
        + "</svg>"
    )

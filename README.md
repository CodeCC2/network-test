# Bandwidth Monitor + AI Analysis

โปรเจกต์นี้เป็นมินิโปรเจกต์รายวิชาเครือข่ายที่รวม 3 ส่วนเข้าด้วยกัน:

- `Network`: เก็บข้อมูลการใช้งานแบนด์วิดท์จริงจากเครื่อง
- `Python`: ประมวลผลและสร้างรายงานอัตโนมัติ
- `AI`: วิเคราะห์รูปแบบการใช้งานด้วย anomaly detection แบบ local และสรุปผลเป็นภาษาคน

จุดเด่นคือไม่ต้องพึ่ง API ภายนอก จึงเดโมได้แน่นอนแม้ไม่มี API key

## ความสามารถหลัก

- เก็บค่า `download/upload` bandwidth เป็นช่วงเวลา
- รองรับการเก็บข้อมูลจริงจาก Windows ด้วย `typeperf` หรือ fallback เป็น `netstat`
- วิเคราะห์พฤติกรรม เช่น `download-heavy`, `upload-heavy`, `bursty`, `steady-high-load`
- สรุป insight และคำแนะนำอัตโนมัติ
- สร้างรายงานทั้งแบบ `Markdown`, `HTML`, `JSON`
- มีโหมด `simulate` สำหรับทำเดโมโดยไม่ต้องรอทราฟฟิกจริง

## โครงสร้างไฟล์

```text
main.py
network_ai/
  collector.py
  analyzer.py
  report.py
  simulator.py
data/
reports/
REPORT_TEMPLATE_TH.md
VIDEO_SCRIPT_TH.md
```

## วิธีใช้งาน

เปิด GUI แบบคลิกใช้งาน:

```powershell
.\run_project.cmd
```

หรือ

```powershell
.\run_project.cmd gui
```

สร้างข้อมูลตัวอย่างสำหรับเดโม:

```powershell
.\run_project.cmd simulate --samples 48 --interval 5
```

เก็บข้อมูลจริงจากเครื่อง:

```powershell
.\run_project.cmd monitor --samples 30 --interval 2
```

วิเคราะห์ไฟล์ CSV ที่มีอยู่แล้ว:

```powershell
.\run_project.cmd analyze --input data/latest_capture.csv
```

## ไฟล์ผลลัพธ์

- `data/latest_capture.csv` หรือ `data/demo_capture.csv`
- `reports/latest_report.md`
- `reports/latest_report.html`
- `reports/latest_analysis.json`

## GUI ทำอะไรได้บ้าง

- Quick Demo: สร้างข้อมูลตัวอย่างและรายงานในคลิกเดียว
- Live Monitor: เก็บ bandwidth จริงจากเครื่องแล้ววิเคราะห์ทันที
- Analyze CSV: เลือกไฟล์ CSV ที่เคยเก็บไว้แล้วสร้างรายงานใหม่
- Open HTML Report: เปิดรายงานสำหรับใช้พรีเซนต์งาน
- ล้าง Cache: ลบไฟล์ CSV/HTML/MD/JSON ที่โปรแกรมสร้างเองจากการรันครั้งก่อน เพื่อลดไฟล์สะสม

ถ้าต้องการเรียก Python ตรง ๆ ก็ใช้ได้เช่นกัน:

```powershell
C:\Users\CodePAN\AppData\Local\Programs\Python\Python312\python.exe main.py simulate
```

## ส่วน AI ที่ใช้ในงาน

โปรเจกต์นี้ใช้ AI ในรูปแบบ `lightweight local intelligence`

- ใช้ค่าเฉลี่ยและส่วนเบี่ยงเบนมาตรฐานหา anomaly
- ใช้ percentile หา threshold สำหรับ traffic spike
- ใช้ run-length analysis หา heavy usage ต่อเนื่อง
- แปลค่าทางสถิติออกมาเป็น insight และ recommendation

ประโยคสั้น ๆ ที่ใช้พูดในรายงานได้:

> โปรแกรมนี้ทำหน้าที่ monitor การใช้งาน bandwidth ของเครื่อง จากนั้นใช้ AI แบบ local วิเคราะห์รูปแบบการใช้งาน เช่น การใช้งานหนักแบบต่อเนื่อง การเกิด traffic spike และสัดส่วน download/upload แล้วสร้างรายงานสรุปโดยอัตโนมัติ

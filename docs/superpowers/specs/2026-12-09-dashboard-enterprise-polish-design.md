# แผนแก้ไข: ทำให้ Dashboard ดูเป็น Enterprise

วันที่ 2026-12-09
สถานะ: รออนุมัติก่อนลงมือ
ขอบเขต: UI/UX/Layout/Design ของ dashboard ที่ `/dashboard/` รวมถึงบั๊กข้อมูลที่ทำให้หน้าจอดูไม่น่าเชื่อถือ

---

## 1. สิ่งที่พบ (มีหลักฐานจากของจริง)

ก่อนออกแบบ ผมเปิด dashboard ที่รันอยู่แล้วตรวจโค้ดจริง พบว่าอาการ "ยังไม่ enterprise"
แบ่งเป็นสองกลุ่มที่ไม่เหมือนกัน

### 1.1 บั๊กข้อมูลที่ทำให้หน้าจอดูมือสมัครเล่น

| # | อาการที่เห็นบนจอ | ต้นเหตุในโค้ด | หลักฐาน |
|---|---|---|---|
| B1 | `/api/v1/devices` ขึ้น REJECTION 62.5% และ `/rotate` ขึ้น 100% | `is_slo_path()` ใน `telemetry.py` เป็น **denylist** (`/health`, `/api/v1/telemetry`, `/docs`...) ทำให้ `/api/v1/devices` ถูกนับเป็น path ของ OCR | grep ยืนยัน: `return not any(path.startswith(prefix) ...)` |
| B2 | ตัวเลข KPI เป็น `↗ 11677.9% vs prev` และ `↗ 1300.0%` | `Delta` ใน `kpi-strip.tsx` กันเฉพาะ `previous === 0` แล้วหารตรง ๆ ไม่มีเพดาน | อ่านโค้ด: `const change = (current - previous) / previous` |
| B3 | Endpoint table มีแถวเพิ่มไม่จำกัด | path จริงเก็บ id ของ device ลงไปด้วย | query DB: `/api/v1/devices/4b9e0391992848bd`, `/api/v1/devices/4b9e0391992848bd/rotate` |
| B4 | KPI p95 ผสม latency ของ `/health` (1 ms) เข้ากับของ OCR (700 ms) | `summary.latency_ms` คำนวณจากทุก path | อ่านโค้ด `summary()` |
| B5 | แกน Y ของกราฟ latency แสดง `000` แทน `1000` | `YAxis width={44}` แคบเกินไปสำหรับเลข 4 หลัก | เห็นในภาพหน้าจอ |

B1 กับ B2 คือสิ่งที่ทำให้ดู "ไม่น่าเชื่อถือ" มากที่สุด และแก้ถูก ๆ ไม่กี่บรรทัด

### 1.2 งานดีไซน์จริง

| # | อาการ | หลักฐาน |
|---|---|---|
| D1 | เนื้อหาไม่เต็ม viewport หน้า Test/Devices เหลือที่ว่างครึ่งจอ | `main` เป็น `flex-1 space-y-2 p-3` ไม่มีการบังคับความสูงขั้นต่ำ/ให้ card ยืด |
| D2 | ลำดับชั้นตัวอักษรแบน ไม่มีสเกล | นับได้ **105 จุด** ที่ใส่ขนาดตรง ๆ: 10px ×13, 11px ×59, 12px ×28, 13px ×5 และ**ไม่มี token `--text-*` ใน CSS เลย** |
| D3 | Sidebar มีช่องว่างใหญ่ใต้เมนู และ brand block อ่อน | `nav` เป็น `flex-1` แต่ footer มีแค่ปุ่ม collapse ไม่มีข้อมูลอะไร |
| D4 | ไม่มี page title — topbar มีแต่ breadcrumb | อ่าน `layout.tsx` |
| D5 | Brush ของกราฟดูเหมือนแถบเทาว่างเปล่า | เห็นในภาพหน้าจอ |
| D6 | ตัวเลขในตารางชิดซ้าย ไม่ตรงคอลัมน์ | `endpoints-table.tsx` ใช้ `text-left` ทุกคอลัมน์ |

---

## 2. เป้าหมายและเกณฑ์สำเร็จ

**เป้าหมาย**
1. ตัวเลขทุกตัวบนจอต้องอธิบายได้และไม่หลอกตา
2. หน้าจอต้องดูเป็นเครื่องมือปฏิบัติงานจริง ไม่ใช่ demo

**เกณฑ์สำเร็จ (วัดได้)**
1. ไม่มีตัวเลข KPI เกิน ±999% และไม่มี `no baseline` ที่ขัดกับกฎ
2. ไม่มี path ที่ไม่ใช่ OCR ถูกนับเป็น "reading rejection"
3. จำนวนแถวใน Endpoint Performance ไม่โตตามจำนวน device
4. หน้าที่มีข้อมูลน้อยยังเต็มความสูงหน้าจอ (วัดที่ 1600×1000 และ 1280×800)
5. เหลือขนาดตัวอักษรตรง ๆ ใน component ไม่เกิน 10 จุด (ที่เหลือใช้ token)
6. ตัวเลขทุกคอลัมน์ในตารางชิดขวา
7. `pnpm typecheck` ผ่าน, build ผ่าน, test suite ผ่านทั้งหมด + test ใหม่ของ B1/B3

---

## 3. แนวทางที่พิจารณา

### ทางเลือก 1 — แก้ที่ต้นเหตุ (แนะนำ)
แก้บั๊ก B1–B5 ให้ถูกก่อน แล้วปรับเฉพาะที่ทำให้ดูไม่เป็นมืออาชีพ: page header, สเกลตัวอักษร,
การยืดเต็มจอ, sidebar active state, brush, จัดตัวเลขชิดขวา
**ไม่รื้อพาเลตต์และโครงสร้าง component เดิม**
ข้อดี: ได้ผลชัดด้วยงานน้อย ความเสี่ยงต่ำ และไม่ทำให้ของที่ทดสอบแล้วพัง
ข้อเสีย: ยังไม่ใช่ "ดีไซน์ใหม่" — คนที่อยากได้หน้าตาใหม่จะยังรู้ว่าเป็นตัวเดิม

### ทางเลือก 2 — Restyle ลึก
เพิ่ม density toggle (compact/comfortable), ธีมกราฟแบบกำหนดเอง, ชุดไอคอนใหม่,
สลับเป็น dark-first, ทำตารางแบบ sticky header + column pinning
ข้อดี: ใกล้ผลิตภัณฑ์เชิงพาณิชย์ที่สุด
ข้อเสีย: งานราว 2 เท่า และเสี่ยงทำ regression ในส่วนที่ใช้งานได้แล้ว

### ทางเลือก 3 — แก้แค่ตัวเลข
ทำเฉพาะ B1–B5 ไม่แตะดีไซน์เลย
ข้อดี: เร็วมาก (ครึ่งวัน) ตัวเลขเชื่อถือได้ทันที
ข้อเสีย: หน้าตายังเป็นเดิม คำตอบไม่ตรงกับที่ขอว่า "make it look enterprise"

**ข้อเสนอ: ทางเลือก 1** เหตุผลคือ B1/B2 เป็นต้นเหตุของความ "ไม่น่าเชื่อถือ" ที่ใหญ่กว่าสไตล์
และในบรรดางานดีไซน์ที่เหลือ มีไม่กี่จุดที่ให้ผลตอบแทนสูง (page header, สเกลตัวอักษร,
การยืดเต็มจอ, จัดตัวเลขชิดขวา) ส่วนที่เหลือเป็นการขัดเงาที่ไม่คุ้มความเสี่ยง

---

## 4. รายละเอียดงาน

### กลุ่ม A — ความน่าเชื่อถือของข้อมูล (backend, ต้องทำก่อน)

**A1. เปลี่ยน `is_slo_path` เป็น allowlist**
ไฟล์: `src/water_meter_ocr/telemetry.py`
```
เดิม: return not any(path.startswith(p) for p in _NON_SLO_PATH_PREFIXES)
ใหม่: return path.startswith("/api/v1/ocr")
```
ผล: `rejection_rate`, `ocr_requests`, SLO availability และ `device_stats()` นับเฉพาะ OCR
path ที่ไม่ใช่ OCR จะไม่ถูกนับเป็นการปฏิเสธภาพอีก
ต้องแก้ test: `test_health_and_telemetry_paths_are_excluded_from_slo` → เพิ่มกรณี `/api/v1/devices`
เพิ่ม test ใหม่: device route ต้องไม่ทำให้ `rejection_rate` เปลี่ยน

**A2. Normalize route เป็น template**
ไฟล์: `telemetry.py`, `api_fastapi.py`
เพิ่ม `route_template(path)` ที่แทน segment ที่เป็น hex id ด้วย `{id}`
เพิ่มคอลัมน์ `path_template` (late column + migration แบบเดียวกับ device_id)
`endpoints()` จัดกลุ่มด้วย `path_template`; `traces(path=...)` กรองด้วย template
ผล: `/api/v1/devices/4b9e.../rotate` รวมเป็น `/api/v1/devices/{id}/rotate` แถวไม่โตตามจำนวน device
ความเสี่ยง: ต้อง migrate DB เดิม — มี pattern อยู่แล้วจากรอบก่อน (ALTER TABLE + index หลัง ALTER)

**A3. ให้ latency ของ dashboard เป็น OCR scope**
ไฟล์: `telemetry.py`, `kpi-strip.tsx`, `traffic-chart.tsx`
`series()` คำนวณ p50/p95 จากแถวที่เป็น OCR path เท่านั้น (ส่วน `requests`/`errors` ยังนับทุก traffic)
KPI ใช้ `ocr_latency_ms` และเปลี่ยนป้ายเป็น "OCR p95 latency"
กราฟเปลี่ยนชื่อเป็น "OCR latency" และระบุว่า traffic เป็น all-traffic
ผล: ตัวเลขไม่ถูกเจือจางด้วย `/health` 1 ms และกราฟตรงกับ KPI

### กลุ่ม B — กฎการแสดงตัวเลข (frontend)

**B1. เขียน `Delta` ใหม่ตามกฎเดียวใช้ทั้ง 5 การ์ด**
ไฟล์ใหม่: `dashboard/src/lib/metrics.ts`
| สถานการณ์ | แสดง |
|---|---|
| ไม่มีข้อมูลช่วงก่อน | `—` (สีจาง) |
| ก่อน=0, ปัจจุบัน=0 | `flat` |
| ก่อน=0, ปัจจุบัน>0 | `+N new` (ไม่คิด %) |
| ก่อน<10 (หน่วยนับ) | ผลต่างสัมบูรณ์ `+3` / `−1` |
| อื่น ๆ | % แต่ตัดที่ ±999% และเติม `>` ถ้าเกิน |
ทุกกรณีมี `title` แสดงค่าก่อนหน้าเป็นตัวเลขจริง เพื่อให้ตรวจย้อนได้

**B2. แกน Y ของกราฟ**
`tickFormatter` แบบย่อ (1k, 1.5k) และขยาย `width` เป็น 52

### กลุ่ม C — โครงหน้าจอ

**C1. ให้เต็ม viewport**
`App.tsx`: `main` → `flex min-h-0 flex-1 flex-col gap-2 overflow-auto p-3`
Overview: ให้ตาราง Endpoint Performance เป็นตัวยืด (`flex-1`) และ scroll ภายใน
Test / Devices: ให้ card หลักยืดเต็มความสูงที่เหลือ

**C2. Page header ต่อ view**
ไฟล์ใหม่: `dashboard/src/components/page-header.tsx`
แสดง ชื่อหน้า (15px semibold) + คำอธิบายบรรทัดเดียว (12px muted) + พื้นที่ action ด้านขวา
ใช้ทั้ง 5 view โดย Overview ใส่ "last synced / range" เป็น action

**C3. Sidebar**
- active item: แถบ accent ซ้าย 2px + พื้นหลัง `secondary`
- footer: แทนที่ช่องว่างด้วย env badge + เวอร์ชัน + ปุ่ม collapse
- ลด `space-y-4` เป็น `space-y-3` และเพิ่มระยะหัวข้อกลุ่มให้สม่ำเสมอ

### กลุ่ม D — สเกลตัวอักษรและความสม่ำเสมอ

**D1. เพิ่ม token ใน `index.css`**
```
--text-2xs: 0.6875rem   (11)  ป้าย/ตารางหัว
--text-xs:  0.75rem     (12)  เนื้อหา
--text-sm:  0.8125rem   (13)  เนื้อหาหลัก
--text-metric: 1.5rem   (24)  ตัวเลข KPI
```
พร้อม utility `.label` (11px uppercase tracking), `.body` (12px), `.metric` (24px semibold + tabular)

**D2. แทนที่ขนาดตรง ๆ 105 จุด** ให้เหลือไม่เกิน 10 จุด (ที่ยังต้องใช้เฉพาะกิจ)

**D3. จัดตัวเลขชิดขวา** ในทุกคอลัมน์ตัวเลขของ `endpoints-table` และ `traces-view`
และเว้น padding ขวาคงที่เพื่อให้หลักตรงกัน (tabular-nums มีอยู่แล้ว)

### กลุ่ม E — ขัดเงา component

1. `traffic-chart`: ปรับ `Brush` (ไม่มี fill เทา, traveller บาง, เส้นขอบ hairline) และเพิ่มปุ่ม
   "Reset zoom" เมื่ออยู่ในสภาวะ brush
2. `status-breakdown`: แถบให้สูงขึ้นเป็น 3px, จัดเปอร์เซ็นต์เป็นคอลัมน์ขวา, เพิ่มหัวตาราง
3. `endpoints-table`: เพิ่ม filter chip `All | OCR | Admin` และแสดงจำนวนแถว
4. `recent-issues`: เวลาแบบ relative ("2m ago") เมื่อน้อยกว่า 1 ชั่วโมง
5. `skeleton`: ปรับความสูงให้ตรงกับความหนาแน่นใหม่
6. ตรวจ focus ring ให้เห็นชัดทุกInteractive element

---

## 5. ลำดับงานและประมาณการ

หน่วย: ครึ่งวัน

| ลำดับ | งาน | ประมาณ |
|---|---|---|
| 1 | A1 + test | 0.5 |
| 2 | A2 (migration + test) | 1 |
| 3 | A3 | 0.5 |
| 4 | B1 + B2 | 0.5 |
| 5 | C1 (ยืดเต็มจอ) | 0.5 |
| 6 | C2 + C3 (header + sidebar) | 1 |
| 7 | D1 + D2 (สเกล) | 1 |
| 8 | D3 + E1–E6 | 1.5 |
| 9 | ตรวจรับ: typecheck/build/test + ถ่ายภาพ 2 ขนาด × 5 view | 1 |
| **รวม** | | **7.5** |

ทางเลือก 2 (restyle ลึก) ประมาณ 15 ครึ่งวัน; ทางเลือก 3 ประมาณ 1 ครึ่งวัน

---

## 6. นอกขอบเขต

1. Alerts & SLOs และ Audit Logs — ยังคงแสดงเป็น disabled ตามเดิม
2. เปลี่ยนพาเลตต์หรือสลับเป็น dark-first
3. เพิ่ม dependency ใหม่ (เช่น chart library อื่น)
4. Responsive สำหรับมือถือ — ตรวจแค่ 1280 และ 1600 wide
5. การเปลี่ยนโครง API เดิม ยกเว้นฟิลด์ที่เพิ่มเพื่อการนี้โดยเฉพาะ

---

## 7. ความเสี่ยง

| ความเสี่ยง | มาตรการ |
|---|---|
| A1 เปลี่ยนความหมายของตัวเลขย้อนหลัง ข้อมูลเก่าใน DB จะถูกตีความใหม่ | ระบุใน README ว่าตัวเลขก่อน/หลังการแก้ไม่เทียบกันตรง ๆ |
| A2 migration ทำ DB เดิมพัง | ใช้แพตเทิร์นเดิมที่ผ่านมาแล้ว (ALTER ก่อนสร้าง index) + test ที่สร้าง DB สเกลเก่าแล้วเปิดซ้ำ |
| D2 แก้ 105 จุดแล้วพลาดบางจุดจนหน้าจอเพี้ยน | ทำเป็น mechanical replacement แล้วตรวจด้วยภาพหน้าจอทุก view ก่อน commit |
| การยืดเต็มจอทำให้กราฟบีบตัวจนอ่านยาก | กำหนด `min-h` ให้กราฟแต่ละตัว และตรวจที่ 1280×800 |
| ข้อมูลเก่าใน DB มี path ที่ยังไม่ normalize | `path_template` เติมย้อนหลังได้ด้วย UPDATE ครั้งเดียวตอน migrate |

---

## 8. เกณฑ์ตรวจรับ

1. `pnpm typecheck` และ `pnpm build` ผ่าน
2. test suite ผ่านทั้งหมด รวม test ใหม่: is_slo_path, route_template, delta rules
3. ภาพหน้าจอ 5 view × 2 ขนาด (1280×800, 1600×1000) ตรวจด้วยตาแล้วไม่มี:
   ที่ว่างครึ่งจอ, ตัวเลขเกิน ±999%, rejection บน path ที่ไม่ใช่ OCR, เลขแกน Y ขาดหาย
4. ตรวจ DB: จำนวนแถวของ `/api/v1/devices/{id}` รวมเป็น `/api/v1/devices/{id}` แถวเดียว
5. อัปเดต README: กฎการนับตัวเลข, ความหมายของ SLO scope, และ route normalization

---

## 9. สิ่งที่ต้องตัดสินใจก่อนเริ่ม

1. ยืนยันทางเลือกที่ 1 (แก้ที่ต้นเหตุ) หรือจะไปทางเลือก 2 (restyle ลึก)
2. ต้องการ density toggle หรือไม่ (อยู่ในทางเลือก 2 เท่านั้น)
3. ยืนยันว่าเปลี่ยนตัวเลข latency ให้เป็น OCR scope ได้ (ตัวเลขจะเปลี่ยนจากที่เห็นตอนนี้)
4. ยืนยันให้เพิ่มคอลัมน์ `path_template` และ migrate DB เดิมในเครื่อง
# แผนงาน: Observability Dashboard สำหรับ Water Meter OCR API

วันที่จัดทำ 2026-12-09
สถานะ: รออนุมัติก่อนลงมือ
ขอบเขตเอกสาร: แผนงานและประมาณการ ไม่ใช่โค้ด

---

## 1. ปัญหาที่ต้องแก้ก่อน

สเปกที่ได้รับออกแบบมาสำหรับระบบ Observability ที่มีข้อมูลอยู่แล้ว แต่ API ในโครงงานนี้
ยังไม่มีข้อมูลเหล่านั้นเลย ปัจจุบันมีเพียง 3 เส้นทาง คือ `GET /health`,
`POST /api/v1/ocr/water-meter` และ `POST /api/v1/ocr/water-meter/base64`

ตารางต่อไปนี้เทียบสิ่งที่สเปกต้องการกับสิ่งที่ระบบทำได้จริงในวันนี้

| ฟีเจอร์ในสเปก | สถานะข้อมูลจริง | สิ่งที่ต้องสร้างเพิ่ม |
|---|---|---|
| KPI: Total RPS, Error Rate, p95 | ไม่มี | Middleware เก็บ latency และ status |
| Status Code Breakdown 2xx/4xx/5xx | ไม่มี | Middleware เก็บ status |
| Endpoint Performance Table | ไม่มี | ตารางสรุปต่อ endpoint |
| Recent Traces + Waterfall | ไม่มี Trace ID | สร้าง Trace ID และเก็บช่วงเวลาแต่ละ stage |
| Error Budget / SLO | ไม่มีนิยาม SLO | ต้องกำหนด SLO ก่อน |
| Active Alerts / Incidents | ไม่มีกลไกแจ้งเตือน | ต้องมีกฎและการประเมินผล |
| API Keys / Tenants | ไม่มีระบบยืนยันตัวตน | ต้องมี auth และตาราง tenant |
| Audit Logs | ไม่มี | ต้องมีบันทึกการกระทำของผู้ใช้ |

ข้อสรุป: **13 จาก 16 ฟีเจอร์ไม่มีข้อมูลรองรับ** การสร้าง UI ก่อนจะได้หน้าจอที่สวย
แต่ทุกตัวเลขเป็นข้อมูลสมมติ ซึ่งขัดกับข้อกำหนดที่ตกลงกันว่าต้องใช้ข้อมูลจริง

---

## 2. สถาปัตยกรรม telemetry ที่เสนอ

ลำดับการไหลของข้อมูลมีสามช่วง คือ เก็บ เขียน และสรุป

### 2.1 ช่วงเก็บ (Instrumentation)

Middleware ของ FastAPI ทำหน้าที่สี่อย่าง

1. สร้าง `trace_id` แบบ UUID4 ต่อหนึ่ง request และใส่กลับใน header `X-Trace-Id`
2. เก็บเวลารวมของ request ด้วย `time.perf_counter()`
3. อ่านข้อมูลภายในของ pipeline ผ่าน `contextvars.ContextVar` ที่เก็บ dict ต่อ request
   โดย pipeline เติม `stage1_ms`, `stage2_ms`, `rotation_angle`, `rotation_method`,
   `success`, `error_code` ลงไป
4. เขียนบันทึกลงฐานข้อมูล

เหตุผลที่ใช้ `ContextVar` ไม่ใช่การส่ง request object เข้าไปใน pipeline คือเพื่อไม่ให้ชั้น
pipeline ผูกกับ FastAPI และยังคงทำงานได้เมื่อเรียกผ่าน Flask หรือเรียกตรงในเทสต์
ทั้งนี้ `asyncio.to_thread` สืบทอด context ไปยัง thread ลูกโดยอัตโนมัติ จึงยังได้ค่าที่ถูกต้อง

ต้องแก้เพิ่มในชั้น pipeline เล็กน้อย ปัจจุบัน `latency_ms` ถูกคำนวณเฉพาะกรณีสำเร็จ
และไม่ได้แยกเวลาแต่ละ stage จึงต้องเพิ่มการวัดเวลาของ Stage 1, Stage 2 และ rotation แยกกัน
เพื่อให้ waterfall ในหน้า Trace มีข้อมูลจริง

### 2.2 ช่วงเขียน (Storage)

ใช้ SQLite ผ่าน `sqlite3` จาก standard library ไม่ต้องเพิ่ม dependency ใหม่

ตาราง `request_log` มีคอลัมน์สำคัญดังนี้ `id`, `ts` (epoch ms), `trace_id`, `method`,
`path`, `status`, `latency_ms`, `stage1_ms`, `stage2_ms`, `rotation_angle`,
`rotation_method`, `success`, `error_code`, `env`, `client_hash`

ดัชนีที่ต้องมีคือ `idx_ts` และ `idx_path_ts` เพราะทุก query กรองด้วยช่วงเวลา

แนวปฏิบัติที่กำหนดไว้

1. เปิด WAL mode เพื่อให้อ่านและเขียนพร้อมกันได้
2. เขียนแบบ synchronous ในการทดลองแรก เพราะ insert ครั้งละไม่กี่ไมโครวินาที
   หากวัดแล้วมีผลต่อ latency ค่อยย้ายไปคิว background
3. จำกัดอายุข้อมูล 7 วันด้วยงานลบเป็นรอบ ไม่ให้ไฟล์โตไม่มีที่สิ้นสุด
4. ไม่เก็บ payload ของภาพหรือ base64 ใด ๆ เก็บเฉพาะ metadata เพื่อไม่ให้ฐานข้อมูลบวม
   และไม่เก็บข้อมูลส่วนบุคคล

### 2.3 ช่วงสรุป (Query API)

เพิ่มเส้นทางอ่านอย่างเดียวห้าเส้นทาง

| เส้นทาง | ให้ข้อมูล |
|---|---|
| `GET /api/v1/telemetry/summary?range=1h` | จำนวน request, RPS, error rate, p50/p95/p99, สัดส่วน 2xx/4xx/5xx, error budget คงเหลือ |
| `GET /api/v1/telemetry/series?range=1h&step=1m` | อนุกรมเวลาต่อ bucket สำหรับกราฟ |
| `GET /api/v1/telemetry/endpoints?range=1h` | ตารางสรุปต่อ endpoint เรียงตาม error rate หรือ p95 |
| `GET /api/v1/telemetry/traces?range&status&path&limit` | รายการ trace แบบแบ่งหน้าและกรองได้ |
| `GET /api/v1/telemetry/traces/{trace_id}` | รายละเอียด trace เดียว พร้อมเวลาแต่ละ stage สำหรับ waterfall |

หลักการคำนวณ

1. **Percentile คำนวณใน Python ไม่ใช่ SQL** ดึงค่าที่อยู่ในช่วงเวลามาแล้วเรียงลำดับ
   วิธีนี้ถูกต้องกว่าและอ่านง่ายกว่าการพยายามทำ percentile ใน SQL
2. **Bucket อนุกรมเวลา** ใช้การหารจำนวนเต็มของ epoch second เพื่อไม่ให้ขอบ bucket เลื่อน
3. **กรองด้วยดัชนี ts เสมอ** ทุก query ต้องมีช่วงเวลา ไม่มี query ที่สแกนทั้งตาราง

---

## 3. นิยาม SLO ที่ต้องตัดสินใจ

"Error Budget" และ "SLA Met" คำนวณไม่ได้ถ้าไม่กำหนด SLO ก่อน ข้อเสนอคือกำหนดสองตัว

1. **Availability SLO** ร้อยละ 99 ของ request ต้องตอบกลับสถานะ 2xx ในหน้าต่าง 24 ชั่วโมง
2. **Latency SLO** p95 ของ request ที่สำเร็จต้องต่ำกว่า 2000 มิลลิวินาที

เหตุผลที่เลือก 2000 ms คือค่าที่วัดได้จริงบน CPU อยู่ที่ประมาณ 214 ms สำหรับ Stage 2
และประมาณ 1000 ms สำหรับ full pipeline บน CPU แต่บน T4 วัดได้ 105 ms การตั้งเพดานที่
2000 ms จึงเป็นเพดานที่หลวมพอสำหรับเครื่องพัฒนา และยังจับสภาวะถดถอยได้

ทั้งสองค่านี้เป็นข้อเสนอ ไม่ใช่ข้อเท็จจริงจากงานวิจัย ต้องให้เจ้าของโครงงานยืนยัน

ข้อควรระวังทางวิชาการ: ค่า error rate จาก `/health` ไม่ควรนับรวมใน availability SLO
ของงาน OCR เพราะ health check คือการวัดว่าระบบยังมีชีวิต ไม่ใช่คุณภาพการอ่านค่า
จึงต้องแยก path ที่นับและไม่นับอย่างชัดเจน

---

## 4. ทางเลือกของ Frontend

สเปกกำหนดให้ใช้ Shadcn UI, TanStack Table, Recharts และ cmdk ซึ่งทั้งหมดเป็นระบบนิเวศ
ของ React ส่วนโครงงานปัจจุบันเป็น Python ล้วนและเปิดด้วย `run.bat`

### ทางเลือก A: React + Vite + Tailwind + shadcn/ui (ตรงตามสเปก)

สร้างแอปแยกใน `dashboard/` แล้ว build เป็นไฟล์ static ไว้ที่
`src/water_meter_ocr/static/dashboard/` ให้ FastAPI เสิร์ฟด้วย `StaticFiles`
commit ผล build ไว้ในรีโป เพื่อให้ผู้ตรวจรันด้วย Python อย่างเดียวได้ ไม่ต้องติดตั้ง Node

- ข้อดี ได้ทุกอย่างตามสเปก TanStack Table และ Recharts ทำงานเต็มที่ UX ดีที่สุด
- ข้อเสีย รีโปไม่ใช่ Python ล้วนอีกต่อไป ต้องมีขั้นตอน build เมื่อแก้ UI และไฟล์ build
  จะทำให้ diff ของรีโปมีขนาดใหญ่

### ทางเลือก B: HTML/CSS/JS ธรรมดา เสิร์ฟผ่าน Flask ที่มีอยู่

ต่อยอดจาก `templates/index.html` เดิม จำลอง design system ตามสเปกด้วย CSS variable
และใช้ Chart.js แทน Recharts

- ข้อดี สแต็กเดียว รันได้ทันที ไม่ต้อง build ขนาดรีโปเล็ก
- ข้อเสีย ตารางแบบ sort/filter/paginate และ command palette ต้องเขียนเองทั้งหมด
  คุณภาพจะต่ำกว่าสเปก และจะใช้เวลานานกว่าที่คิดสำหรับตารางที่มีหลายคอลัมน์

**ข้อเสนอแนะ: ทางเลือก A** เหตุผลคือตาราง Endpoint Performance และ Trace Inspector
เป็นหัวใจของ dashboard นี้ ซึ่ง TanStack Table ให้มาพร้อมใช้ การเขียนเองจะกินเวลามากกว่า
ค่าใช้จ่ายในการเพิ่มขั้นตอน build และสเปกก็ระบุ stack นี้ไว้ชัดเจนอยู่แล้ว

---

## 5. แผนงานแบ่งเฟสและประมาณการ

ประมาณการคิดจากผู้พัฒนาหนึ่งคนที่คุ้นกับสแตกนี้ ไม่รวมเวลาเรียนและไม่รวมการรีวิว
หน่วยเป็นครึ่งวันทำการ ตัวเลขเป็นประมาณการ ไม่ใช่สัญญา

### เฟส 1: Telemetry backend (จำเป็นก่อนทุกอย่าง)

| งาน | ประมาณ |
|---|---|
| 1.1 เพิ่มการวัดเวลาแยก stage ใน pipeline และ ContextVar | 1 |
| 1.2 Middleware สร้าง trace id วัดเวลา และเขียนลง SQLite | 1 |
| 1.3 สร้าง schema, WAL, retention | 0.5 |
| 1.4 Summary และ Series endpoint รวมการคำนวณ percentile | 2 |
| 1.5 Endpoints และ Status code endpoint | 1 |
| 1.6 Traces list และ Trace detail endpoint | 1 |
| 1.7 SLO config และ error budget | 1 |
| 1.8 เทสต์ของทั้งชั้น telemetry | 2 |
| **รวมเฟส 1** | **9.5** |

### เฟส 2: Dashboard shell และ design system

| งาน | ประมาณ |
|---|---|
| 2.1 ตั้ง Vite + Tailwind + shadcn และต่อ build เข้า FastAPI | 1.5 |
| 2.2 Design token: Zinc/Slate, light/dark, radius 0.375rem, tabular-nums | 1 |
| 2.3 Sidebar พับได้ + Breadcrumb + Environment switcher | 1.5 |
| 2.4 Context bar: time range, live/auto-refresh, ช่องค้นหา | 1 |
| **รวมเฟส 2** | **5** |

### เฟส 3: หน้าจอ telemetry หลัก

| งาน | ประมาณ |
|---|---|
| 3.1 KPI strip พร้อม delta และ sparkline | 1.5 |
| 3.2 กราฟ Traffic กับ Latency แกนเวลาร่วม + brush to zoom + crosshair sync | 2.5 |
| 3.3 Status code breakdown | 1 |
| 3.4 ตาราง Endpoint Performance (sort, filter, column visibility, paging) | 2 |
| 3.5 ตาราง Trace และ Sheet inspector พร้อม waterfall | 2.5 |
| **รวมเฟส 3** | **9.5** |

### เฟส 4: Ops affordances

| งาน | ประมาณ |
|---|---|
| 4.1 Copy + toast, empty state, error banner พร้อม last synced | 1 |
| 4.2 Skeleton ให้ตรงสัดส่วนจริง | 0.5 |
| 4.3 Command palette ด้วย cmdk | 1 |
| 4.4 Tabs และ Accordion ในหน้า detail | 1 |
| **รวมเฟส 4** | **3.5** |

### สรุปประมาณการ

| ขอบเขต | ประมาณ |
|---|---|
| เฟส 1 เท่านั้น (ได้ข้อมูลจริงและ API พร้อมใช้) | 9.5 ครึ่งวัน |
| เฟส 1 ถึง 3 (dashboard ใช้งานได้ครบตามสเปกหลัก) | 24 ครึ่งวัน |
| เฟส 1 ถึง 4 (ครบตามสเปก) | 27.5 ครึ่งวัน |

### เฟสที่เสนอให้ตัดออกจาก v1

| ฟีเจอร์ | เหตุผลที่ตัด | ประมาณถ้าทำ |
|---|---|---|
| Alerts และ Incident workflow | ต้องมีกฎ การประเมินเป็นรอบ และการแจ้งเตือน ซึ่งเป็นระบบย่อยของตัวเอง และยังไม่มีช่องทางแจ้งเตือนที่ตกลงกัน | 4 |
| API Keys และ Tenants | เป็นพื้นผิวความปลอดภัย ต้องมี auth, hashing, การเพิกถอน และการแยกข้อมูล ถ้าทำไม่ครบจะเป็นช่องโหว่ | 5 |
| Audit Logs | ไม่มีความหมายถ้ายังไม่มีผู้ใช้และสิทธิ์ | 2 |
| หน้า Logs แบบค้นข้อความ | ต้องเก็บ payload ซึ่งขัดกับข้อกำหนดไม่เก็บข้อมูลภาพ | 3 |

เหตุผลที่ตัดไม่ใช่เพราะทำไม่ได้ แต่เพราะทั้งสี่อย่างพึ่งพาระบบยืนยันตัวตนและสิทธิ์
ซึ่งไม่มีในโครงงานนี้ และถ้าทำครึ่ง ๆ จะกลายเป็นช่องโหว่ที่อธิบายในรายงานได้ยาก

---

## 6. ความเสี่ยงที่ต้องรู้ก่อนเริ่ม

1. **ตัวเลข latency จะไม่นิ่ง** เพราะ Stage 1 โหลดโมเดลครั้งแรกช้ามาก ต้องแยก request
   แรกออกจากการวัด หรือทำ warm-up ก่อนเริ่มเก็บสถิติ
2. **Thread กับ SQLite** ถ้ามี request พร้อมกันหลายตัว การเขียนพร้อมกันอาจเกิด
   `database is locked` ต้องเปิด WAL และตั้ง `busy_timeout`
3. **ขนาดรีโป** ถ้า commit ผล build ของ React ไฟล์จะเพิ่มหลายร้อยกิโลไบต์ ต้องยอมรับ
   หรือเลือกใช้ทางเลือก B
4. **ความน่าเชื่อถือของตัวเลขบน dashboard** ถ้าเก็บสถิติเฉพาะ request ที่ผ่าน middleware
   แต่บาง request ล้มก่อนถึง middleware ตัวเลข error rate จะต่ำกว่าความจริง ต้องระบุ
   ขอบเขตนี้ไว้ในรายงาน

---

## 7. สิ่งที่ต้องตัดสินใจก่อนเริ่มเฟส 1

1. ยืนยันค่า SLO สองค่าตามหัวข้อ 3 หรือกำหนดใหม่
2. ยืนยันทางเลือก frontend ระหว่าง A และ B
3. ยืนยันขอบเขต v1 ว่าจะเอาเฟส 1 ถึง 3 หรือรวมเฟส 4
4. ยืนยันว่าจะตัด Alerts, API Keys, Audit Logs, Logs search ออกจาก v1 ตามข้อเสนอหรือไม่
5. ยืนยันว่าอนุญาตให้เก็บ metadata ของ request ลง SQLite ในเครื่องได้
   โดยไม่เก็บภาพและไม่เก็บข้อมูลระบุตัวบุคคล
# AGENT.md — คู่มือฟอร์แมตเอกสาร Word (.docx) สำหรับ workspace นี้

> **ขอบเขต:** ไฟล์นี้กำหนดลักษณะการจัดฟอร์แมตเอกสาร Word ที่ agent ต้องยึดถือเมื่อสร้าง/แก้ `.docx`
> ใน workspace นี้ (`D:\_Work\Water-Meter-Renew`) หรือเมื่อต้องออกรายงาน/บทความวิชาการที่ต้อง
> ส่งอาจารย์ผู้ตรวจของโครงงานนี้
>
> **ที่มา (source of truth):** สกัดจากเอกสารฟอร์แมตของโปรเจกต์ Guidebook-RE + วัดค่าจริงจากไฟล์ `.docx`
> ต้นแบบด้วย `python-docx`/`lxml` (ดูหัวข้อ “แหล่งอ้างอิงและหลักฐาน” ท้ายไฟล์)
> หากต้องการรายละเอียดเชิงลึก (ระเบียบวิธีแก้ไขทีละอาการ/เช็กลิสต์ 10 ข้อ/โพรโทคอล PDF) ให้ไปอ่านไฟล์ต้นทางเหล่านั้น

---

## 1. กฎเหล็กที่ห้ามละเมิด (100% Prohibitions)

| # | ห้ามเด็ดขาด | ใช้สิ่งนี้แทน |
|---|---|---|
| 1 | **ห้ามแทรก Zero-Width Space `\u200b` (ZWSP)** ทุกกรณี | ปล่อยให้ Word ตัดคำไทยเอง (Native Thai Word Breaker) + **เว้นวรรค 1 เคาะระหว่างวลี/อนุประโยค** |
| 2 | **ห้าม Bullet** (`•`, `▪`, `-`, ขีด, `w:numPr` แบบ bullet) ในทุกบริบท รวมตาราง/กล่องสรุป/บรรณานุกรม | `1.` `1)` `(1)` หรือ `(1)` ตามลำดับชั้น (ดู §7) |
| 3 | **ห้าม Emoji/Emoticon** ทุกชนิด (รวมในโค้ด/ตารางเปรียบเทียบ: `⚠ ✅ ❌ 📸`) | ข้อความเชิงวัตถุวิสัย หรือ `[คำเตือน]` `[ข้อผิดพลาด]` `[ปกติ]` |
| 4 | **ห้ามใช้ `<w:lang w:val="en-US">` บน run ภาษาไทย** (ปิด Thai Word Breaker → ตัวอักษรยืดเป็นร่างแห) และ **ห้ามปล่อย run ที่สร้างใหม่ให้ไม่มี `rPr`** (จะสืบทอด `en-US` จาก `docDefaults` ของเทมเพลต = เกิดอาการเดียวกัน) | ทุก run ที่สร้างใหม่ต้องมี `rPr` ครบ: `rFonts` 4 attr = TH Sarabun New + `<w:cs/>` + `<w:lang w:val="th-TH">` + `sz`/`szCs` (ดู §4.1) |
| 5 | **ห้ามใช้สไตล์ `Heading 3` / `Heading 4`** สำหรับหัวข้อย่อยระดับ 3/4 | สไตล์ `Normal` 16 pt ตัวปกติ + แท็บนำหน้า (ดู §4) |
| 6 | **ห้ามตัวหนา (Bold) ในเนื้อหาความเรียง/รายการแจง** 100% | ตัวหนาได้เฉพาะ 4 จุด: ชื่อบท (H1), H2, ชื่อตาราง/ชื่อภาพ, แถวหัวตาราง |
| 7 | **ห้ามฟอนต์ 14 pt นอกตาราง** (`w:sz=28`) | นอกตาราง = **16 pt** (`w:sz=32`, `w:szCs=32`) เสมอ |
| 8 | **ห้ามย่อหน้าว่าง/เคาะ Enter/เคาะ Space ซ้ำ เพื่อสร้างระยะห่างหรือจัดตำแหน่ง** | `space_before` / `space_after` / `<w:jc>` / tab stop / cell ของตาราง |
| 9 | **ห้าม Floating image / Text Box** (`<wp:anchor>`, `<w:txbxContent>`) | Inline image (`<wp:inline>`) และใช้ตาราง 1 เซลล์แทนกล่องข้อความ |
| 10 | **ห้ามเส้นคั่นแนวนอน `<w:pBdr>`** (รวม `---` จาก Markdown ที่กลายเป็น `w:bottom`) | ระยะห่างจาก Paragraph Spacing เท่านั้น |
| 11 | **ห้าม `doc.Fields.Update()` / `UpdateFields()` กับสารบัญที่สร้างเอง** (Word จะทับเป็น field code) | สร้างสารบัญแบบ **Static TOC** (ดู §8) |
| 12 | **ห้าม export PDF ด้วย python-docx** (ไม่มี layout engine) | Word COM: `ExportAsFixedFormat` (ดู §9) |
| 13 | **ห้ามใส่ `w:sz` ที่ run ของเนื้อหาปกติ** (ให้ขนาดมาจาก Style เป็นหลัก) | **แก้ไข 2026-12-09 (วัดไฟล์จริงซ้ำ):** run เนื้อหาปกติในไฟล์งานจริงมี inline `w:sz=32`/`w:szCs=32` ทุก run → อนุญาตให้ inline `sz` ได้เพื่อความแน่นอน **แต่ค่าต้องเป็น `32` เสมอ** และยังคง **ห้าม `28` นอกตาราง** (`28` เฉพาะเซลล์ตาราง) |
| 14 | **ห้ามรันเลขหัวข้อเกิน 4 ชั้น** (`X.X.X.X.X`) → ห้ามใช้ `Heading 4` ชั้นลึกอีก | ชั้นที่ 5 ใช้ `(1)`, `(2)`, `(3)` |

> ข้อยกเว้นเดียวของตาราง: เซลล์ที่ “ดำเนินงาน” ใน Gantt Chart บทที่ 1 อนุญาตให้ **แรเงาเทา** และต้องเป็น
> **เซลล์เปล่า ห้ามพิมพ์ “X”** — ข้อความทุกส่วนยังต้องเป็นสีดำล้วน
> เอกสารวิชาการ = **Pure Black `#000000` 100%** (ห้ามตัวอักษรสี, ห้ามไฮเปอร์ลิงก์สีน้ำเงิน/ขีดเส้นใต้, ห้าม zebra shading)
> ยกเว้นสีในบล็อกโค้ด (palette GitHub Light) และภาพประกอบ/ตรามหาวิทยาลัย

---

## 2. หน้าต่างเอกสารและระยะขอบ (Page Setup)

ขนาดกระดาษ: **A4 = 11906 × 16838 twips** (21.0 × 29.7 ซม.) ทุกไฟล์

| มุม | เรจิม **มาสเตอร์** (ไฟล์งานจริงปัจจุบัน + `docs/word.md`) | เรจิม **เทมเพลตคณะ** (`chapter-*-template.docx`) |
|---|---|---|
| บน (หน้าแรกของบท) | `2880` (2.0″) — ได้จาก margin `2160` + H1 `space_before=36 pt` (720) | `1985` (3.5 ซม.) |
| บน (หน้าถัดไป) | `2160` (1.5″) | `1985` |
| ซ้าย (เข้าเล่ม) | `2160` (1.5″) | **`1985` (3.5 ซม.)** |
| ขวา | `1440` (1.0″) | `1418` (2.5 ซม.) |
| ล่าง | `1440` (1.0″) | `1418` (2.5 ซม.) |
| Header / Footer | `720` / `720` (1.0″) | `709` / `709` (~1.25 ซม.) |

- **พื้นที่พิมพ์ใช้จริง:** เรจิมมาสเตอร์ ≈ **8309 twips (5.77″ ≈ 146.5 มม.)**; เรจิมเทมเพลต ≈ **15.0 ซม. (150 มม.)**
- **รูปภาพ:** แนะนำกว้าง **145 มม. = 5,220,000 EMU** และ **ห้ามเกิน 150 มม. = 5,400,000 EMU** (1 มม. = 36,000 EMU)
- **กฎปฏิบัติ:** ถ้าแก้ไฟล์เดิม → **คงค่า geometry เดิมของไฟล์นั้น** (อย่าเปลี่ยน margin เอง)
  ถ้าสร้างไฟล์ใหม่ → ใช้เรจิมมาสเตอร์; ถ้าผู้ตรวจวัดด้วยเทมเพลตคณะ → ใช้เรจิมเทมเพลตคณะ (ดู §10 ข้อขัดแย้งที่ต้องยืนยัน)

### โครงสร้าง Section และเลขหน้า

1. **หน้าปก → บทที่ 1 ต้องใช้ Section Break (Next Page)** (`add_section(WD_SECTION_START.NEW_PAGE)`) — **ห้ามใช้ Page Break ธรรมดา**
2. Section ของบท: เปิด **Different First Page** (`<w:titlePg/>`), `is_linked_to_previous = False`,
   **Header หน้าแรกว่าง 100%**, `<w:pgNumType w:start="1"/>`
3. **เลขหน้า:** มุมขวาบน (`<w:jc w:val="right"/>`) ด้วยฟิลด์ `PAGE` (`<w:fldSimple w:instr="PAGE"/>` หรือ `instrText`
   `PAGE \* MERGEFORMAT`) ฟอนต์ **TH Sarabun New 16 pt ตัวปกติ สีดำ** (วัดได้: `header2.xml` → `sz=32`)
4. **ขึ้นบทใหม่:** กำหนด `<w:pageBreakBefore/>` บน Heading 1 ของบท (หรือ manual page break ในย่อหน้าแยกตามแพตเทิร์นไฟล์ต้นฉบับ — ทั้งสองแบบใช้ได้ แต่ **ห้ามใช้ Enter รัว ๆ ดันเนื้อหา**)
5. ถ้าทำเล่มแบบหน้าคู่-คี่ (ebook/guidebook): หน้าคี่เลขขวาบน หน้าคู่เลขซ้ายบน + `<w:evenAndOddHeaders/>`

---

## 3. ฟอนต์ (Typography)

| ใช้กับ | ฟอนต์ | XML |
|---|---|---|
| เนื้อหา/หัวข้อ/ตาราง/เลขหน้า | **`TH Sarabun New`** (สำรอง `TH SarabunPSK`) | `w:rFonts` ต้องครบ **4 แอตทริบิวต์**: `w:ascii`, `w:hAnsi`, `w:eastAsia`, `w:cs` |
| บล็อกโค้ด | **`Consolas`** + `w:cs="Tahoma"` | ห้ามมี `<w:cs/>` และห้ามมี `w:lang w:val="th-TH"` ในบล็อกโค้ด (กัน Thai comment ตกบรรทัด) |

- ทุก run ภาษาไทยต้องมี **`<w:cs/>`** (Complex Script) กำกับ
- **ห้าม** fallback เป็น `Cordia New` / `Angsana New` / `Times New Roman`
  (หมายเหตุ: `Normal` ของเทมเพลตคณะยังมี `w:eastAsia="Cordia New"` ตกค้าง — **ให้แก้เป็น TH Sarabun New** เมื่อสร้างไฟล์ใหม่)
- ขนาดใน XML เป็น half-point: 16 pt = `32`, 20 pt = `40`, 18 pt = `36`, 14 pt = `28`, 10 pt = `20`

### ลำดับชั้นหัวข้อและเนื้อหา (ค่าที่ยืนยันจากการวัดไฟล์จริง)

| องค์ประกอบ | สไตล์ | ขนาด/น้ำหนัก | การจัดแนว | แท็บนำหน้า | Spacing (twips) |
|---|---|---|---|---|---|
| ชื่อบท `บทที่ X` + `ชื่อบท` | `Heading1` | **20 pt (40) หนา** | center | 0 | before `0`–`160`, after `120`–`320`, keepNext |
| หัวข้อหลัก `X.X` | `Heading2` | **18 pt (36) หนา** | left | 0 | style before `320` after `160`; ไฟล์จริงใช้ before `120` after `80`, keepNext |
| หัวข้อย่อย `X.X.X` | **`Normal`** | **16 pt (32) ปกติ** | ตาม Normal | **1 แท็บ** | before `120`–`240`, after `40`–`80`, keepNext |
| หัวข้อย่อย `X.X.X.X` | **`Normal`** | **16 pt (32) ปกติ** | ตาม Normal | **2 แท็บ** | like เนื้อหา + keepNext |
| เนื้อหาความเรียง | `Normal` | 16 pt (32) ปกติ | **`thaiDistribute`** | **1 แท็บ** | after `0`, line `240` auto |
| รายการแจง `(1) (2) (3)` | `Normal` | 16 pt ปกติ | `thaiDistribute` | **2 แท็บ** (ซ้อนลึกกว่า = 3) | after `0`, line `240` |
| ชื่อตาราง / ชื่อภาพ | `Normal` | **16 pt หนา** | **center** | 0 | before `240` (12 pt), after `80` (4 pt), keepNext |
| ที่มา (`ที่มา: …`) | `Normal` | **16 pt เอียง** | **center** | 0 | before `80` (4 pt) |
| หัวตาราง / เซลล์ข้อมูล | — | **14 pt (28)** หนา / ปกติ | ดู §6 | — | in-cell |
| เลขหน้า | `Header` | 16 pt (32) ปกติ | right | — | — |
| บล็อกโค้ด | — | **10 pt (20)** Consolas | left | — | before/after `0`, line `240`, `<w:keepNext/>` ทุกบรรทัดยกเว้นบรรทัดสุดท้าย |

**ชื่อบท 2 บรรทัด:** อยู่ใน **ย่อหน้า `Heading1` เดียว** คั่นด้วย **Soft Break `<w:br/>`** (`บทที่ 1` ↵ `ชื่อบท`)
→ เพื่อให้ Navigation Pane / PDF Bookmark เป็นรายการเดียว — **ห้ามแยกเป็น 2 ย่อหน้า** และ **ห้ามใส่ `:` ต่อท้ายเลขบท**

**ตัวคั่นเลขหัวข้อกับชื่อหัวข้อ:** ใช้ **เว้นวรรค 1–2 เคาะ** (ไฟล์จริงส่วนใหญ่ใช้ 1 เคาะ `' '`; เทมเพลตบางไฟล์ใช้ 2 เคาะ) — **ห้ามใช้ Tab** ใน H2

---

## 4. ย่อหน้า แท็บ และระยะห่าง

**สไตล์ `Normal` (ค่าที่ต้องคงไว้):**

```xml
<w:style w:type="paragraph" w:default="1" w:styleId="Normal">
  <w:pPr>
    <w:tabs>
      <w:tab w:val="left" w:pos="851"/><w:tab w:val="left" w:pos="1134"/>
      <w:tab w:val="left" w:pos="1418"/><w:tab w:val="left" w:pos="1701"/>
      <w:tab w:val="left" w:pos="1985"/>
    </w:tabs>
    <w:spacing w:after="0" w:line="240" w:lineRule="auto"/>
    <w:jc w:val="thaiDistribute"/>
  </w:pPr>
  <w:rPr>
    <w:rFonts w:ascii="TH Sarabun New" w:hAnsi="TH Sarabun New" w:eastAsia="TH Sarabun New" w:cs="TH Sarabun New"/>
    <w:sz w:val="32"/><w:szCs w:val="32"/>
  </w:rPr>
</w:style>
```

- **แท็บย่อหน้าต้องเป็นแท็บจริง (`<w:tab/>`)** ไม่ใช่เคาะ Space และ **ไม่ใช่ Ruler indent**
  → วัดจริง: ไฟล์ต้นแบบเก็บแท็บเป็น `<w:tab/>` (chapter-1-template 116 ตัว) **ไม่มีตัวอักษร `\t` เลย**
  → `paragraph_format.left_indent = Pt(0)`, `first_line_indent = Pt(0)`, `right_indent = Pt(0)` (Zero Ruler Indent)
  → บรรทัดที่ 2 เป็นต้นไปตัดตกลงมาชิดขอบซ้าย (ไม่ใช่ hanging indent)
- **ห้ามตั้ง `hanging indent` ร่วมกับ `thaiDistribute`** (ทำให้ตัวอักษรยืด)
- **Spacing ของ Normal:** `before` = ไม่ใส่, `after = 0`, `line = 240`, `lineRule = auto`
- **หัวข้อกำพร้า:** ใส่ `keep_with_next = True` ที่หัวข้อ; ถ้าจำเป็นจริง ๆ ค่อยใส่ `page_break_before = True`
  (ก่อนใส่ต้องลบตัวเดิมออกก่อนแล้ว `pPr.insert(0, pbr)` — ห้ามซ้ำซ้อน)
- **`w:jc` ที่อนุญาต:** เนื้อหา/รายการ/H3/H4 = `thaiDistribute`; H2 = `left`; ชื่อบท/ภาพ/caption/ที่มา(เรจิมมาสเตอร์) = `center`;
  ตาราง (`tblPr`) = `center`; บล็อกโค้ด = `left`

### 4.1 สูตร `rPr` ของทุก run ที่สร้างใหม่ (บทเรียนจากของจริง 2026-12-09)

**อาการที่เจอ:** สร้างบทที่ 1 ใหม่จาก `chapter-1-template.docx` แล้วข้อความไทย **ยืดเป็นร่างแห** (ช่องไฟหว่างตัวอักษรกว้างผิดปกติ)
ตั้งแต่หน้าที่ยังไม่มี run เดิมของเทมเพลต ขณะที่ย่อหน้าเดิมของเทมเพลตยังปกติ

**สาเหตุราก:** `word/styles.xml` → `docDefaults/w:rPrDefault/w:rPr/w:lang w:val="en-US"` (และ `Normal`/`Heading1`/`Heading2` ก็มี `en-US`)
เมื่อ run ใหม่ไม่มี `rPr` ของตัวเอง จึงสืบทอด `en-US` → **Word ปิด Thai Word Breaker** → `thaiDistribute` ไม่มีจุดตัดคำให้เกลี่ย
จึงไปเกลี่ยที่ระดับ "ตัวอักษร" แทนระดับ "คำ" → ตัวอักษรยืด

**สูตรที่ต้องใช้ (ลำดับ element ใน `rPr` ต้องตาม schema):** `rFonts` → `b`/`bCs` → `i`/`iCs` → `<w:cs/>` → `sz`/`szCs` → `lang`

```python
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

def _el(tag):                       # helper ย่อ
    return OxmlElement(tag)

def style_run(run, size_pt, bold=False, italic=False):
    rPr = run._element.get_or_add_rPr()
    rFonts = OxmlElement("w:rFonts")
    for a in ("ascii", "hAnsi", "eastAsia", "cs"):
        rFonts.set(qn(f"w:{a}"), "TH Sarabun New")
    rPr.append(rFonts)                                  # ต้องมาก่อน b/i
    if bold:   rPr.append(_el("w:b"));   rPr.append(_el("w:bCs"))
    if italic: rPr.append(_el("w:i"));   rPr.append(_el("w:iCs"))
    rPr.append(_el("w:cs"))                             # complex-script run
    for tag, val in (("w:sz", str(int(size_pt*2))), ("w:szCs", str(int(size_pt*2)))):
        e = _el(tag); e.set(qn("w:val"), val); rPr.append(e)
    lang = _el("w:lang"); lang.set(qn("w:val"), "th-TH"); rPr.append(lang)
```

**ซ่อมเทมเพลตก่อนสร้างเสมอ (`make_thai_safe(doc)`)** — ไม่งั้นย่อหน้าเดิม/สไตล์ที่ยกมาจะยังเป็น `en-US`:
1. `docDefaults/w:rPrDefault/w:rPr/w:lang/@w:val` → `th-TH`
2. `rPr` ของ `Normal`, `Heading1`, `Heading2` → เติม `rFonts` 4 attr + `<w:cs/>` + `w:lang=th-TH` (รักษา `sz`/`szCs` เดิม)

**ห้ามแก้ด้วย ZWSP** — ให้ใช้ `<w:cs/>` + `w:lang="th-TH"` + เว้นวรรค 1 เคาะระหว่างวลีเท่านั้น

---

## 5. หน้าปก (Canonical Cover)

- ตรามหาวิทยาลัย: กว้าง 3.50 ซม. × สูง 4.42 ซม. (`cx=1260000`, `cy=1591200` EMU) กึ่งกลาง
- ชื่อเรื่องไทย **20 pt หนา กึ่งกลาง** / ชื่อเรื่องอังกฤษ 20 pt หนา กึ่งกลาง
- ชื่อผู้จัดทำ + รหัสนักศึกษา, หมู่เรียน, รายวิชา, สาขา/คณะ, มหาวิทยาลัย, ภาคเรียน/ปีการศึกษา — 20 pt หนา กึ่งกลาง
- **จัดระยะด้วย `space_before`/`space_after` เท่านั้น ห้ามเคาะ Enter**
- **ห้ามลบย่อหน้าที่มี `<w:drawing>`** (ตรามหาวิทยาลัย) และ **ห้ามลบย่อหน้าว่างของ Section หน้าปก** โดยไม่ตรวจก่อน
  (`is_truly_blank_paragraph()` ต้องเช็ค: ข้อความว่าง + ไม่มี `<w:br w:type="page">` + ไม่มี `.//w:drawing`)

---

## 6. ตาราง (Tables)

- **สไตล์:** ใช้ `TableGridLight` (`Grid Table Light`) เมื่อไฟล์มีสไตล์นี้ —
  **ไฟล์งานจริงส่วนใหญ่ไม่ตั้ง `tblStyle`** แต่กำหนด `tblBorders` เอง (ได้ผลเท่ากัน) → **ให้ยึดแพตเทิร์นของไฟล์ที่แก้**
- **คุณสมบัติที่ต้องมี:**
  - `tblPr`: `<w:jc w:val="center"/>` + `<w:tblLayout w:type="fixed"/>`
  - `tblBorders`: `single`, `w:sz="4"` (0.5 pt), `w:color="BFBFBF"` ทุกด้าน (วัดจริงตรงกันทั้ง `top/left/bottom/right/insideH/insideV`)
  - แถวหัว: `<w:tblHeader/>` + ทุกแถว `<w:cantSplit/>`
  - `tblLook w:val="04A0" w:firstRow="1" w:firstColumn="1" w:noVBand="1"`
- **Cell margins:** คู่มือมาสเตอร์ระบุ บน-ล่าง `120` / ซ้าย-ขวา `140` twips; สเปกย่อระบุ `30 / 80`
  → ใช้ `120 / 140` สำหรับตารางใหม่ และคงค่าเดิมถ้าแก้ตารางเดิม
- **ฟอนต์ในเซลล์ = 14 pt (28) เท่านั้น** (หัวตารางหนา / ข้อมูลปกติ) — ห้าม 16 pt ในเซลล์
- **การจัดแนวในเซลล์:** ตัวเลข/ดัชนี/เปอร์เซ็นต์/ช่วงเวลา = `center`; ข้อความ/คำอธิบาย = `left`
- **ห้าม** Spacebar จัดตำแหน่งในเซลล์, ห้าม Enter เพิ่มแถวว่าง, ห้ามแรเงาสลับสี, ห้ามเส้นดำหนา
- **ที่มาของตาราง** อยู่ใต้ตาราง 16 pt (ดู §7.1) — ตารางที่ผู้เขียนสร้างเอง (เช่น Gantt) **ไม่ต้องมีบรรทัดที่มา**
- **Gantt Chart (บทที่ 1):** 2 แถวหัวผสาน (`vMerge` + `gridSpan=16`), คอลัมน์สัปดาห์ ~0.55–0.60 ซม. รวม ≤15 ซม.,
  สัปดาห์ที่ดำเนินงาน = **เซลล์เปล่าแรเงาเทา** (`<w:shd w:val="clear" w:color="auto" w:fill="404040"/>` — ค่านี้วัดได้จริง; คู่มือบางฉบับเขียน `7F7F7F`/`BFBFBF`), หัวคอลัมน์ขวาเขียนเพียง `ระยะเวลาดำเนินการ`
- **การวางตารางในเอกสาร:** วางด้วย `caption_paragraph._element.addnext(tbl_element)` —
  **ห้าม `doc._body._element.append(tbl)`** (จะไปต่อท้าย `<w:sectPr>` ทำไฟล์โครงสร้างเสีย)

---

## 7. Caption, ที่มา, ภาพ, สมการ, กล่องโค้ดและกล่องสรุป

### 7.1 Caption + ที่มา
```
[ภาพ/ตาราง]
ตารางที่ X.X ชื่อตาราง 16 pt หนา กึ่งกลาง (before 12 pt / after 4 pt / keepNext)   ← ไม่มี ":"
ที่มา: ... 16 pt เอียง กึ่งกลาง (before 4 pt)                                     ← ห้ามใส่ * ครอบ (*…*)
```
- **ห้ามเครื่องหมาย `:` หลังเลข** → `ภาพที่ 3.1 แผนภาพ...` ไม่ใช่ `ภาพที่ 3.1: แผนภาพ...`
- ห้ามใช้ `*ที่มา: ...*` (asterisk) ใน `.docx`/`.pdf`/`.md`
- ต้องมีประโยคอ้างถึงภาพ/ตารางในเนื้อหาก่อนเสมอ และ caption ต้องอยู่หน้าเดียวกับภาพ (keep with previous/next)

### 7.2 ภาพประกอบ
- **Inline เท่านั้น** (`<wp:inline>`); ห้าม floating wrap ทุกชนิด
- กว้าง ≤ 150 มม.; ถ้าปรับขนาดเองต้องอัปเดต `wp:extent cx/cy` **และ** `a:xfrm/a:ext cx/cy` ให้ตรงกัน
  และคง aspect ratio จากขนาดจริงของ PNG (ห้ามสลับไฟล์ภาพโดยไม่อัปเดต XML)
- ย่อหน้าภาพ: `center`, indent 0, before 6 pt, after 4 pt
- แผนภาพ/Mermaid: **ขาวดำ 100%** — พื้น `#ffffff`, เส้น/ลูกศร/ตัวอักษร `#000000` หนา 1.5 px,
  ฟอนต์ `TH Sarabun New`, ป้าย 2 บรรทัด (`ชื่อไทย<br>(Technical Term)`) ห้ามถมดำทึบ (ใช้วงกลมเส้นขอบ),
  render ที่ `device_scale_factor=4` (≥300 DPI)

### 7.3 สมการคณิตศาสตร์
- ใช้ **OMML จริง** (`<m:oMathPara><m:oMath>`) แปลงจาก LaTeX → MathML → `MML2OMML.XSL`
- ย่อหน้า `center`, `before/after 120 twips (6 pt)`, `line 240`, indent 0, และ `<m:jc m:val="center"/>`
- ไม่ใส่เลขลำดับสมการ (ตามคู่มือมาสเตอร์); เกริ่นด้วย `แสดงดังสมการต่อไปนี้`

### 7.4 บล็อกโค้ด
- โครงสร้าง: **ตาราง 1×1** กึ่งกลาง, กว้าง ≤ `8309 dxa`, พื้น `#F6F8FA`, เส้นขอบ `#D0D7DE` 0.5 pt,
  margin บน/ล่าง 120, ซ้าย/ขวา 180
- ฟอนต์ `Consolas` 10 pt (`ascii`/`hAnsi`) + `cs="Tahoma"`; **ห้าม `<w:cs/>`** และห้าม `w:lang th-TH` ในบล็อกโค้ด
- ย่อหน้าในกล่อง: `left`, indent 0, before/after 0, line 240, tab stop `916 dxa` (4 เคาะ), `<w:keepNext/>` ทุกบรรทัดยกเว้นบรรทัดสุดท้าย
- **Palette = GitHub Light** (ค่าที่วัดได้จากไฟล์ Guidebook จริง): keyword `#CF222E` · function/builtin `#6639BA` ·
  class/type `#953800` · string/docstring `#0A3069` · number/constant `#0550AE` · comment `#59636E` · ตัวแปร/ตัวดำเนินการ `#1F2328`
  → tokenize ทั้งบล็อกพร้อมกัน (ไม่ใช่ทีละบรรทัด) และรวม run สีเดียวกันไว้ด้วยกัน
  (palette ชุด VS Code เดิม `#0000FF`/`#A31515`… เป็นของเก่า — ไม่ใช้แล้ว)
- คอมเมนต์ไทยต้องไม่หลุดบรรทัด: ใช้สูตร Consolas+Tahoma 10 pt ตามด้านบน

### 7.5 กล่องสรุป/คอลลาวต์
- หัวกล่อง `สรุปสาระสำคัญหัวข้อ X:` 16 pt หนา ชิดซ้าย, before 6 pt / after 4 pt
- รายการในกล่องรูปแบบ `1) [ชื่อโมดูล]: [คำอธิบาย]` ชิดซ้าย, ไม่มี ZWSP, ไม่มี bullet
- ใช้ตาราง 1 เซลล์มีเส้นขอบได้ ห้ามใช้ Text Box

---

## 8. สารบัญ (TOC)

- สร้างเป็น **Static TOC** (ข้อความจริง ไม่ใช่ field) เพราะ python-docx ตรวจ/อัปเดต field ไม่ได้และ Word จะเขียนทับ
- รูปแบบ: level 1 indent 0, **16 pt หนา**; level 2 indent 0.25″, 16 pt ปกติ; level 3 indent 0.5″, **14 pt** ปกติ;
  `space_after = 2 pt`; เลขหน้าชิดขวาด้วย tab stop + **จุดไข่ปลา** (dot leader)
- หัวคอลัมน์ `ภาพที่` / `ตารางที่` หนาชิดซ้าย, `หน้า` หนาชิดขวา; หน้าต่อเติม `(ต่อ)`
- ชื่อหัวข้อในสารบัญ = ชื่อจริงในเอกสาร 1:1 และ **ไม่มีวงเล็บภาษาอังกฤษซ้ำซ้อน** ในชื่อหัวข้อไทย
  (เว้นแต่เป็นชื่อเฉพาะ: `YOLO`, `SigLIP2`, `CLAHE`, `Gradio Web UI`)

---

## 9. การตรวจสอบก่อนส่งมอบ (Verification)

**ต้องผ่านทุกข้อก่อน save/ส่งงาน** — วัดได้ด้วยสคริปต์ `python-docx` + `lxml`:

| ข้อ | เกณฑ์ | วิธีวัด |
|---|---|---|
| 1 | `ZWSP = 0` | `open(...).read().count("\u200b")` บน `word/document.xml` + header/footer ทุก part |
| 2 | ไม่มี bullet | `document.xml` ไม่มี `<w:numPr` |
| 3 | ไม่มีเส้นคั่น | ไม่มี `<w:pBdr` |
| 4 | ไม่มี floating image | ไม่มี `<wp:anchor` (ต้องมีแต่ `<wp:inline`) |
| 5 | ไม่มีฟอนต์ 14 pt นอกตาราง | sweep `w:sz`/`w:szCs` = `28` แล้วกัน `w:tbl` |
| 6 | Normal: `after=0`, `line=240`, `lineRule=auto`, `jc=thaiDistribute` | ตรวจสไตล์ + ย่อหน้าปกติ |
| 7 | แท็บ: เนื้อหา 1, ข้อย่อย 2–3 (เป็น `<w:tab/>`) และ Ruler indent = 0 | นับ leading `<w:tab/>`, เช็ค `w:ind left/firstLine/right` |
| 8 | Caption ไม่มี `:` หลังเลข + ไม่มี `*` | regex `(ภาพที่|ตารางที่)\s*\d+\.\d+\s*:` ต้องเจอ 0 |
| 9 | ชื่อบท = 1 ย่อหน้า `Heading1` + `<w:br/>` | นับ `Heading1` **ที่มี `<w:br/>`** = 1 (เทมเพลตใช้ `Heading1` กับบรรทัดหน้าปกอีก 10 ย่อหน้า — ห้ามนับรวม) |
| 10 | ไม่มีหัวข้อย่อยที่ใช้ `Heading3`/`Heading4` | `pStyle` ของย่อหน้า `X.X.X` ต้องเป็น `Normal` |
| 11 | ภาพทุกภาพกว้าง ≤ 150 มม. | `wp:extent/@cx ≤ 5400000` |
| 12 | ไม่มีหัวข้อตกท้ายหน้า (orphan) | หัวข้อต้องมี `keepNext` และไม่ใช่ block ท้ายหน้าใน PDF |
| 13 | **ทุก run ต้องปลอดภัยต่อ Thai Word Breaker (§4.1)** | invariant ที่วัดได้: (ก) `word/styles*.xml` ไม่มี `w:lang w:val="en-US"` (ข) `document.xml` ไม่มี `w:lang w:val="en-US"` (ค) `rFonts` ที่ปรากฏต้องมี `cs="TH Sarabun New"` — run ที่ **ไม่มี `rPr` เลย** ไม่ผิด ถ้า inherited จากสไตล์/docDefaults ที่ปัก `th-TH` แล้ว (นับ run ที่มี rPr เต็มสูตรเป็นข้อมูลประกอบ) |
| 14 | ย่อหน้าว่างมีเฉพาะในหน้าปก | หน้าปก **ไม่ใช่ section แยก** (มี `sectPr` ระดับ body ตัวเดียว) → นับย่อหน้าว่างระดับ body ต้องมี ~9 ตัว (spacer หน้าปก) และ **ต้องเป็น 0 ตัวหลังจาก `Heading2` ตัวแรก** |

**หลัง export PDF (Word COM) ให้ตรวจซ้ำบน PDF:**
- ทุกหน้ามีข้อความ ≥ 50 ตัวอักษร; ไม่มีหัวข้อที่ `y0 > page_height × 0.85`
- **line density ของบรรทัดไทย ≥ 0.16** (`len(line_text)/width` เฉพาะบรรทัด `len>5`, `width>150 pt`) — ต่ำกว่านี้ = ตัวอักษรยืด
  → **ข้อจำกัดของ session นี้:** ไม่มี PyMuPDF/`pdf2image`/`pdftotext` จึง **คำนวณค่านี้ตรง ๆ ไม่ได้**
    ให้ใช้ **การดูภาพหน้าจริงด้วยตา** แทน (สคริปต์ rasterise ด้านล่าง) แล้วเทียบก่อน/หลังแก้
    เกณฑ์สังเกตด้วยตา: ช่องไฟหว่างตัวอักษรสม่ำเสมอ ไม่มีรอยห่างเป็นช่วง ๆ และจำนวนหน้าไม่เพิ่มผิดปกติหลังแก้ `rPr`
- เปิดโหมด `¶` ใน Word แล้วต้องเห็นลูกศร Tab `→`, Ruler 0 ซม., และ **ไม่เห็นกล่อง `[0]`** (TOC)

**การ export PDF และการ render ภาพหน้า (สคริปต์จริงใน workspace นี้):**

| สคริปต์ | ทำอะไร |
|---|---|
| `check_docx_contract.py` | **รัน checklist §9 กับไฟล์ `.docx` ที่ส่งมอบแล้วได้ทันที** (อ่าน package ด้วย lxml, ไม่ rebuild, ไม่ต้องเปิด Word) — `python -X utf8 check_docx_contract.py <file.docx>` พิมพ์ PASS/FAIL 14 ข้อ; ใช้เป็นด่านสุดท้ายก่อนส่งงาน |
| `render_docx_pages.ps1` | Word COM: `Dispatch("Word.Application")` (`Visible=False`, `DisplayAlerts=False`) → `Repaginate()` + รอ ≥ 3 วิ → `ExportAsFixedFormat(ExportFormat=17, OptimizeFor=0, OpenAfterExport=False, BitmapMissingFonts=True, UseISO19005_1=False)` → `Close(SaveChanges=False)` + `Quit()` ใน `finally` — **ห้าม `Fields.Update()` ก่อน export** และ **ห้าม force-kill `WINWORD.EXE`** (ผู้ใช้อาจมีไฟล์ค้างที่ยังไม่ save) |
| `render_pdf_pages.ps1` | rasterise PDF → `_render\pageN.png` ที่ความละเอียด 2× ด้วย `Windows.Data.Pdf` (`PdfDocument` + helper `Await`/`AwaitAction`) แล้วเปิดดูด้วยตา |

เรียกผ่าน: `powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File <script>.ps1`
(ทั้งสองสคริปต์อาจคืน `[exit code: 1]` จากคำสั่ง probe/`Select-Object` ปิดท้าย — **ให้ยึดไฟล์ผลลัพธ์ที่เกิดขึ้นจริง** ไม่ใช่ exit code)

---

## 10. ความขัดแย้งที่พบในเอกสารต้นทาง และข้อตัดสินใจที่ยืนยันแล้ว

> **ข้อตัดสินใจ 2 ข้อแรกได้รับการยืนยันจากเจ้าของงานเมื่อ 2026-12-09 แล้ว** — ห้ามเปลี่ยนเองโดยไม่ถามใหม่
> ส่วนข้อที่เหลือให้ยึดคอลัมน์ “ข้อปฏิบัติที่ใช้ตอนนี้” และบันทึกเหตุผลถ้าจำเป็นต้องเปลี่ยน

| ประเด็น | คู่มือมาสเตอร์ | ไฟล์งานจริง / คู่มืออื่น | ข้อปฏิบัติที่ใช้ตอนนี้ |
|---|---|---|---|
| ระยะขอบ | 1.5″/1.0″ (ซ้าย/ขวา) | เทมเพลตคณะ 3.5 ซม./2.5 ซม. | ✅ **ยืนยันแล้ว:** คงค่า geometry เดิมของไฟล์ที่แก้; ไฟล์ใหม่ใช้มาสเตอร์ 1.5″/1.0″ ตาม §2 |
| แนว caption/ที่มา | center (มาสเตอร์) | remediation §18.2 P9/P10, §19.4/19.5, `thai.md` สั่ง **left** | ✅ **ยืนยันแล้ว:** ใช้ **center** ตามไฟล์งานจริงที่รีวิวผ่าน — จะสลับเป็น left เฉพาะเมื่อผู้ตรวจสั่งและแจ้งกลับ |
| ชื่อบท | 2 บรรทัดด้วย `<w:br/>` | §16.11.2 สั่งรวมเป็นบรรทัดเดียวและลบ `<w:br/>` | ใช้ 2 บรรทัด + Soft Break (§3) |
| Spacing ของ Normal | `after=0, line=240` | §16.12 ใช้ `after=40` | ใช้ `after=0` |
| Cell margins ตาราง | 120/140 | สเปกย่อ 30/80 | 120/140 สำหรับตารางใหม่ |
| สี Gantt | `404040` (ตัวอย่าง XML) / `7F7F7F` (guidelines) | วัดจริง = `404040` | ใช้ `404040` |
| เลขสมการ | ไม่มีเลข | §10.3 ใช้ `(สมการที่ X.X)` | ไม่ใส่เลข |
| ไฟล์ Guidebook-WaterMeterOCR.docx | — | ยังไม่มีแท็บนำหน้าเลย (legacy ก่อนใช้มาตรฐานแท็บ) | ยึดมาตรฐานแท็บ (§4) |

---

## 11. การทำงานกับไฟล์ในโปรเจกต์นี้

- **แก้ไฟล์เดิมก่อนเสมอ:** สำรองสำเนา (`shutil.copy2`) ก่อนรันสคริปต์ ซึ่งเขียนทับ — อย่าแก้ด้วยการ unzip/zip ใหม่
  (จะได้ member ซ้ำชื่อ → ไฟล์เสีย) ให้แก้ผ่าน `python-docx`/`lxml` แล้ว save เป็นไฟล์ใหม่หรือทับตามที่ร้องขอ
- **อย่าใช้ `paragraph.text = ...`** (ทำ run formatting หายทั้งหมด) — ให้แก้ที่ run
- สคริปต์ตั้งชื่อให้ตรงงาน (`edit_docx.py`, `build_chapter_docx.py`) และวางใน workspace
- **สคริปต์ที่ใช้จริงใน workspace นี้แล้ว:** `build_chapter1_renew.py` — สร้างบทที่ 1 ฉบับ Renew จาก `chapter-1-template.docx`
  โครงสร้าง: `CONTENT` เป็นลิสต์ `(kind, payload)` โดย `kind ∈ {h1br, h2, h3, h4, body, li2, li3, defn, caption, gantt}`
  พร้อม helper `style_run` (§4.1), `set_pstyle`, `add_tabs`, `set_spacing`, `zero_indent`, `strip_heading_sz`,
  `make_thai_safe`, และฟังก์ชัน `verify()` ที่รัน checklist §9 ทั้งชุด (17 ข้อ) ก่อน save — **ให้รัน `verify()` ทุกครั้งก่อนส่งงาน**
- **เมื่อสร้างไฟล์ใหม่ ให้เรียก `make_thai_safe(doc)` ทันทีหลังโหลดเทมเพลต** และใช้ `style_run()` กับ **ทุก** run ที่สร้าง
  (รายละเอียดอาการ/สาเหตุ/สูตรอยู่ใน §4.1) — นี่คือข้อผิดพลาดที่ตรวจไม่เจอด้วยสคริปต์รอบแรก แต่เห็นชัดเมื่อ render ภาพหน้า
- Python ที่ใช้: `C:\Users\jirathx\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`
  (มี `python-docx 1.2.0`, `lxml 6.1.3`, `Pillow`, `pandas`, `openpyxl`; ไม่ต้องติดตั้งเพิ่ม)
  → รันด้วย `-X utf8` เสมอ (ข้อความไทยในสคริปต์จะได้ไม่พัง)
- เครื่องมือ render/convert ของ session: `office_render` (ทำภาพตรวจหน้าตา), `office_convert` (PDF) จากสกิล `office`
- งานที่ต้องเรนเดอร์/ตรวจภาพ: ให้เรียก `office_render` เฉพาะเมื่อผู้ใช้ขอภาพ หรือเมื่อการแก้เป็นเรื่อง styling/ระยะ/แนวบรรทัด
  → ถ้าสกิล `office` ใช้ไม่ได้/ไม่มี MCP `office_render` ให้ใช้คู่สคริปต์ `render_docx_pages.ps1` + `render_pdf_pages.ps1` ใน §9 แทน

---

## 12. แหล่งอ้างอิงและหลักฐาน

**เอกสารฟอร์แมตต้นทาง (อ่านเพิ่มเมื่อต้องการรายละเอียดเต็ม):**

| ไฟล์ | เนื้อหา |
|---|---|
| `D:\_Work\Guidebook-RE\docs\word.md` (530 บรรทัด) | สเปกย่อ: page setup, heading matrix, caption, table, codebox, cover 18 ย่อหน้า, snippet python-docx, checklist 10 ข้อ |
| `D:\_Work\Guidebook-RE\docs\guidelines\word.md` (~3,194 บรรทัด) | มาสเตอร์ฉบับเต็ม: prohibitions, typography, tab rules, ZWSP, no-bullet, ตาราง, ภาพ/Mermaid, โค้ด/OMML, citation, §16 ระเบียบวิธีซ่อม 16 ข้อ, §17 Word MCP, §18 ลำดับแก้ไข 17 พาส, §19 มาตรฐานรูปเล่ม |
| `D:\_Work\Guidebook-RE\docs\guidelines\thai.md` | กฎภาษาไทยเชิงรูปแบบ: บุรุษที่ 3, ห้ามภาษาพูด, zero-emoji, คำทับศัพท์, caption/ตาราง, โครงสร้างบท |
| `D:\_Work\Guidebook-RE\docs\guidelines\paper.md`, `answer.md`, `format_raw.txt` | เกณฑ์วิชาการ/คำตอบผู้ตรวจ/ข้อความดิบจากข้อกำหนด |
| `D:\_Work\Guidebook-RE\AGENTS.md` | กฎโปรเจกต์ Guidebook-RE (pnpm/pnpx, YOLO26 เท่านั้น) |

**ไฟล์ `.docx` ที่วัดค่าจริง (ground truth):**

| ไฟล์ | ใช้ยืนยัน |
|---|---|
| `D:\_Work\Guidebook-RE\chapter-1-template.docx` | Normal/Heading1-3 style, tabs 851–1985, `defaultTabStop=720`, แท็บ `<w:tab/>`, Gantt `fill=404040`, borders `#BFBFBF` |
| `chapter-2-template.docx`, `chapter-3-template.docx` | โครงหน้าปก/บทเรียน, H3/H4 = Normal + แท็บ, สารบัญศึกษา |
| `chapter-1-ระบบอ่านค่ามาตรวัดน้ำด้วยปัญญาประดิษฐ์และคอมพิวเตอร์วิทัศน์.docx` | ไฟล์งานจริงที่รีวิวแล้ว: `titlePg`, `pgNumType start=1`, `header2` = PAGE right 16 pt, caption 16 pt หนา center, H3/H4 = Normal + 1/2 แท็บ, margin 2160/1440 |
| `docs\archive\Guidebook-WaterMeterOCR.docx` | code box `#F6F8FA` + palette GitHub Light (1F2328/0550AE/0A3069/6639BA), OMML 14 สมการ, TOC1-3 |
| `docs\archive\RE.docx`, `IT01.docx`, `Guidebook-22-9.docx` | เทียบเล่มรวม/เล่มก่อนหน้า (ค่าอาจยังไม่ผ่าน remediation) |

**ไฟล์ผลลัพธ์ที่ผลิตใน workspace นี้ (ใช้เป็นแม่แบบของฉบับ Renew):**

| ไฟล์ | สถานะ |
|---|---|
| `build_chapter1_renew.py` | สคริปต์สร้างบทที่ 1 ฉบับ Renew พร้อม `verify()` 17 ข้อ — **ต้นทางความจริงของสูตร §4.1** |
| `chapter-1-renew.docx` | บทที่ 1 ฉบับ Renew (สำเร็จ) — A4, มาสเตอร์ margin 2160/1440, TH Sarabun New ล้วน, ตารางที่ 1.1 Gantt |
| `chapter-1-renew.pdf` | ไฟล์ export จาก Word COM (10 หน้า) ใช้ตรวจรูปเล่ม |
| `render_docx_pages.ps1`, `render_pdf_pages.ps1` | สคริปต์ export PDF และ rasterise ภาพหน้า (§9) |

**วิธีวัดซ้ำ:** โหลด `.docx` ด้วย `python-docx`/`lxml` แล้วอ่าน `word/document.xml`, `word/styles.xml`,
`word/settings.xml`, `word/header*.xml` — ค่าที่ใช้ในไฟล์นี้เป็น twips/half-point/hex ทั้งหมด
(1 pt = 20 twips = 1/72″; 1″ = 1440 twips = 914400 EMU; 1 มม. = 36000 EMU)

**บทเรียนเชิงกระบวนการ (2026-12-09):** ตรวจด้วยสคริปต์ `verify()` อย่างเดียว **ไม่พอ** —
ข้อบกพร่องเรื่อง `rPr`/Thai Word Breaker (§4.1) ผ่าน checklist ทุกข้อเพราะไม่มีข้อไหนตรวจ run ของเนื้อหา
จึงต้อง **render ภาพหน้าจริงแล้วเปิดดูด้วยตาเทียบทุกครั้ง** เมื่อไฟล์เปลี่ยนโครงสร้างย่อหน้า/รันใหม่

---

*จัดทำโดย agent — ไฟล์นี้เป็นสัญญาการจัดฟอร์แมตของ workspace; ถ้าผู้ตรวจ/เจ้าของงานกำหนดค่าอื่น ให้ปรับตารางใน §2/§3/§7 และบันทึกเหตุผลไว้ในหัวข้อ §10*

---

## 11. กฎการพัฒนา Dashboard และ Web UI (อัปเดต 2026-12-13)

1. **สถาปัตยกรรมและพอร์ตหลัก:**
   - React Observability Dashboard (`dashboard/`) build ด้วย `pnpm build` ลง `src/water_meter_ocr/static/dashboard/` (`vite.config.ts` ตั้ง `base: "/"`)
   - FastAPI (`src/water_meter_ocr/api_fastapi.py`) เสิร์ฟ Dashboard ที่ `/` บนพอร์ต `5000` (`http://localhost:5000/`) โดย `/dashboard` และ `/dashboard/` จะ redirect ไปที่ `/` และ `run.bat` ตัวเลือก `[1]` รัน FastAPI บนพอร์ต `5000` เป็นค่าเริ่มต้น
2. **ภาษาและแบรนด์:**
   - ใช้ **ภาษาไทยล้วน** ใน UI พร้อมฟอนต์ `Prompt` (+ `Inter` และ `JetBrains Mono` `.num` สำหรับตัวเลขแบบ `tabular-nums`) — **ห้าม**ใช้ป้ายกำกับสองภาษาแบบมีวงเล็บ เช่น `Preview (ตัวอย่าง)` หรือ `ค่าจริง (GT)`
   - **Text Brand Only (No Icon Brand):** แถบข้างใช้ข้อความ `Water Meter OCR` (และ `OCR` เมื่อพับแถบ) ห้ามใส่กล่องไอคอนโลโก้
   - **ลด AI Slop:** ห้ามใส่เมนูที่ยังไม่เปิดใช้หรือปุ่มหลอก (disabled placeholder) และแสดงเฉพาะตัวชี้วัดและข้อมูลที่จำเป็นจริง
3. **หน้า `ทดสอบอ่านค่า` และ Benchmark:**
   - หน้า `ทดสอบอ่านค่า` **ไม่ต้องมีช่องกรอก API Key** ใน UI
   - รองรับทั้งอัปโหลดไฟล์ (`POST /api/v1/ocr/water-meter`), URL ภาพ (`POST /api/v1/ocr/water-meter/url`), ปุ่มตรวจสอบโมเดล (`POST /api/v1/model/validate`), และทดสอบ Benchmark ชุดข้อมูล `dataset/` พร้อมแถบ Config (`POST /api/v1/benchmark/validate`)
   - ทั้งส่วนอ่านค่า OCR และ Benchmark ต้องมีแถบสถานะ HTTP (`GET`/`POST`, URL, status, latency) และแท็บ **`HTTP & JSON`** แสดงรายละเอียดคำขอ, ส่วนหัวการตอบกลับ และข้อมูล JSON ตอบกลับเต็มรูปแบบ
4. **ความเสถียรของสัดส่วน UI:**
   - Grid ด้านบนในหน้า `ทดสอบอ่านค่า` ห้ามใช้ `flex-1 min-h-0` บีบความสูงเหนือ `BenchmarkPanel` (ป้องกันปุ่มล้นทับแถบ Config)
   - ใช้ `min-w-0`, `truncate`, `object-contain` สำหรับภาพตัวอย่าง และ `overflow-x-auto` สำหรับตาราง เพื่อไม่ให้สัดส่วน UI พังเมื่อผลลัพธ์ยาวหรือเปลี่ยนขนาดหน้าจอ
5. **การตรวจสอบก่อนส่งงาน:**
   - Frontend: `cd dashboard && pnpm typecheck && pnpm build`
   - Backend: `uv run pytest tests/test_api_fastapi.py tests/test_telemetry.py tests/test_telemetry_api.py tests/test_auth_devices.py -q`

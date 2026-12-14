"""Build "บทที่ 2 ฉบับ Renew" (.docx) from the canonical chapter-2 template.

Formatting contract: D:/_Work/Water-Meter-Renew/AGENT.md (takes precedence over Guidebook-RE/docs).
Content basis: D:/_Work/Guidebook-RE/docs/chapter-2-*.md updated to match real facts in
this workspace (apa7.md, docs/API_WORKFLOW_APA7.md, src/water_meter_ocr/, README.md).
"""
from __future__ import annotations

from pathlib import Path
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEMPLATE = Path(r"D:\_Work\Guidebook-RE\chapter-2-template.docx")
OUTPUT = Path(r"D:\_Work\Water-Meter-Renew\chapter-2-renew.docx")
DIAGRAMS = Path(r"D:\_Work\Water-Meter-Renew\docs\diagrams")

CONTENT: list[tuple[str, object]] = [
    ("h1br", ("บทที่ 2", "หลักการและทฤษฎีที่เกี่ยวข้อง")),

    ("h2", "2.1  แนวคิดที่เกี่ยวข้อง"),
    ("body", "การทำความเข้าใจบริบทการบริหารจัดการสาธารณูปโภคด้านน้ำประปาในปัจจุบันถือเป็นจุดเริ่มต้นสำคัญในการวิเคราะห์ปัญหาและข้อจำกัดของระบบงานเดิม เพื่อให้สามารถออกแบบระบบคอมพิวเตอร์ที่เข้ามาทดแทนได้อย่างตรงจุดและมีประสิทธิภาพ"),

    ("h3", "2.1.1  บริบทและกระบวนการทำงานของระบบงานเดิม"),
    ("body", "ในบริบทการบริหารจัดการสาธารณูปโภคด้านน้ำประปาของประเทศไทย ทั้งในเขตพื้นที่การประปานครหลวง การประปาส่วนภูมิภาค และองค์กรปกครองส่วนท้องถิ่น กระบวนการจัดเก็บข้อมูลปริมาตรการใช้น้ำยังคงต้องพึ่งพาแรงงานมนุษย์ในการออกเดินสำรวจภาคสนามตามรอบระยะเวลาที่กำหนด (การประปานครหลวง, 2535, 2566; Salomon et al., 2022) ซึ่งประกอบด้วย 4 ขั้นตอนหลัก ดังนี้"),
    ("li2", "(1) การเดินทางสำรวจตามเส้นทาง (Route Patrol) พนักงานเดินทางเข้าสู่พื้นที่ติดตั้งมาตรวัดน้ำบริเวณหน้าบ้าน ฝังใต้ดิน หรือภายในรั้วสถานที่"),
    ("li2", "(2) การกวาดสายตาและอ่านตัวเลข (Visual Inspection) พนักงานเพ่งมองชุดล้อตัวเลขกลไกผ่านกระจกหน้าปัดท่ามกลางฝุ่นละออง ไอน้ำ หรือแสงสะท้อน"),
    ("li2", "(3) การป้อนข้อมูลลงอุปกรณ์พกพา (Manual Data Entry) พนักงานบันทึกตัวเลขที่อ่านได้ลงในอุปกรณ์พกพาหรือสมาร์ตโฟน ซึ่งเป็นจุดเสี่ยงต่อการพิมพ์ผิด"),
    ("li2", "(4) การออกใบแจ้งหนี้ค่าน้ำประปา (Bill Printing) อุปกรณ์พกพาคำนวณค่าน้ำและพิมพ์ใบแจ้งหนี้ส่งมอบให้ผู้ใช้น้ำ ณ จุดติดตั้ง"),

    ("h3", "2.1.2  ปัญหาและข้อจำกัดของระบบงานเดิม"),
    ("body", "จากกระบวนการทำงานแบบดั้งเดิม ส่งผลให้เกิดข้อจำกัดและปัญหาสำคัญในหลายมิติ ดังแสดงการวิเคราะห์เปรียบเทียบในตารางที่ 2.1"),
    ("caption", "ตารางที่ 2.1 การวิเคราะห์มิติปัญหาและข้อจำกัดของระบบการอ่านค่ามาตรวัดน้ำเดิม"),
    ("table", {
        "widths_in": [1.25, 1.55, 1.50, 1.50],
        "headers": ["มิติการวิเคราะห์", "ปัญหาและข้อจำกัด", "สาเหตุเชิงสภาพแวดล้อม", "ผลกระทบต่อระบบงาน"],
        "rows": [
            ["ความถูกต้องของข้อมูล", "ความผิดพลาดจากการอ่านตัวเลขผิด", "ความเหนื่อยล้า แสงน้อย แสงสะท้อน ฝ้าไอน้ำ หรือฝุ่นบดบังหน้าปัด", "เกิดข้อร้องเรียน ค่าน้ำคลาดเคลื่อน และต้องส่งเจ้าหน้าที่ตรวจซ้ำ"],
            ["ต้นทุนการดำเนินงาน", "ค่าใช้จ่ายแรงงานและอุปกรณ์สูง", "ต้องจ้างพนักงานจำนวนมากและจัดซื้ออุปกรณ์พกพาเฉพาะทาง", "ต้นทุนต่อหน่วยการจัดเก็บข้อมูลสูงและมีค่าบำรุงรักษาต่อเนื่อง"],
            ["ความครอบคลุมพื้นที่", "เข้าถึงมาตรวัดน้ำบางจุดไม่ได้", "ประตูรั้วปิดล็อก มีสิ่งกีดขวาง หรือน้ำท่วมขังบริเวณจุดติดตั้ง", "ข้อมูลขาดช่วง ต้องประมาณค่าเฉลี่ยย้อนหลังทำให้บัญชีคลาดเคลื่อน"],
            ["ความปลอดภัยภาคสนาม", "ความเสี่ยงต่ออันตรายของเจ้าหน้าที่", "การก้มเงยในพื้นที่แคบ อากาศร้อน สัตว์มีพิษ และอุบัติเหตุจราจร", "อัตราการลาออกสูง ส่งผลต่อความต่อเนื่องในการจัดเก็บข้อมูล"],
        ],
    }),
    ("source", "ที่มา: สังเคราะห์จากรายงานประจำปี (การประปานครหลวง, 2566) และ Salomon และคณะ (2022)"),

    ("h3", "2.1.3  แนวคิดการอ่านค่ามาตรวัดน้ำอัตโนมัติ"),
    ("body", "แนวคิดการอ่านค่ามาตรวัดน้ำอัตโนมัติ (Automated Meter Reading: AMR) พัฒนาขึ้นเพื่อลดการพึ่งพาแรงงานมนุษย์และเพิ่มความแม่นยำในการจัดเก็บข้อมูล โดยจำแนกได้เป็น 2 แนวทางหลัก ดังนี้"),
    ("li2", "(1) ระบบมิเตอร์อัจฉริยะแบบฝังตัวเซนเซอร์ (IoT-based Smart Water Meter) ต้องจัดซื้อและเปลี่ยนตัวเรือนมิเตอร์ใหม่ทั้งหมดที่มีโมดูลสื่อสารไร้สาย ส่งผลให้มีต้นทุนการลงทุนสูง"),
    ("li2", "(2) ระบบอ่านค่ามาตรวัดน้ำอัตโนมัติด้วยภาพถ่าย (Camera-based Vision AMR) ประยุกต์ใช้กล้องถ่ายภาพหรือสมาร์ตโฟนถ่ายภาพหน้าปัดแล้วประมวลผลด้วยปัญญาประดิษฐ์ ทำให้ใช้งานร่วมกับมาตรวัดน้ำกลไกเดิมได้ทันทีโดยไม่ต้องเปลี่ยนตัวเรือนมิเตอร์"),

    ("h2", "2.2  ทฤษฎีและหลักการพื้นฐานที่เกี่ยวข้อง"),
    ("body", "การพัฒนาระบบอ่านค่ามาตรวัดน้ำอัตโนมัติให้มีความแม่นยำและทนทานต่อสภาพแวดล้อมจริง อาศัยรากฐานทางทฤษฎีด้านคอมพิวเตอร์วิทัศน์ การประมวลผลภาพดิจิทัล และการเรียนรู้เชิงลึก ดังรายละเอียดต่อไปนี้"),

    ("h3", "2.2.1  คอมพิวเตอร์วิทัศน์และการรู้จำตัวเลขจากภาพ"),
    ("body", "คอมพิวเตอร์วิทัศน์ (Computer Vision) มุ่งเน้นการพัฒนาขั้นตอนวิธีให้ระบบคอมพิวเตอร์ตีความและสกัดสารสนเทศจากภาพดิจิทัลได้อัตโนมัติ (Laroca et al., 2021) เอนจิน OCR แบบดั้งเดิมมักล้มเหลวเมื่อภาพมีแสงสะท้อน ขอบตัวเลขไม่สม่ำเสมอ หรือลูกล้อกำลังหมุนกึ่งกลางหลัก โครงงานนี้จึงเลือกใช้แบบจำลองตรวจจับวัตถุขั้นตอนเดียว (Single-stage Object Detector) เพื่อระบุพิกัดและคลาสตัวเลขอารบิก 0–9 โดยตรง"),

    ("h3", "2.2.2  การประมวลผลภาพดิจิทัลและการแยกสีตามมาตรฐาน OIML R 49-1"),
    ("body", "ก่อนส่งภาพเข้าสู่แบบจำลองหลัก ระบบดำเนินการปรับทิศภาพตามข้อมูลส่วนหัว EXIF เพื่อรองรับภาพจากกล้องสมาร์ตโฟน จากนั้นตรวจสอบคุณภาพภาพนำเข้าด้วยความแปรปรวนของระดับสีเทาตามมาตรฐาน ITU-R BT.601 และความคมชัดด้วยค่าความแปรปรวนของตัวดำเนินการลาปลาซ (Laplacian Variance; Pech-Pacheco et al., 2000) ดังสมการแปลงระดับสีเทา สำหรับการแยกหน่วยลูกบาศก์เมตรออกจากหน่วยลิตรตามมาตรฐานสากล OIML R 49-1 (International Organization of Legal Metrology, 2024) ระบบผสานการคัดกรองสีแดงในปริภูมิสี HSV (Rodríguez et al., 2014) ร่วมกับช่องสัญญาณคู่สีตรงข้าม a* ในปริภูมิสี CIELAB (Alfraheed, 2024) และการปรับฐานอ้างอิงสีแบบปรับตามภาพเพื่อลดผลกระทบจากเงาอุ่นและแสงสะท้อน ดังแสดงในภาพที่ 2.1"),
    ("eq", "Grayscale = 0.299R + 0.587G + 0.114B"),
    ("figure", "fig2_1_colorspace.png"),
    ("caption", "ภาพที่ 2.1 แผนภาพเปรียบเทียบปริภูมิสีและการสกัดคุณลักษณะของภาพดิจิทัล"),
    ("source", "ที่มา: สังเคราะห์และจัดทำโดยผู้จัดทำ (2569)"),

    ("h3", "2.2.3  สถาปัตยกรรมตรวจจับวัตถุ YOLO26 และการจัดกลุ่มช่องลูกล้อ"),
    ("body", "แบบจำลอง YOLO26 (Ultralytics, 2026) เป็นโครงข่ายตรวจจับวัตถุขั้นตอนเดียวแบบไม่ต้องพึ่งพาขั้นตอน Non-Maximum Suppression (NMS-free) ประกอบด้วยโครงข่ายแกนหลัก (Backbone) คอโครงข่ายผสานคุณลักษณะหลายสเกล (Neck) และหัวตรวจจับที่ทำนายพิกัดและคลาสตัวเลขพร้อมกัน ดังแสดงในภาพที่ 2.2 สำหรับปัญหาลูกล้อตัวเลขหมุนค้างกึ่งกลางหลัก (Liao et al., 2019; Martinelli et al., 2023) ระบบใช้วิธีจัดกลุ่มกรอบตัวเลขที่ซ้อนทับกันตามแกนหลักด้วยสัดส่วนการซ้อนทับขั้นต่ำ (Intersection over Minimum: IoM) และเลือกกรอบที่มีค่าความเชื่อมั่นสูงสุดเป็นตัวแทนของแต่ละช่องลูกล้อ"),
    ("figure", "fig2_2_yolo26.png"),
    ("caption", "ภาพที่ 2.2 แผนภาพสถาปัตยกรรมโครงข่ายประสาทเทียมตรวจจับวัตถุ YOLO26"),
    ("source", "ที่มา: ดัดแปลงและสังเคราะห์ตามมาตรฐาน (Ultralytics, 2026)"),

    ("h3", "2.2.4  แบบจำลองพื้นฐานวิชัน-ภาษา SigLIP 2 และการคัดกรองแบบศูนย์ตัวอย่าง"),
    ("body", "แบบจำลอง SigLIP 2 (Tschannen et al., 2025) พัฒนาต่อยอดจาก CLIP โดยเปลี่ยนฟังก์ชันสูญเสียเป็น Sigmoid Loss ที่คำนวณความสอดคล้องระหว่างเวกเตอร์ภาพและข้อความแบบอิสระต่อกัน ทำให้คัดกรองภาพแบบศูนย์ตัวอย่าง (Zero-shot Classification) ได้แม่นยำ ดังสมการการสูญเสียแบบไซก์มอยด์และกระบวนการทำงานในภาพที่ 2.3 ในระบบนี้ Stage 1 ใช้กลไกส่วนต่างสัมพัทธ์ (Relative Margin) ระหว่างกลุ่มข้อความเชิงบวกของมาตรวัดน้ำและข้อความเชิงลบ เพื่อปฏิเสธภาพที่ไม่ใช่มาตรวัดน้ำตั้งแต่หน้าด่านคัดกรอง"),
    ("eq", "L_SigLIP = − Σ_i Σ_j log σ( z_ij (v_iᵀ t_j + b) )"),
    ("figure", "fig2_3_siglip2.png"),
    ("caption", "ภาพที่ 2.3 แผนภาพกระบวนการทำงานของแบบจำลองวิชัน-ภาษา SigLIP 2 ในลักษณะ Zero-shot Gatekeeper"),
    ("source", "ที่มา: สังเคราะห์ตามแนวคิดของ Tschannen และคณะ (2025)"),

    ("h3", "2.2.5  การประมาณมุมเอียงและแก้ไขภาพเอียงในระนาบ"),
    ("body", "การจัดกลุ่มช่องลูกล้อสมมติให้แถวตัวเลขวางตัวขนานกับแกนภาพ โครงงานนี้จึงดัดแปลงแนวคิดการประมาณมุมเอียงและการหมุนภาพกลับให้ตรงจากงานวิจัยของ Alves และคณะ (2026) โดยประมาณมุมเอียงจากความชันของเส้นตรงที่ลากผ่านจุดศูนย์กลางกรอบตัวเลขที่ตรวจพบ และใช้การค้นหามุมจากโปรไฟล์การฉายภาพในกรณีที่พบตัวเลขน้อยกว่าสามกรอบ รวมถึงรองรับการจับคู่แม่แบบด้วย TM_CCORR ที่ปรับมาตรฐานด้วยค่า L2 และเติมขอบภาพแบบ BORDER_REPLICATE เพื่อกำจัดมุมมืดหลังการหมุน"),

    ("h2", "2.3  เทคโนโลยีและเครื่องมือที่ใช้ในการพัฒนา"),
    ("body", "การพัฒนาระบบอ่านค่ามาตรวัดน้ำอัตโนมัติเลือกใช้ชุดเครื่องมือและไลบรารีมาตรฐานทางวิศวกรรมซอฟต์แวร์และปัญญาประดิษฐ์ ดังนี้"),

    ("h3", "2.3.1  ซอฟต์แวร์ ไลบรารี และกรอบงานพัฒนา"),
    ("body", "เครื่องมือซอฟต์แวร์ทั้งหมดที่ใช้ในการพัฒนา บริการเว็บ แดชบอร์ด และการทดสอบระบบ แสดงรายละเอียดดังตารางที่ 2.2"),
    ("caption", "ตารางที่ 2.2 รายละเอียดซอฟต์แวร์ ไลบรารี และเครื่องมือที่ใช้ในการพัฒนาโครงงาน"),
    ("table", {
        "widths_in": [1.45, 0.90, 1.55, 1.90],
        "headers": ["เครื่องมือ / ซอฟต์แวร์", "เวอร์ชัน", "บทบาทหน้าที่ในระบบ", "เหตุผลเชิงวิศวกรรม"],
        "rows": [
            ["Python และ uv", "3.11+ / uv", "ภาษาหลักและตัวจัดการสภาพแวดล้อม", "นิเวศไลบรารี AI ครบถ้วนและจัดการ Lockfile แม่นยำ"],
            ["PyTorch", "2.x", "เฟรมเวิร์กการเรียนรู้เชิงลึก", "รองรับการคำนวณเทนเซอร์บนทั้ง CPU และ CUDA GPU"],
            ["Ultralytics YOLO26", "8.x+", "ตรวจจับและระบุตำแหน่งตัวเลข 0–9", "แบบจำลองขั้นตอนเดียวแบบ NMS-free ความเร็วสูง"],
            ["Hugging Face Transformers", "4.x+", "ประมวลผลแบบจำลอง SigLIP 2", "รองรับ Zero-shot Classification คัดกรองภาพนำเข้า"],
            ["OpenCV และ Pillow", "4.x / 11.x", "ปรับทิศ EXIF แยกสี และหมุนภาพตรง", "จัดการปริภูมิสี HSV/CIELAB และคำนวณมุมเอียงรวดเร็ว"],
            ["FastAPI และ Uvicorn", "0.115+", "ให้บริการ REST API หลัก", "รองรับ Asynchronous I/O และสร้าง OpenAPI อัตโนมัติ"],
            ["React, TypeScript และ Vite", "19 / 5.x / 6.x", "แดชบอร์ดสังเกตการณ์และทดสอบ", "จัดการแพ็กเกจด้วย pnpm เสิร์ฟเป็น Static ผ่านพอร์ต 5000"],
            ["SQLite", "3.x", "จัดเก็บ Telemetry และ API Keys", "ฐานข้อมูลฝังตัวสำหรับ Trace, SLO และอุปกรณ์ Edge"],
            ["Flask", "3.x", "ตัวปรับต่อ WSGI แบบย้อนหลัง", "รองรับการเชื่อมต่อกับระบบ Python แบบเดิม"],
            ["pytest", "9.x", "ทดสอบอัตโนมัติฝั่ง Backend", "ครอบคลุมหน่วยย่อยและ API รวม 124 รายการ"],
        ],
    }),
    ("source", "ที่มา: รวบรวมจากโครงสร้างโค้ดจริงของโครงงาน (2569)"),

    ("h3", "2.3.2  ฮาร์ดแวร์และสภาพแวดล้อมการประมวลผล"),
    ("body", "สภาพแวดล้อมฮาร์ดแวร์ในการพัฒนาและการทดสอบประกอบด้วยเครื่องคอมพิวเตอร์พัฒนา (หน่วยประมวลผลกลาง 6 คอร์ 12 เทรด สถาปัตยกรรม Zen 4, หน่วยความจำหลัก 16 กิกะไบต์ DDR5, และหน่วยประมวลผลกราฟิก 4 กิกะไบต์ GDDR6) ร่วมกับการทดสอบบนหน่วยประมวลผลกลางทั่วไปและการทดสอบสมรรถนะบน GPU ผ่านคลาวด์เพื่อประเมินความหน่วงจริงของการอนุมานผล"),

    ("h2", "2.4  งานวิจัยและผลงานที่เกี่ยวข้อง"),
    ("body", "จากการทบทวนงานวิจัยด้านการอ่านค่ามาตรวัดน้ำและมาตรวัดเชิงกลด้วยคอมพิวเตอร์วิทัศน์ สามารถสังเคราะห์เปรียบเทียบสถาปัตยกรรม จุดเด่น และข้อจำกัดของงานวิจัยสำคัญได้ดังตารางที่ 2.3"),
    ("caption", "ตารางที่ 2.3 ตารางสังเคราะห์เปรียบเทียบงานวิจัยที่เกี่ยวข้อง"),
    ("table", {
        "widths_in": [1.15, 1.20, 1.15, 1.15, 1.15],
        "headers": ["งานวิจัย (ปี)", "สถาปัตยกรรมหลัก", "จุดเด่น", "ข้อจำกัด", "การประยุกต์ในโครงงานนี้"],
        "rows": [
            ["Laroca et al. (2021)", "Two-stage Detection + OCR", "ทนทานต่อสภาพแวดล้อมจริงและกำหนดเกณฑ์วัดผล", "ยังไม่มีกลไกคัดกรองภาพที่ไม่ใช่มาตรวัดน้ำ", "ใช้แนวคิดสองขั้นตอนและตัวชี้วัดระดับหลักและมิเตอร์"],
            ["Liao et al. (2019)", "Deep Detector + Spatial Rules", "แก้ปัญหาลูกล้อหมุนกึ่งกลางหลักได้ตรงจุด", "เน้นภาพหน้าตรงและไม่แยกสีหลักทศนิยม", "ประยุกต์จัดกลุ่มช่องลูกล้อด้วยค่า IoM ตามแกนหลัก"],
            ["Liang et al. (2022)", "เปรียบเทียบ Faster R-CNN, SSD, YOLO", "พิสูจน์ว่าตัวตรวจจับขั้นตอนเดียวเร็วและแม่นยำ", "ไม่ครอบคลุมการแก้ไขภาพเอียงในระนาบ", "เลือกใช้ YOLO26 แบบขั้นตอนเดียวที่ไม่ต้องใช้ NMS"],
            ["Salomon et al. (2022)", "Fast-YOLO + Angle Regression", "อ่านค่าหน้าปัดและเข็มในสภาพไม่ควบคุมได้ดี", "เน้นมาตรวัดเข็มและต้องใช้ทรัพยากรประมวลผลสูง", "รองรับการกลับลำดับหลักเมื่อภาพกลับหัวตามตำแหน่งทศนิยม"],
            ["Martinelli et al. (2023)", "Lightweight Real-time Detector", "ทำงานเร็วบนอุปกรณ์จริงในระบบประปา", "ไม่ได้แยกหลักดำและหลักแดงตาม OIML", "เสริมแนวคิด IoM และการคัดเลือกความเชื่อมั่นสูงสุด"],
            ["Nguyen Van et al. (2025)", "Two-stage + Color-aware Parsing", "แยกหลักดำลูกบาศก์เมตรและหลักแดงลิตรชัดเจน", "ต้องใช้ข้อมูลฝึกสอนแยกสีจำนวนมาก", "ใช้การแยกสีแบบไม่ฝึกสอนเพิ่มด้วย HSV และ CIELAB a*"],
            ["Syahfahlevi et al. (2026)", "YOLO-OCR Color-aware", "ป้องกันความผิดพลาดข้ามหลัก 1,000 เท่า", "ต้องฝึกโมเดลเฉพาะสำหรับสีหลักทศนิยม", "ใช้การแยกสี HSV ร่วมกับ CIELAB a* แบบปรับฐานตามภาพ"],
            ["Rodríguez et al. (2014) และ Alfraheed (2024)", "HSV Dual-range + CIELAB a*", "ทนแสงสะท้อนและเงาอุ่นบนหน้าปัด", "ต้องกำหนดขอบเขตสีให้เหมาะกับหน้าปัด", "ผสาน HSV กับ CIELAB a* แยกหลักดำและแดงตาม OIML R 49-1"],
            ["Tschannen et al. (2025)", "SigLIP 2 Vision-Language", "จำแนกภาพแบบศูนย์ตัวอย่างด้วย Sigmoid Loss", "ยังไม่มีเกณฑ์ปฏิเสธเฉพาะหน้าปัดน้ำ", "ใช้เป็น Stage 1 Gatekeeper ด้วยเกณฑ์ Relative Margin"],
            ["Radyhin (2023)", "U-Net + Faster R-CNN", "เป็นต้นแบบสถาปัตยกรรมสองขั้นตอนใน GitHub", "ความหน่วงสูงจาก U-Net และ Faster R-CNN", "แทนที่ด้วย SigLIP 2 และ YOLO26 เพื่อลดความหน่วง"],
            ["Alves et al. (2026)", "OpenCV Template Matching", "ประมาณมุมเอียงในระนาบได้อย่างเป็นระบบ", "ต้องมีภาพแม่แบบและเกิดมุมมืดที่ขอบภาพ", "ใช้เส้นตรงจากกล่องตัวเลขและ BORDER_REPLICATE"],
            ["โครงงานนี้ (2569)", "SigLIP 2 + Rotation + YOLO26", "ครบทั้งคัดกรอง แก้เอียง แยกสี และ API/Dashboard", "จำกัดเฉพาะมาตรวัดน้ำชนิดลูกล้อตัวเลข", "บูรณาการครบวงจรพร้อมระบบสังเกตการณ์และ Edge Auth"],
        ],
    }),
    ("source", "ที่มา: สังเคราะห์จากบรรณานุกรมของโครงงาน (ดูเอกสาร apa7.md)"),

    ("h2", "2.5  สรุปท้ายบท"),
    ("body", "จากการทบทวนหลักการ ทฤษฎี และงานวิจัยที่เกี่ยวข้อง สรุปได้ว่าระบบอ่านค่ามาตรวัดน้ำอัตโนมัติในสภาพแวดล้อมจริงต้องบูรณาการกลไกการทำงาน 4 ส่วนหลัก ได้แก่"),
    ("li2", "(1) การคัดกรองคุณภาพและประเภทภาพนำเข้า ด้วยการตรวจความละเอียด ความแปรปรวนระดับสีเทา Laplacian Blur และการจำแนกแบบศูนย์ตัวอย่างด้วย SigLIP 2 ร่วมกับเกณฑ์ส่วนต่างสัมพัทธ์"),
    ("li2", "(2) การปรับภาพเอียงในระนาบ ด้วยการประมาณมุมเอียงจากจุดศูนย์กลางกรอบตัวเลขหรือโปรไฟล์การฉายภาพตามแนวทางของ Alves และคณะ (2026)"),
    ("li2", "(3) การตรวจจับและประกอบค่าตามมาตรฐาน OIML R 49-1 ด้วย YOLO26 การจัดกลุ่มช่องลูกล้อด้วยค่า IoM และการแยกหลักดำและหลักแดงด้วย HSV ร่วมกับ CIELAB a*"),
    ("li2", "(4) การให้บริการระดับองค์กร ด้วย FastAPI, SQLite Telemetry, การยืนยันตัวตนอุปกรณ์ปลายทางด้วย API Key และแดชบอร์ดสังเกตการณ์ภาษาไทยบนพอร์ต 5000"),

    ("h2", "2.6  เอกสารอ้างอิง"),
    ("body", "การประปานครหลวง. (2535). คู่มือการอ่านมาตรวัดน้ำและการจัดเก็บข้อมูลภาคสนาม. กรุงเทพมหานคร: การประปานครหลวง."),
    ("body", "การประปานครหลวง. (2566). รายงานประจำปี 2566 การประปานครหลวง. กรุงเทพมหานคร: การประปานครหลวง."),
    ("body", "Alfraheed, M. (2024). Computer vision-based method for digitizing the surface of the dial instrument and tracking the pointer's movement. Jordan Journal of Electrical Engineering, 10(3), 397–414. https://doi.org/10.5455/jjee.204-1700170952"),
    ("body", "Alves, T. S., Costa, J. B., Dutra, Y. B., Melo, T. E., Printes, A. L., & Torné, I. G. (2026). Robust battery rotation estimation for industrial robotics using OpenCV and template matching. In Y. Iano et al. (Eds.), Proceedings of the 11th Brazilian Technology Symposium (BTSym'25) (pp. 51–60). Springer Nature Switzerland. https://doi.org/10.1007/978-3-032-24262-4_6"),
    ("body", "International Organization of Legal Metrology. (2024). Water meters for cold potable water and hot water: Part 1. Metrological and technical requirements (OIML R 49-1:2024). https://www.oiml.org/"),
    ("body", "Laroca, R., Araujo, A. B., Zanlorensi, L. A., de Almeida, E. C., & Menotti, D. (2021). Towards image-based automatic meter reading in unconstrained scenarios: A robust and efficient approach. IEEE Access, 9, 67569–67584. https://doi.org/10.1109/ACCESS.2021.3077415"),
    ("body", "Liang, Y., Liao, Y., Li, S., Wang, Y., & Chen, X. (2022). Research on water meter reading recognition based on deep learning. Scientific Reports, 12(1), Article 13248. https://doi.org/10.1038/s41598-022-17255-3"),
    ("body", "Liao, S., Zhou, P., Wang, L., & Su, S. (2019). Reading digital numbers of water meter with deep learning based object detector. In Pattern Recognition and Computer Vision (PRCV 2019), Lecture Notes in Computer Science (Vol. 11858, pp. 280–291). Springer. https://doi.org/10.1007/978-3-030-31726-3_24"),
    ("body", "Martinelli, F., Mercaldo, F., & Santone, A. (2023). Water meter reading for smart grid monitoring. Sensors, 23(1), Article 75. https://doi.org/10.3390/s23010075"),
    ("body", "Nguyen Van, B., Hoang Nguyen, A., Tran-Trung, K., Ho Huong, T., Duong Thi Hong, H., Nguyen Trung, H., & Truong Hoang, V. (2025). Water meter reading based on text recognition techniques and deep learning. IEEE Access, 13, 41422–41434. https://doi.org/10.1109/ACCESS.2025.3547225"),
    ("body", "Pech-Pacheco, J. L., Cristóbal, G., Chamorro-Martínez, J., & Fernández-Valdivia, J. (2000). Diatom autofocusing in brightfield microscopy: A comparative study. Proceedings 15th International Conference on Pattern Recognition (ICPR 2000), 3, 314–317. https://doi.org/10.1109/ICPR.2000.903548"),
    ("body", "Radyhin, A. (2023). OCR-Water-Meter: Reading water meter values using deep learning [Source code repository]. GitHub. https://github.com/Andrii-Radyhin/OCR-Water-Meter"),
    ("body", "Rodríguez, M., Berdugo, G., Jabba, D., Calle, M., & Jimeno, M. (2014). HD_MR: A new algorithm for number recognition in electrical meters. Turkish Journal of Electrical Engineering & Computer Sciences, 22(1), 87–96. https://doi.org/10.3906/elk-1202-34"),
    ("body", "Salomon, G., Laroca, R., & Menotti, D. (2022). Image-based automatic dial meter reading in unconstrained scenarios. Measurement, 204, Article 112025. https://doi.org/10.1016/j.measurement.2022.112025"),
    ("body", "Syahfahlevi, F. A., Sudianto, S., & Sa'adah, A. (2026). Enhancing water meter digit recognition using YOLO-OCR. Engineering, Technology & Applied Science Research, 16(3), 34838–34846. https://doi.org/10.48084/etasr.17291"),
    ("body", "Tschannen, M., Zhai, X., Beyer, L., Mustafa, B., Haris, M., & Houlsby, N. (2025). SigLIP 2: Multilingual vision-language encoders with improved semantic understanding, localization, and dense features (arXiv:2502.14786). arXiv. https://doi.org/10.48550/arXiv.2502.14786"),
]


def add_tabs(p, n: int) -> None:
    if n <= 0:
        return
    r = p.add_run()
    style_run(r)
    for _ in range(n):
        r._element.append(OxmlElement("w:tab"))


def set_spacing(p, before_pt: float | None = None, after_pt: float | None = None,
                line_twips: int = 240, keep_next: bool = False) -> None:
    pPr = p._element.get_or_add_pPr()
    sp = pPr.find(qn("w:spacing"))
    if sp is None:
        sp = OxmlElement("w:spacing")
        pPr.append(sp)
    if before_pt is not None:
        sp.set(qn("w:before"), str(int(before_pt * 20)))
    if after_pt is not None:
        sp.set(qn("w:after"), str(int(after_pt * 20)))
    sp.set(qn("w:line"), str(line_twips))
    sp.set(qn("w:lineRule"), "auto")
    if keep_next and pPr.find(qn("w:keepNext")) is None:
        pPr.append(OxmlElement("w:keepNext"))


def zero_indent(p) -> None:
    pPr = p._element.get_or_add_pPr()
    ind = pPr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        pPr.append(ind)
    for attr in ("left", "right", "firstLine", "hanging"):
        ind.set(qn(f"w:{attr}"), "0")


def style_run(run, size_pt: float | None = None, bold: bool | None = None,
              italic: bool | None = None) -> None:
    rPr = run._element.get_or_add_rPr()
    rf = OxmlElement("w:rFonts")
    for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
        rf.set(qn(f"w:{attr}"), "TH Sarabun New")
    rPr.append(rf)
    if bold:
        rPr.append(OxmlElement("w:b"))
        rPr.append(OxmlElement("w:bCs"))
    if italic:
        rPr.append(OxmlElement("w:i"))
        rPr.append(OxmlElement("w:iCs"))
    if size_pt is not None:
        val = str(int(size_pt * 2))
        for tag in ("w:sz", "w:szCs"):
            el = OxmlElement(tag)
            el.set(qn("w:val"), val)
            rPr.append(el)
    rPr.append(OxmlElement("w:cs"))
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "th-TH")
    lang.set(qn("w:bidi"), "th-TH")
    rPr.append(lang)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "000000")
    rPr.append(color)


def patch_styles(doc: Document) -> None:
    """Ensure Normal/Heading1/Heading2 and docDefaults use TH Sarabun New + th-TH."""
    styles_el = doc.styles._element
    for lang in styles_el.findall(f".//{W}lang"):
        lang.set(qn("w:val"), "th-TH")
        lang.set(qn("w:bidi"), "th-TH")
    for rf in styles_el.findall(f".//{W}rFonts"):
        for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
            rf.set(qn(f"w:{attr}"), "TH Sarabun New")

    normal = doc.styles["Normal"]._element
    pPr = normal.find(qn("w:pPr"))
    if pPr is None:
        pPr = OxmlElement("w:pPr")
        normal.append(pPr)
    sp = pPr.find(qn("w:spacing"))
    if sp is None:
        sp = OxmlElement("w:spacing")
        pPr.append(sp)
    sp.set(qn("w:after"), "0")
    sp.set(qn("w:line"), "240")
    sp.set(qn("w:lineRule"), "auto")
    jc = pPr.find(qn("w:jc"))
    if jc is None:
        jc = OxmlElement("w:jc")
        pPr.append(jc)
    jc.set(qn("w:val"), "thaiDistribute")


def set_cell_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = tblPr.find(qn("w:tblBorders"))
    if borders is not None:
        tblPr.remove(borders)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "BFBFBF")
        borders.append(el)
    tblPr.append(borders)


def add_table(doc: Document, spec: dict) -> None:
    headers: list[str] = spec["headers"]
    rows: list[list[str]] = spec["rows"]
    widths: list[float] = spec["widths_in"]
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_cell_borders(table)

    def _fill_row(row_obj, values: list[str], is_header: bool) -> None:
        trPr = row_obj._tr.get_or_add_trPr()
        if is_header:
            trPr.append(OxmlElement("w:tblHeader"))
        trPr.append(OxmlElement("w:cantSplit"))
        for idx, text in enumerate(values):
            cell = row_obj.cells[idx]
            cell.width = Inches(widths[idx])
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if is_header else WD_ALIGN_PARAGRAPH.LEFT
            zero_indent(p)
            set_spacing(p, before_pt=2 if is_header else 1, after_pt=2 if is_header else 1, line_twips=220)
            r = p.add_run(text)
            style_run(r, size_pt=14, bold=is_header)

    _fill_row(table.rows[0], headers, is_header=True)
    for row_idx, row_vals in enumerate(rows, start=1):
        _fill_row(table.rows[row_idx], row_vals, is_header=False)


def build() -> None:
    doc = Document(str(TEMPLATE))
    patch_styles(doc)

    # Clear template sample paragraphs while preserving sectPr
    body = doc._body._body
    for child in list(body):
        if child.tag != qn("w:sectPr"):
            body.remove(child)

    for kind, payload in CONTENT:
        if kind == "h1br":
            line1, line2 = payload  # type: ignore[misc]
            p = doc.add_paragraph(style="Heading 1")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            zero_indent(p)
            set_spacing(p, before_pt=0, after_pt=12, line_twips=240, keep_next=True)
            r1 = p.add_run(line1)
            style_run(r1, size_pt=20, bold=True)
            br = p.add_run()
            style_run(br, size_pt=20, bold=True)
            br._element.append(OxmlElement("w:br"))
            r2 = p.add_run(line2)
            style_run(r2, size_pt=20, bold=True)

        elif kind == "h2":
            p = doc.add_paragraph(style="Heading 2")
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            zero_indent(p)
            set_spacing(p, before_pt=8, after_pt=4, line_twips=240, keep_next=True)
            r = p.add_run(str(payload))
            style_run(r, size_pt=18, bold=True)

        elif kind == "h3":
            p = doc.add_paragraph(style="Normal")
            zero_indent(p)
            set_spacing(p, before_pt=6, after_pt=2, line_twips=240, keep_next=True)
            add_tabs(p, 1)
            r = p.add_run(str(payload))
            style_run(r, size_pt=16, bold=False)

        elif kind == "body":
            p = doc.add_paragraph(style="Normal")
            zero_indent(p)
            set_spacing(p, after_pt=0, line_twips=240)
            add_tabs(p, 1)
            r = p.add_run(str(payload))
            style_run(r, size_pt=16, bold=False)

        elif kind == "li2":
            p = doc.add_paragraph(style="Normal")
            zero_indent(p)
            set_spacing(p, after_pt=0, line_twips=240)
            add_tabs(p, 2)
            r = p.add_run(str(payload))
            style_run(r, size_pt=16, bold=False)

        elif kind == "eq":
            p = doc.add_paragraph(style="Normal")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            zero_indent(p)
            set_spacing(p, before_pt=4, after_pt=4, line_twips=240)
            r = p.add_run(str(payload))
            style_run(r, size_pt=16, bold=False)

        elif kind == "figure":
            p = doc.add_paragraph(style="Normal")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            zero_indent(p)
            set_spacing(p, before_pt=6, after_pt=4, line_twips=240, keep_next=True)
            r = p.add_run()
            r.add_picture(str(DIAGRAMS / str(payload)), width=Mm(140))

        elif kind == "caption":
            p = doc.add_paragraph(style="Normal")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            zero_indent(p)
            set_spacing(p, before_pt=12, after_pt=4, line_twips=240, keep_next=True)
            r = p.add_run(str(payload))
            style_run(r, size_pt=16, bold=True)

        elif kind == "source":
            p = doc.add_paragraph(style="Normal")
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            zero_indent(p)
            set_spacing(p, before_pt=4, after_pt=6, line_twips=240)
            r = p.add_run(str(payload))
            style_run(r, size_pt=16, bold=False, italic=True)

        elif kind == "table":
            add_table(doc, payload)  # type: ignore[arg-type]

    doc.save(str(OUTPUT))
    print(f"wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    build()

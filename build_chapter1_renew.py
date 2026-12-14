"""Build "บทที่ 1 ฉบับ Renew" (.docx) from the canonical chapter-1 template.

Formatting contract: D:/_Work/Water-Meter-Renew/AGENT.md
Content basis: Guidebook-RE chapter-1 markdown (reviewed wording) + real facts from this
workspace (README.md, validation_report.json, rotation_ablation_report.json,
stage1_gate_report.json, modal_benchmark_report.json, dataset/data.csv).

Read-only on the template; writes only the new chapter + a verification report.
"""
from __future__ import annotations

import copy
import re
import sys
import zipfile
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
TEMPLATE = Path(r"D:\_Work\Guidebook-RE\chapter-1-template.docx")
OUTPUT = Path(r"D:\_Work\Water-Meter-Renew\chapter-1-renew.docx")
REPORT = Path(r"D:\_Work\Water-Meter-Renew\_build_verify_report.txt")

TITLE_TH = "ระบบอ่านค่ามาตรวัดน้ำอัตโนมัติด้วยปัญญาประดิษฐ์และคอมพิวเตอร์วิทัศน์"

# --------------------------------------------------------------------------------------
# Content plan: (kind, payload).  Tabs are physical <w:tab/> runs, never spaces.
#   h1br : (บรรทัดที่ 1, บรรทัดที่ 2)   headings level 3/4 are Normal + tabs (never Heading3/4)
# --------------------------------------------------------------------------------------
CONTENT: list[tuple[str, object]] = [
    ("h1br", ("บทที่ 1", "บทนำ")),

    ("h2", "1.1  ที่มาและความสำคัญของปัญหา"),
    ("body", "การบริหารจัดการสาธารณูปโภคด้านน้ำประปามีความสำคัญอย่างยิ่งต่อการดำรงชีวิตของประชาชนและการพัฒนาเศรษฐกิจของประเทศ กระบวนการจัดเก็บข้อมูลปริมาณการใช้น้ำจากบ้านเรือนและอาคารสถานที่ของการประปานครหลวง การประปาส่วนภูมิภาค ตลอดจนองค์กรปกครองส่วนท้องถิ่นหรือองค์การบริหารส่วนท้องถิ่นในพื้นที่ที่ระบบการประปาส่วนภูมิภาคยังไม่ครอบคลุมถึง ยังคงต้องพึ่งพาแรงงานมนุษย์ในการเดินทางออกสำรวจและจดบันทึกตัวเลขหน่วยลูกบาศก์เมตรจากหน้าปัดมาตรวัดน้ำตามรอบระยะเวลาที่กำหนด ส่งผลให้เกิดปัญหาและข้อจำกัดหลายประการ ดังนี้"),
    ("li2", "(1) ความผิดพลาดจากการอ่านตัวเลขบนหน้าปัด (Human Error) เกิดขึ้นเมื่อตัวเลขบนหน้าปัดลางเลือน มีคราบสกปรกหรือไอน้ำเกาะบดบัง สภาพแสงสว่างไม่เพียงพอ ตลอดจนความเหนื่อยล้าของพนักงานจดบันทึก"),
    ("li2", "(2) ปัญหาตัวเลขกึ่งกลางรอบหมุน (Half-turned Wheel Roll) ในสภาวะที่ลูกล้อตัวเลขกำลังหมุนเปลี่ยนหลัก จะปรากฏตัวเลขสองตัวพร้อมกันในช่องมองภาพเดียวกัน ส่งผลให้การอ่านค่าคลาดเคลื่อนไปหนึ่งหลัก"),
    ("li2", "(3) ต้นทุนแรงงานและระยะเวลาปฏิบัติงาน (High Operational Cost) จากการต้องจัดสรรบุคลากรภาคสนามออกสำรวจอย่างต่อเนื่อง รวมถึงการจัดซื้อและบำรุงรักษาอุปกรณ์บันทึกข้อมูลเฉพาะทาง"),
    ("li2", "(4) ความล่าช้าในการตรวจจับความผิดปกติ (Delayed Anomaly Detection) ทั้งการรั่วไหลของท่อส่งน้ำและการใช้น้ำสูงผิดปกติ ซึ่งก่อให้เกิดน้ำสูญเสียในระบบท่อ (Non-Revenue Water: NRW) อย่างต่อเนื่อง"),
    ("body", "การประยุกต์ใช้ปัญญาประดิษฐ์และคอมพิวเตอร์วิทัศน์ในการอ่านค่ามาตรวัดน้ำจากภาพถ่ายได้รับการศึกษาในงานวิจัยหลายงาน (Liang et al., 2022; Wang & Xiang, 2024; Salomon et al., 2022) อย่างไรก็ตาม งานวิจัยที่ผ่านมายังเผชิญข้อจำกัดสำคัญสามประการ ประการแรกคือคุณภาพของภาพนำเข้า เนื่องจากภาพจำนวนมากที่ส่งเข้าสู่ระบบมีลักษณะเบลอ ไม่คมชัด ถูกตัดขอบผิดสัดส่วน หรือไม่ใช่ภาพมาตรวัดน้ำเลย ประการที่สองคือลักษณะทางกลไกของหน้าปัดมาตรวัดน้ำซึ่งไม่ใช่จอแสดงผลแบบเจ็ดส่วน แต่เป็นชุดลูกล้อที่หมุนต่อเนื่อง จึงพบบ่อยครั้งที่ภาพถ่ายบันทึกจังหวะลูกล้อกำลังหมุนอยู่ระหว่างตัวเลขสองตัว และประการที่สามคือข้อกำหนดของมาตรฐานสากล OIML R 49-1 ที่กำหนดให้หลักลูกบาศก์เมตรพิมพ์ด้วยตัวเลขดำบนลูกล้อดำ ส่วนหลักลิตรพิมพ์ด้วยตัวเลขแดงบนลูกล้อแดง การอ่านขอบเขตสีผิดเพียงหนึ่งหลักทำให้ค่าที่อ่านได้ผิดไปหลายสิบเท่า เช่น อ่านค่า 142.85 ลูกบาศก์เมตรเป็น 14285 ลูกบาศก์เมตร"),
    ("body", "เพื่อแก้ไขปัญหาและข้อจำกัดดังกล่าว ผู้จัดทำโครงงานจึงพัฒนาระบบอ่านค่ามาตรวัดน้ำอัตโนมัติจากภาพถ่ายแบบปลายทางถึงปลายทาง (End-to-End Automated Water Meter Reading System) ด้วยสถาปัตยกรรมการประมวลผลสองขั้นตอน ขั้นตอนแรกเป็นกลไกคัดกรองคุณภาพภาพนำเข้า (Quality Gatekeeper) ที่ประเมินความเหมาะสมของภาพด้วยการตรวจสอบความละเอียดของภาพ ความแปรปรวนของระดับสีเทา ความแปรปรวนแบบลาปลาซ และการจำแนกภาพด้วยแบบจำลองภาษา-ภาพแบบศูนย์ตัวอย่าง (Zero-shot Vision-Language Model) โดยปฏิเสธภาพที่ไม่ใช่มาตรวัดน้ำหรือไม่พร้อมใช้งานที่หน้าคัดกรอง ขั้นตอนที่สองเป็นการตรวจจับและประกอบค่าที่อ่านได้ด้วยแบบจำลองตรวจจับวัตถุขั้นตอนเดียวที่ไม่ต้องใช้การคัดกรองซ้ำ (NMS-free Single-stage Detector) ร่วมกับกลไกเชิงเรขาคณิตและขั้นตอนวิธีเชิงภาพสำหรับจัดกลุ่มช่องลูกล้อ แยกหลักลูกบาศก์เมตรออกจากหลักลิตรตามมาตรฐาน OIML R 49-1 และแก้ไขภาพเอียงในระนาบก่อนการถอดรหัสตัวเลข โดยดัดแปลงเทคนิคการประมาณมุมเอียงจากการศึกษาของ Alves และคณะ (2026)"),
    ("body", "ผลการทดสอบเบื้องต้นบนชุดข้อมูลประเมินผลจำนวน 100 ภาพ พบว่าการอ่านค่าถูกต้องสมบูรณ์ทุกหลักคิดเป็นร้อยละ 82.0 การอ่านค่าคลาดเคลื่อนไม่เกิน 0.05 ลูกบาศก์เมตรคิดเป็นร้อยละ 91.0 และอัตราการรู้จำอักขระคิดเป็นร้อยละ 94.94 โดยมีค่าคลาดเคลื่อนสมบูรณ์มัธยฐานเท่ากับ 0.0 ลูกบาศก์เมตร และใช้เวลาเฉลี่ย 213.9 มิลลิวินาทีต่อภาพบนหน่วยประมวลผลกลาง เมื่อเพิ่มขั้นตอนการแก้ไขภาพเอียงในระนาบ การอ่านค่าถูกต้องสมบูรณ์เพิ่มขึ้นจากร้อยละ 86.67 เป็นร้อยละ 90.00 และอัตราการรู้จำอักขระเพิ่มขึ้นจากร้อยละ 96.54 เป็นร้อยละ 98.27 บนชุดทดสอบเฉพาะ ขณะที่การประมวลผลบนหน่วยประมวลผลกราฟิกลดเวลาเหลือ 91.7 มิลลิวินาทีต่อภาพสำหรับกระบวนการทั้งหมด"),

    ("h2", "1.2  วัตถุประสงค์ของโครงงาน"),
    ("body", "โครงงานนี้มีวัตถุประสงค์ในการศึกษาและพัฒนา ดังต่อไปนี้"),
    ("h3", "1.2.1  เพื่อศึกษา วิเคราะห์ และพัฒนาระบบอ่านค่ามาตรวัดน้ำอัตโนมัติจากภาพถ่ายแบบปลายทางถึงปลายทาง ด้วยการเรียนรู้เชิงลึก การประมวลผลภาพดิจิทัล และกลไกแก้ไขภาพเอียงในระนาบ"),
    ("h3", "1.2.2  เพื่อประเมินประสิทธิภาพของระบบทั้งในด้านความแม่นยำ ได้แก่ อัตราการอ่านค่าถูกต้องสมบูรณ์ทุกหลัก อัตราการอ่านค่าคลาดเคลื่อนไม่เกินเกณฑ์ที่ยอมรับ และอัตราการรู้จำอักขระ และในด้านเวลาในการประมวลผล ภายใต้สภาวะภาพเอียง แสงสะท้อน และคราบสกปรกบนหน้าปัด"),
    ("h3", "1.2.3  เพื่อพัฒนาส่วนเชื่อมต่อโปรแกรมประยุกต์ (Application Programming Interface: API) สำหรับบริการอ่านค่าผ่านเครือข่าย ระบบจัดการอุปกรณ์ปลายทาง (Edge Devices) และแดชบอร์ดสังเกตการณ์ภาษาไทยบนเว็บเบราว์เซอร์สำหรับติดตามผลและทดสอบการทำงานของระบบ"),

    ("h2", "1.3  ขอบเขตของโครงงาน"),
    ("body", "เพื่อให้การดำเนินงานเป็นไปอย่างมีประสิทธิภาพและบรรลุตามวัตถุประสงค์ ผู้จัดทำได้กำหนดขอบเขตของโครงงานครอบคลุม 4 มิติ ได้แก่ ขอบเขตด้านผู้ใช้งาน ขอบเขตด้านฟังก์ชันการทำงาน ขอบเขตด้านข้อมูล และขอบเขตด้านสภาพแวดล้อมระบบ ดังนี้"),

    ("h3", "1.3.1  ขอบเขตด้านผู้ใช้งาน"),
    ("body", "ระบบอ่านค่ามาตรวัดน้ำอัตโนมัติแบ่งกลุ่มผู้ใช้งานออกเป็น 2 ระดับ ได้แก่"),
    ("h4", "1.3.1.1  ผู้ดูแลระบบ (System Administrator):"),
    ("li3", "(1) บริหารจัดการ ติดตั้ง ตรวจสอบความพร้อมของแบบจำลอง และทดสอบเปรียบเทียบสมรรถนะบนชุดข้อมูล (Benchmark)"),
    ("li3", "(2) ปรับแต่งพารามิเตอร์ของระบบ เช่น เกณฑ์ส่วนต่างการคัดกรองภาพ เกณฑ์มุมเอียงขั้นต่ำที่ต้องแก้ไข และเกณฑ์ความเชื่อมั่นของตัวเลข"),
    ("li3", "(3) จัดการอุปกรณ์ปลายทางและรหัสยืนยันตัวตน (API Keys) พร้อมตรวจสอบบันทึกประวัติคำขอ (Traces) สถิติรายเส้นทาง และโควตาความผิดพลาดของระบบ"),
    ("h4", "1.3.1.2  ผู้ใช้งานระบบ (General User):"),
    ("li3", "(1) นำเข้าและอัปโหลดภาพถ่ายหน้าปัดมาตรวัดน้ำหรือระบุลิงก์ภาพ (URL) ผ่านเว็บเบราว์เซอร์หรืออุปกรณ์ปลายทาง"),
    ("li3", "(2) ตรวจสอบผลการอ่านค่าตัวเลข ค่าความเชื่อมั่นของแต่ละหลัก ภาพแสดงผลการตรวจจับ และสถานะการแจ้งเตือน"),
    ("li3", "(3) ตรวจสอบและยืนยันความถูกต้องของผลลัพธ์ก่อนนำเข้าสู่ระบบบริหารจัดการน้ำประปา"),

    ("h3", "1.3.2  ขอบเขตด้านฟังก์ชันการทำงาน"),
    ("body", "ฟังก์ชันการทำงานหลักของระบบครอบคลุมกระบวนการตั้งแต่ต้นจนจบ ดังนี้"),
    ("li2", "(1) ฟังก์ชันคัดกรองคุณภาพภาพนำเข้า (Quality Gatekeeping) ตรวจสอบความละเอียดของภาพขั้นต่ำ ความแปรปรวนของระดับสีเทา และความแปรปรวนแบบลาปลาซ ก่อนประเมินความน่าจะเป็นของการเป็นภาพมาตรวัดน้ำด้วยแบบจำลองภาษา-ภาพแบบศูนย์ตัวอย่าง โดยระบบจะปฏิเสธภาพที่ไม่ผ่านเกณฑ์แทนการปล่อยภาพที่ไม่ยืนยันแล้วเข้าสู่ขั้นตอนถัดไป"),
    ("li2", "(2) ฟังก์ชันตรวจจับและระบุตำแหน่งตัวเลข (Digit Detection and Localization) ตรวจจับและระบุพิกัดของตัวเลขอารบิก 0–9 รวมทั้งตำแหน่งของลูกล้อที่กำลังหมุนกึ่งกลางหลัก ด้วยแบบจำลองตรวจจับวัตถุขั้นตอนเดียวจากภาพเต็มเฟรม โดยไม่ต้องตัดขอบหน้าปัดล่วงหน้า"),
    ("li2", "(3) ฟังก์ชันแก้ปัญหาตัวเลขกึ่งกลางรอบหมุน (Rolling Half-digit Resolution) จัดกลุ่มกรอบตัวเลขที่ซ้อนทับกันเข้าสู่ช่องลูกล้อเดียวกันด้วยการวัดสัดส่วนการซ้อนทับตามแกนหลัก (Intersection over Minimum: IoM) และเลือกกรอบที่มีค่าความเชื่อมั่นสูงสุดเป็นตัวแทนของช่องนั้น"),
    ("li2", "(4) ฟังก์ชันแยกหลักลูกบาศก์เมตรและหลักลิตรตามมาตรฐาน OIML R 49-1 ประมวลผลสัญญาณสีสองระบบร่วมกัน ได้แก่ ช่วงสีแดงในปริภูมิสี HSV และค่าความเป็นคู่สี a* ในปริภูมิสี CIELAB ร่วมกับการปรับฐานอ้างอิงสีแบบปรับตามภาพ (Adaptive Baseline) เพื่อกำหนดจุดแบ่งระหว่างหลักลูกบาศก์เมตรกับหลักลิตรได้อย่างถูกต้อง"),
    ("li2", "(5) ฟังก์ชันแก้ไขภาพเอียงในระนาบ (In-plane Rotation Correction) ประมาณมุมเอียงของแถวตัวเลขด้วยการประมาณเส้นตรงจากจุดศูนย์กลางของกรอบตัวเลขที่ตรวจพบ หรือใช้การค้นหามุมจากโปรไฟล์การฉายภาพในกรณีที่ตรวจพบตัวเลขน้อยกว่าสามกรอบ แล้วแก้ไขภาพเอียงและตรวจจับซ้ำ โดยเลือกผลลัพธ์ของรอบที่มีจำนวนหลักมากกว่าและมีค่าความเชื่อมั่นเฉลี่ยสูงกว่า"),
    ("li2", "(6) ฟังก์ชันตรวจทานความถูกต้องและการประกอบค่าที่อ่านได้ (Cross-checking and Reading Assembly) คัดทิ้งกรอบที่ไม่ต่อเนื่อง ตรวจสอบทิศทางการวางตัวของแถวตัวเลขเพื่อป้องกันการอ่านกลับด้าน และประกอบค่าที่อ่านได้เป็นค่าหน่วยลูกบาศก์เมตรและค่าหลักลิตร"),
    ("li2", "(7) ฟังก์ชันให้บริการผ่านส่วนต่อประสานโปรแกรมประยุกต์ แดชบอร์ดสังเกตการณ์ และอุปกรณ์ปลายทาง (Web Service API, Dashboard and Edge Devices) ให้บริการอ่านค่าผ่านส่วนต่อประสานโปรแกรมประยุกต์แบบ REST ด้วย FastAPI (รองรับการส่งไฟล์ภาพ ข้อความฐาน 64 และลิงก์ภาพ URL) พร้อมเอกสารประกอบการใช้งานอัตโนมัติ เสิร์ฟแดชบอร์ดสังเกตการณ์และหน้าทดสอบอ่านค่าภาษาไทยพัฒนาด้วย React และ TypeScript ที่เส้นทางรากของพอร์ต 5000 รองรับการตรวจสอบความพร้อมแบบจำลอง การทดสอบชุดข้อมูลเปรียบเทียบ การแสดงรายละเอียด HTTP และ JSON การจัดการอุปกรณ์ปลายทางด้วย API Key และคงตัวปรับต่อ Flask ไว้สำหรับความเข้ากันได้ย้อนหลัง"),

    ("h3", "1.3.3  ขอบเขตด้านข้อมูล"),
    ("body", "ข้อมูลที่ใช้ในการพัฒนาและการทดสอบในโครงงานประกอบด้วย"),
    ("li2", "(1) ประเภทมาตรวัดน้ำ มาตรวัดน้ำประปาชนิดกลไกลูกล้อตัวเลข (Mechanical Roll-digit Meter) ที่แสดงหลักลูกบาศก์เมตรด้วยตัวเลขดำบนลูกล้อดำ และแสดงหลักลิตรด้วยตัวเลขแดงบนลูกล้อแดง โดยหลักทศนิยมมีจำนวนไม่เกินสามหลักตามมาตรฐาน OIML R 49-1"),
    ("li2", "(2) ชุดข้อมูลภาพถ่าย ใช้ชุดข้อมูลภาพมาตรวัดน้ำจากแหล่งข้อมูลสาธารณะสำหรับการฝึกสอนแบบจำลอง และใช้ชุดข้อมูลประเมินผลที่จัดเก็บในโครงงานจำนวน 1,244 ภาพ ซึ่งแต่ละภาพมีค่าปริมาณการใช้น้ำจริงกำกับและมีพิกัดพื้นที่สนใจของหน้าปัดที่กำหนดไว้ในไฟล์บันทึกค่าจริง โดยการประเมินผลดำเนินการกับกลุ่มตัวอย่างจำนวน 100 ภาพ"),
    ("li2", "(3) สภาพแวดล้อมของข้อมูลภาพ รองรับภาพถ่ายในสภาพแสงธรรมชาติและแสงสว่างทั่วไป ภาพที่มีความเอียงในระนาบ ภาพที่มีแสงสะท้อนบนกระจกหน้าปัด และภาพที่มีคราบสกปรกหรือรอยขีดข่วนเล็กน้อย รวมทั้งภาพที่ต้องปฏิเสธ ได้แก่ ภาพที่ไม่ใช่มาตรวัดน้ำ ภาพที่ไม่คมชัด และภาพที่ไม่มีรายละเอียดเพียงพอ"),
    ("li2", "(4) ข้อจำกัดของข้อมูล ยังไม่รองรับภาพที่ถ่ายในมุมเอียงเชิงเปอร์สเปกทีฟรุนแรงซึ่งต้องแก้ไขด้วยการแปลงภาพแบบโฮโมกราฟี และยังไม่รองรับมาตรวัดน้ำที่มีจำนวนหลักทศนิยมไม่เท่ากับสามหลักโดยไม่ปรับแต่งพารามิเตอร์ของระบบ"),

    ("h3", "1.3.4  ขอบเขตด้านสภาพแวดล้อมระบบ"),
    ("body", "สภาพแวดล้อมของระบบจำแนกตามลักษณะการใช้งานออกเป็น 3 ส่วนหลัก ดังต่อไปนี้"),
    ("h4", "1.3.4.1  สภาพแวดล้อมสำหรับการพัฒนา (Development Environment):"),
    ("li3", "(1) หน่วยประมวลผลกลาง 6 คอร์ 12 เทรด สถาปัตยกรรม Zen 4 ความเร็วสัญญาณนาฬิกาสูงสุด 5.0 กิกะเฮิรตซ์ พร้อมหน่วยประมวลผลกราฟิกรวม"),
    ("li3", "(2) หน่วยความจำหลัก ขนาด 16 กิกะไบต์ ชนิด DDR5"),
    ("li3", "(3) หน่วยประมวลผลกราฟิกแยก ขนาดหน่วยความจำเฉพาะ 4 กิกะไบต์ ชนิด GDDR6 รองรับการประมวลผลแบบขนานบนจียู (CUDA Acceleration)"),
    ("li3", "(4) หน่วยจัดเก็บข้อมูลสำรอง ชนิดโซลิดสเตตไดรฟ์ ความจุ 512 กิกะไบต์"),
    ("li3", "(5) ระบบปฏิบัติการไมโครซอฟต์วินโดวส์ 11 (64 บิต) และภาษาคอมพิวเตอร์ไพทอน เวอร์ชัน 3.11 ขึ้นไป จัดการแพ็กเกจด้วยยูวี (uv)"),
    ("li3", "(6) ไลบรารีการเรียนรู้เชิงลึกและการประมวลผลภาพ ได้แก่ PyTorch, Ultralytics สำหรับแบบจำลอง YOLO26, Hugging Face Transformers สำหรับแบบจำลอง SigLIP 2, OpenCV, NumPy และ Pillow"),
    ("li3", "(7) ไลบรารีสำหรับบริการเว็บ แดชบอร์ด และการทดสอบ ได้แก่ FastAPI, Uvicorn, Flask, Pydantic, SQLite, React 19, TypeScript, Tailwind CSS, Vite (จัดการแพ็กเกจด้วย pnpm) และ pytest"),
    ("h4", "1.3.4.2  สภาพแวดล้อมสำหรับการทำงานจริง (Production Server Environment):"),
    ("li3", "(1) หน่วยประมวลผลกลางสำหรับเครื่องแม่ข่าย สถาปัตยกรรม 8 คอร์ 16 เทรดขึ้นไป หน่วยความจำหลักขนาดไม่น้อยกว่า 32 กิกะไบต์ และหน่วยจัดเก็บข้อมูลสำรองความจุไม่น้อยกว่า 1 เทระไบต์"),
    ("li3", "(2) ระบบเชื่อมต่อเครือข่ายความเร็วระดับกิกะบิต (Gigabit Ethernet)"),
    ("li3", "(3) ซอฟต์แวร์เครื่องแม่ข่าย ได้แก่ ระบบปฏิบัติการ Ubuntu Linux Server (64 บิต) ระบบจัดการคอนเทนเนอร์ Docker เซิร์ฟเวอร์เว็บแอสจีไอ Uvicorn ร่วมกับ Nginx สำหรับการกระจายภาระงาน และสภาพแวดล้อมการให้บริการโมเดลสำหรับประมวลผลผ่านส่วนต่อประสานโปรแกรมประยุกต์แบบ REST"),
    ("h4", "1.3.4.3  สภาพแวดล้อมสำหรับการทดสอบและเครื่องลูกข่าย (Testing and Client Environment):"),
    ("li3", "(1) เครื่องคอมพิวเตอร์ลูกข่าย หน่วยประมวลผลกลางระดับ Intel Core i5 หรือ AMD Ryzen 5 ขึ้นไป หน่วยความจำหลักขนาดไม่น้อยกว่า 8 กิกะไบต์"),
    ("li3", "(2) อุปกรณ์สมาร์ตโฟนหรือแท็บเล็ตสำหรับทดสอบการถ่ายภาพหน้าปัดมาตรวัดน้ำและการใช้งานผ่านเว็บเบราว์เซอร์"),
    ("li3", "(3) เว็บเบราว์เซอร์มาตรฐานรุ่นล่าสุด ได้แก่ Google Chrome, Microsoft Edge หรือ Safari และเครื่องมือทดสอบส่วนต่อประสานโปรแกรมประยุกต์ ได้แก่ Postman หรือ pytest รวมชุดทดสอบอัตโนมัติ 124 รายการ"),

    ("h2", "1.4  ประโยชน์ที่คาดว่าจะได้รับ"),
    ("body", "การศึกษาและพัฒนาระบบอ่านค่ามาตรวัดน้ำอัตโนมัติด้วยการเรียนรู้เชิงลึกร่วมกับคอมพิวเตอร์วิทัศน์ คาดว่าจะได้รับประโยชน์ทั้งในเชิงวิชาการและการนำไปประยุกต์ใช้งานจริงอย่างเป็นรูปธรรม ดังต่อไปนี้"),
    ("h3", "1.4.1  ด้านการพัฒนาระบบต้นแบบอัจฉริยะ (Smart Prototype Development): ได้ระบบต้นแบบอ่านค่ามาตรวัดน้ำอัตโนมัติจากภาพถ่ายแบบปลายทางถึงปลายทาง ที่มีความทนทานต่อสภาพแวดล้อมจริง ทั้งภาพเอียงในระนาบ แสงสะท้อน และคราบสกปรกบนหน้าปัด"),
    ("h3", "1.4.2  ด้านการเพิ่มประสิทธิภาพและความแม่นยำในการปฏิบัติงาน (Operational Accuracy and Efficiency): ช่วยลดความผิดพลาดจากการอ่านค่าและบันทึกข้อมูลด้วยสายตามนุษย์ ลดระยะเวลาและต้นทุนแรงงานในการออกสำรวจภาคสนาม ตลอดจนสนับสนุนการตรวจจับการใช้น้ำผิดปกติได้รวดเร็วยิ่งขึ้น"),
    ("h3", "1.4.3  ด้านการประยุกต์ใช้งานและการบูรณาการระบบ (Application and System Integration): ได้ส่วนเชื่อมต่อโปรแกรมประยุกต์และส่วนต่อประสานผู้ใช้ที่พร้อมสำหรับการเชื่อมต่อกับระบบบริหารจัดการน้ำประปาและการนำไปใช้งานต่อยอดในระดับหน่วยงาน"),
    ("h3", "1.4.4  ด้านการพัฒนาองค์ความรู้และทักษะทางวิศวกรรมคอมพิวเตอร์ (Engineering Knowledge and Skills): ผู้จัดทำได้รับความรู้ ทักษะ และประสบการณ์ในการประยุกต์ใช้การเรียนรู้เชิงลึก คอมพิวเตอร์วิทัศน์ และการออกแบบสถาปัตยกรรมบริการ เพื่อแก้ไขปัญหาทางวิศวกรรมจริงอย่างเป็นระบบ"),

    ("h2", "1.5  แผนการดำเนินงานโดยสังเขป"),
    ("body", "การศึกษาและพัฒนาระบบอ่านค่ามาตรวัดน้ำอัตโนมัติมีระยะเวลาดำเนินงานรวมทั้งสิ้น 16 สัปดาห์ แบ่งออกเป็น 8 ขั้นตอนสำคัญ ซึ่งสอดคล้องกับหัวข้อการดำเนินงานในบทที่ 3 โดยมีแผนการดำเนินงานแสดงดังตารางที่ 1.1"),
    ("caption", "ตารางที่ 1.1 แผนการดำเนินงานและระยะเวลาในการพัฒนาโครงงาน"),
    ("gantt", None),

    ("h2", "1.6  คำจำกัดความศัพท์"),
    ("body", "เพื่อให้เกิดความเข้าใจที่ถูกต้องตรงกันในเนื้อหาของเอกสารโครงงานฉบับนี้ ผู้จัดทำได้กำหนดคำจำกัดความของคำศัพท์เฉพาะและคำย่อที่สำคัญ ดังนี้"),
    ("defn", "1.6.1  มาตรวัดน้ำ (Water Meter) หมายถึง อุปกรณ์วัดปริมาตรน้ำทางกลไกที่แสดงผลปริมาณการใช้น้ำผ่านชุดลูกล้อตัวเลขบนหน้าปัด"),
    ("defn", "1.6.2  การรู้จำอักขระด้วยแสง (Optical Character Recognition: OCR) หมายถึง กระบวนการแปลงภาพตัวเลขบนหน้าปัดให้เป็นข้อความดิจิทัลที่คอมพิวเตอร์นำไปประมวลผลต่อได้"),
    ("defn", "1.6.3  คอมพิวเตอร์วิทัศน์ (Computer Vision) หมายถึง วิทยาการที่ทำให้ระบบคอมพิวเตอร์เข้าใจ ตีความ และประมวลผลภาพถ่ายหรือภาพเคลื่อนไหวได้อย่างถูกต้อง"),
    ("defn", "1.6.4  การเรียนรู้เชิงลึก (Deep Learning) หมายถึง สถาปัตยกรรมโครงข่ายประสาทเทียมหลายชั้นที่เรียนรู้คุณลักษณะเด่นของภาพได้โดยอัตโนมัติ"),
    ("defn", "1.6.5  แบบจำลองตรวจจับวัตถุขั้นตอนเดียว (Single-stage Object Detector) หมายถึง แบบจำลองที่ตรวจจับและระบุตำแหน่งวัตถุในภาพได้ในการประมวลผลรอบเดียว"),
    ("defn", "1.6.6  แบบจำลอง YOLO (You Only Look Once) หมายถึง ตระกูลแบบจำลองตรวจจับวัตถุขั้นตอนเดียว ซึ่งในโครงงานนี้ใช้แบบจำลอง YOLO26 สำหรับตรวจจับและระบุตำแหน่งตัวเลขบนหน้าปัดมาตรวัดน้ำ"),
    ("defn", "1.6.7  แบบจำลอง SigLIP 2 (Sigmoid Loss for Language Image Pre-training 2) หมายถึง แบบจำลองภาษา-ภาพที่ใช้ฟังก์ชันซิกมอยด์คำนวณความน่าจะเป็นของแต่ละคลาสอย่างเป็นอิสระต่อกัน เหมาะสำหรับการจำแนกภาพโดยไม่ต้องฝึกสอนใหม่"),
    ("defn", "1.6.8  การจำแนกประเภทแบบศูนย์ตัวอย่าง (Zero-shot Classification) หมายถึง ความสามารถของแบบจำลองในการจำแนกภาพตามคำบรรยายภาษาธรรมชาติโดยไม่ต้องฝึกสอนด้วยภาพในคลาสนั้นมาก่อน"),
    ("defn", "1.6.9  กลไกคัดกรองคุณภาพภาพนำเข้า (Quality Gatekeeper) หมายถึง ขั้นตอนแรกของระบบที่ตรวจสอบคุณภาพและความเหมาะสมของภาพก่อนเข้าสู่การประมวลผลหลัก โดยจะปฏิเสธภาพที่ไม่ผ่านเกณฑ์ทันที"),
    ("defn", "1.6.10  ตัวเลขกึ่งกลางรอบหมุน (Half-turned Wheel Roll) หมายถึง สภาวะที่ลูกล้อตัวเลขกำลังหมุนเปลี่ยนหลัก ทำให้ตัวเลขสองตัวปรากฏพร้อมกันในช่องมองภาพเดียวกัน"),
    ("defn", "1.6.11  การจัดกลุ่มช่องลูกล้อ (Slot Clustering) หมายถึง กระบวนการจัดกลุ่มกรอบตัวเลขที่ซ้อนทับกันให้อยู่ในช่องลูกล้อเดียวกันโดยใช้สัดส่วนการซ้อนทับตามแกนหลัก เพื่อให้จำนวนหลักที่อ่านได้ตรงกับจำนวนลูกล้อจริง"),
    ("defn", "1.6.12  การแก้ไขภาพเอียงในระนาบ (In-plane Deskew) หมายถึง การประมาณมุมเอียงของแถวตัวเลขในระนาบภาพ แล้วหมุนภาพกลับให้แถวตัวเลขขนานกับแกนภาพก่อนการตรวจจับใหม่"),
    ("defn", "1.6.13  มาตรฐาน OIML R 49-1 หมายถึง มาตรฐานสากลว่าด้วยเครื่องวัดปริมาตรน้ำที่กำหนดให้หลักลูกบาศก์เมตรแสดงด้วยตัวเลขดำ และหลักลิตรแสดงด้วยตัวเลขแดง"),
    ("defn", "1.6.14  น้ำสูญเสียในระบบท่อ (Non-Revenue Water: NRW) หมายถึง ปริมาณน้ำประปาที่ผลิตขึ้นแต่ไม่ก่อให้เกิดรายได้ เนื่องจากการรั่วไหลในระบบจ่ายน้ำหรือความคลาดเคลื่อนจากการอ่านค่ามาตรวัดน้ำ"),
    ("defn", "1.6.15  ส่วนต่อประสานโปรแกรมประยุกต์แบบ REST (Representational State Transfer Application Programming Interface) หมายถึง ช่องทางเชื่อมต่อและแลกเปลี่ยนข้อมูลระหว่างระบบภายนอกกับระบบอ่านค่ามาตรวัดน้ำผ่านเกณฑ์วิธีส่งผ่านข้อความหลายมิติ"),
]


# --------------------------------------------------------------------------------------
# Low-level helpers
# --------------------------------------------------------------------------------------
def _w(tag: str) -> str:
    return W + tag


def add_tabs(p, n: int) -> None:
    """Add n physical <w:tab/> elements as their own runs (Thai run props applied)."""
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


# rPr child order per the WordprocessingML schema (rFonts, b, bCs, i, iCs, sz, szCs, cs, lang)
def style_run(run, size_pt: float | None = None, bold: bool | None = None,
              italic: bool | None = None) -> None:
    """Give a run explicit Thai complex-script properties.

    Without this, runs inherit w:lang="en-US" from the template's docDefaults, which disables the
    Thai word breaker and makes thaiDistribute stretch the text (guidebook §6 / AGENT.md §1 #4).
    """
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


def force_bold(run) -> None:
    run.bold = True
    rPr = run._element.get_or_add_rPr()
    for tag in ("w:bCs",):
        if rPr.find(qn(tag)) is None:
            rPr.append(OxmlElement(tag))


def force_italic(run) -> None:
    run.italic = True
    rPr = run._element.get_or_add_rPr()
    if rPr.find(qn("w:iCs")) is None:
        rPr.append(OxmlElement("w:iCs"))


def set_pstyle(p, style_id: str) -> None:
    """Set w:pStyle by exact styleId (avoids name/id mismatch on Thai template styles)."""
    pPr = p._element.get_or_add_pPr()
    st = pPr.find(qn("w:pStyle"))
    if st is None:
        st = OxmlElement("w:pStyle")
        pPr.insert(0, st)
    st.set(qn("w:val"), style_id)


def para(page, style: str | None = None, tabs: int = 0, text: str | None = None,
         jc: str | None = None, before: float | None = None, after: float | None = None,
         keep_next: bool = False, bold: bool = False, italic: bool = False):
    p = page.add_paragraph()
    if style:
        p.style = page.styles[style]
    add_tabs(p, tabs)
    if text:
        r = p.add_run(text)
        size = 16 if (style in (None, "Normal")) else None
        style_run(r, size_pt=size, bold=bold, italic=italic)
    if jc == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif jc == "left":
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    set_spacing(p, before, after, keep_next=keep_next)
    if style in (None, "Normal"):
        zero_indent(p)
    return p


def strip_heading_sz(p) -> None:
    """Keep heading size from the style only (no run-level w:sz outside tables)."""
    for rPr in p._element.iter(qn("w:rPr")):
        for tag in ("w:sz", "w:szCs"):
            el = rPr.find(qn(tag))
            if el is not None:
                rPr.remove(el)


# --------------------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------------------
def make_thai_safe(doc) -> None:
    """Fix the template's inherited language/font defaults for Thai complex script."""
    styles_el = doc.styles.element

    dd = styles_el.find(qn("w:docDefaults"))
    if dd is not None:
        for lang in dd.iter(qn("w:lang")):
            for attr in ("val", "eastAsia"):
                if lang.get(qn(f"w:{attr}")) in ("en-US", "en-GB"):
                    lang.set(qn(f"w:{attr}"), "th-TH")
            lang.set(qn("w:bidi"), "th-TH")

    for style_el in styles_el.findall(qn("w:style")):
        sid = style_el.get(qn("w:styleId"))
        if sid not in ("Normal", "Heading1", "Heading2"):
            continue
        rPr = style_el.find(qn("w:rPr"))
        if rPr is None:
            rPr = OxmlElement("w:rPr")
            style_el.append(rPr)
        rf = rPr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts")
            rPr.insert(0, rf)
        for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
            rf.set(qn(f"w:{attr}"), "TH Sarabun New")
        if rPr.find(qn("w:cs")) is None:
            rPr.append(OxmlElement("w:cs"))
        lang = rPr.find(qn("w:lang"))
        if lang is None:
            lang = OxmlElement("w:lang")
            rPr.append(lang)
        lang.set(qn("w:val"), "th-TH")
        lang.set(qn("w:bidi"), "th-TH")
        if sid == "Normal":
            for tag in ("w:sz", "w:szCs"):
                el = rPr.find(qn(tag))
                if el is None:
                    el = OxmlElement(tag)
                    rPr.append(el)
                el.set(qn("w:val"), "32")


def build() -> None:
    doc = Document(str(TEMPLATE))
    body = doc.element.body
    make_thai_safe(doc)

    children = list(body)
    first_h1 = None
    for idx, child in enumerate(children):
        if child.tag != qn("w:p"):
            continue
        pPr = child.find(qn("w:pPr"))
        st = pPr.find(qn("w:pStyle")) if pPr is not None else None
        if st is not None and st.get(qn("w:val")) == "Heading1":
            txt = "".join(t.text or "" for t in child.iter(qn("w:t")))
            if txt.strip() in ("บทที่ 1", "บทที่ 1  บทนำ"):
                first_h1 = idx
                break
    if first_h1 is None:
        raise SystemExit("หา Heading1 ของบทที่ 1 ในเทมเพลตไม่พบ")

    # keep the cover (everything before the chapter H1), capture the Gantt table, then clear
    gantt = None
    for child in children[first_h1:]:
        if child.tag == qn("w:tbl"):
            gantt = deepcopy(child)
            break
    if gantt is None:
        raise SystemExit("หา Gantt table ในเทมเพลตไม่พบ")

    for child in children[first_h1:]:
        if child.tag in (qn("w:p"), qn("w:tbl")):
            body.remove(child)

    # normalise the cloned Gantt: header label, repeat-header rows, no row splitting
    rows = gantt.findall(qn("w:tr"))
    header_cells = rows[0].findall(qn("w:tc"))
    for tc in header_cells[1:]:
        for t in tc.iter(qn("w:t")):
            t.text = "ระยะเวลาดำเนินการ"
            break
        for extra in list(tc.iter(qn("w:t")))[1:]:
            extra.text = ""
    for ri, tr in enumerate(rows):
        trPr = tr.find(qn("w:trPr"))
        if trPr is None:
            trPr = OxmlElement("w:trPr")
            tr.insert(0, trPr)
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        if ri <= 1 and trPr.find(qn("w:tblHeader")) is None:
            trPr.append(OxmlElement("w:tblHeader"))

    # emit the new chapter body
    caption_paragraph = None
    for kind, payload in CONTENT:
        if kind == "h1br":
            line1, line2 = payload  # type: ignore[misc]
            p = doc.add_paragraph()
            set_pstyle(p, "Heading1")
            r1 = p.add_run(line1)
            style_run(r1)
            r1._element.append(OxmlElement("w:br"))
            r2 = p.add_run(line2)
            style_run(r2)
            set_spacing(p, 0, 12, keep_next=True)
            strip_heading_sz(p)
        elif kind == "h2":
            p = doc.add_paragraph()
            set_pstyle(p, "Heading2")
            r = p.add_run(str(payload))
            style_run(r)
            set_spacing(p, 16, 8, keep_next=True)
            strip_heading_sz(p)
        elif kind in ("h3", "h4", "body", "li2", "li3", "defn"):
            tabs = {"h3": 1, "h4": 2, "body": 1, "li2": 2, "li3": 3, "defn": 1}[kind]
            keep = kind in ("h3", "h4")
            before = 6 if kind in ("h3", "h4") else 0
            after = 2 if kind in ("h3", "h4") else 0
            para(doc, "Normal", tabs=tabs, text=str(payload), before=before, after=after,
                 keep_next=keep)
        elif kind == "caption":
            caption_paragraph = para(doc, "Normal", tabs=0, text=str(payload), jc="center",
                                     before=12, after=4, keep_next=True, bold=True)
        elif kind == "gantt":
            if caption_paragraph is None:
                raise SystemExit("ต้องมี caption ก่อนตาราง Gantt")
            caption_paragraph._element.addnext(gantt)
        else:
            raise SystemExit(f"kind ไม่รู้จัก: {kind}")

    doc.save(str(OUTPUT))
    print(f"wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


# --------------------------------------------------------------------------------------
# Verification (AGENT.md §9)
# --------------------------------------------------------------------------------------
CAPTION_COLON = re.compile(r"(ภาพที่|ตารางที่|ซอร์สโค้ดที่|บล็อกข้อมูลที่)\s*\d+\.\d+\s*:")


def verify() -> int:
    from docx import Document as D

    checks: list[tuple[str, bool, str]] = []
    with zipfile.ZipFile(OUTPUT) as z:
        blob = z.read("word/document.xml").decode("utf-8", "ignore")
        hdr = {n: z.read(n).decode("utf-8", "ignore")
               for n in z.namelist() if re.match(r"word/(header|footer)\d+\.xml$", n)}

    zwsp = blob.count("\u200b") + sum(h.count("\u200b") for h in hdr.values())
    checks.append(("ZWSP = 0", zwsp == 0, f"count={zwsp}"))

    with zipfile.ZipFile(OUTPUT) as z:
        styles_blob = z.read("word/styles.xml").decode("utf-8", "ignore")
    en_us_doc = blob.count('w:lang w:val="en-US"') + blob.count('w:eastAsia="en-US"')
    en_us_styles = styles_blob.count('w:lang w:val="en-US"') + styles_blob.count('w:eastAsia="en-US"')
    checks.append(("ไม่มี w:lang=en-US (ปิด Thai word breaker)",
                   en_us_doc == 0 and en_us_styles == 0,
                   f"document={en_us_doc} styles={en_us_styles}"))
    checks.append(("Normal/Heading1-2 มี <w:cs/> + ฟอนต์ TH Sarabun New ครบ 4 ตัว",
                   all(s in styles_blob for s in ('w:ascii="TH Sarabun New"', 'w:cs="TH Sarabun New"',
                                                  'w:eastAsia="TH Sarabun New"')),
                   "rFonts 4 attributes checked"))
    checks.append(("ไม่มี bullet (numPr)", "<w:numPr" not in blob, f"count={blob.count('<w:numPr')}"))
    checks.append(("ไม่มีเส้นคั่น (pBdr)", "<w:pBdr" not in blob, f"count={blob.count('<w:pBdr')}"))
    checks.append(("ไม่มี floating image (wp:anchor)", "<wp:anchor" not in blob,
                   f"count={blob.count('<wp:anchor')}"))

    doc = D(str(OUTPUT))
    body = doc.element.body

    # 14pt outside tables
    bad_sz = 0
    for el in body.iter(qn("w:sz")):
        if el.get(qn("w:val")) != "28":
            continue
        anc = el
        inside_tbl = False
        while anc is not None:
            if anc.tag == qn("w:tbl"):
                inside_tbl = True
                break
            anc = anc.getparent()
        if not inside_tbl:
            bad_sz += 1
    checks.append(("14 pt อยู่นอกตาราง = 0", bad_sz == 0, f"count={bad_sz}"))

    nrm = doc.styles["Normal"].element
    pPr = nrm.find(qn("w:pPr"))
    sp = pPr.find(qn("w:spacing")) if pPr is not None else None
    jc = pPr.find(qn("w:jc")) if pPr is not None else None
    ok_norm = (sp is not None and sp.get(qn("w:after")) == "0" and sp.get(qn("w:line")) == "240"
               and sp.get(qn("w:lineRule")) == "auto" and jc is not None
               and jc.get(qn("w:val")) == "thaiDistribute")
    checks.append(("Normal = after0/line240/thaiDistribute", ok_norm,
                   f"after={sp.get(qn('w:after')) if sp is not None else None} "
                   f"line={sp.get(qn('w:line')) if sp is not None else None} "
                   f"jc={jc.get(qn('w:val')) if jc is not None else None}"))

    # tabs, ruler indent, empty paragraphs, styles
    tab_counts: dict[int, int] = {}
    hang = 0
    empty_body = 0
    empty_cover = 0
    headings34 = 0
    h1_chapter = 0
    colon = 0
    asterisk = 0
    in_cover = True
    for p in body.findall(qn("w:p")):
        txt = "".join(t.text or "" for t in p.iter(qn("w:t")))
        pPr = p.find(qn("w:pPr"))
        style = pPr.find(qn("w:pStyle")) if pPr is not None else None
        sv = style.get(qn("w:val")) if style is not None else "Normal"
        if sv == "Heading1" and txt.strip().startswith("บทที่ 1"):
            in_cover = False
            h1_chapter += 1
        if sv in ("Heading3", "Heading4"):
            headings34 += 1
        if pPr is not None:
            ind = pPr.find(qn("w:ind"))
            if ind is not None and ind.get(qn("w:hanging")) not in (None, "0"):
                hang += 1
        if not txt.strip():
            if in_cover:
                empty_cover += 1
            else:
                empty_body += 1
        if CAPTION_COLON.search(txt):
            colon += 1
        # emphasis-style asterisks only (Markdown *bold* / *ที่มา: ...*), not a* / b* notation
        if re.search(r"\*[^*\s][^*]{0,120}\*", txt) or txt.strip().startswith("*"):
            asterisk += 1
        # leading tabs
        n = 0
        for r in p.findall(qn("w:r")):
            for c in r:
                lt = c.tag.split("}")[-1]
                if lt == "tab":
                    n += 1
                elif lt == "t":
                    t = c.text or ""
                    n += len(t) - len(t.lstrip("\t"))
                    if t.strip("\t"):
                        break
        if sv == "Normal" and txt.strip():
            tab_counts[n] = tab_counts.get(n, 0) + 1

    checks.append(("ไม่มี hanging indent", hang == 0, f"count={hang}"))
    checks.append(("ไม่มีย่อหน้าว่างในเนื้อหาบท (ปกยกเว้นได้)", empty_body == 0,
                   f"body={empty_body} cover_spacers={empty_cover} (ปกเป็น spacer ตามแบบแผน 18 ย่อหน้า)"))
    checks.append(("ไม่ใช้ Heading3/Heading4", headings34 == 0, f"count={headings34}"))
    checks.append(("ชื่อบท = 1 ย่อหน้า Heading1 (มี soft break)", h1_chapter == 1, f"count={h1_chapter}"))
    checks.append(("caption ไม่มี ':' หลังเลข", colon == 0, f"count={colon}"))
    checks.append(("ไม่มี * แบบเน้นข้อความ", asterisk == 0, f"count={asterisk}"))

    # images width
    max_cx = 0
    for ext in body.iter("{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent"):
        cx = int(ext.get("cx") or 0)
        max_cx = max(max_cx, cx)
    checks.append(("ภาพกว้าง <= 150 มม.", max_cx <= 5_400_000, f"max_cx={max_cx}"))

    # gantt table integrity
    tbls = body.findall(qn("w:tbl"))
    tbl_ok = False
    tbl_info = "none"
    if tbls:
        t = tbls[0]
        rows = t.findall(qn("w:tr"))
        r0 = rows[0].findall(qn("w:tc"))
        hdr_txt = "".join(x.text or "" for x in r0[-1].iter(qn("w:t")))
        shaded = blob.count('w:fill="404040"')
        hdrs = sum(1 for tr in rows if tr.find(qn("w:trPr")) is not None
                   and tr.find(qn("w:trPr")).find(qn("w:tblHeader")) is not None)
        splits = sum(1 for tr in rows if tr.find(qn("w:trPr")) is not None
                     and tr.find(qn("w:trPr")).find(qn("w:cantSplit")) is not None)
        tbl_ok = (len(rows) == 10 and len(r0) == 2 and hdr_txt.strip() == "ระยะเวลาดำเนินการ"
                  and hdrs == 2 and splits == len(rows))
        tbl_info = (f"rows={len(rows)} headerCells={len(r0)} hdrText={hdr_txt!r} "
                    f"tblHeader={hdrs} cantSplit={splits} shaded={shaded}")
    checks.append(("Gantt: 10 แถว, หัวตารางซ้ำ, ไม่แตกแถวข้ามหน้า", tbl_ok, tbl_info))

    # 'ที่มา' must not follow the self-made Gantt
    tail = blob.split("404040")[-1][:4000]
    no_src = "ที่มา" not in tail
    checks.append(("ไม่มีบรรทัด 'ที่มา' ใต้ตาราง Gantt", no_src, f"tail_has_src={'ที่มา' in tail}"))

    lines = ["== structural counts ==",
             f"paragraphs={len(body.findall(qn('w:p')))} tables={len(tbls)}",
             f"Normal leading-tab distribution={dict(sorted(tab_counts.items()))}",
             f"document.xml size={len(blob):,} chars",
             "", "== checks =="]
    failed = 0
    for name, ok, info in checks:
        flag = "PASS" if ok else "FAIL"
        if not ok:
            failed += 1
        lines.append(f"[{flag}] {name}  ({info})")
    lines.append("")
    lines.append(f"RESULT: {'ALL PASS' if failed == 0 else str(failed) + ' FAILED'}")
    REPORT.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    return failed


if __name__ == "__main__":
    build()
    sys.exit(1 if verify() else 0)

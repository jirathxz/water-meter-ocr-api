# ขั้นตอนการทำงานของ API พร้อมการอ้างอิง APA 7

เอกสารนี้อธิบายลำดับการทำงานของ Water Meter OCR API ทีละขั้นตอน และระบุงานวิจัยที่รองรับ
ทั้งวิธีดำเนินงานและ Framework/Library ที่ใช้ในแต่ละขั้น โดยอ้างอิงจากโค้ดจริงใน
`src/water_meter_ocr/` เท่านั้น

---

## 1. ขอบเขตและวิธีตรวจสอบแหล่งอ้างอิง

แหล่งอ้างอิงในเอกสารนี้แบ่งเป็น 3 ระดับตามหลักฐานที่มี ดังนี้

1. **ตรวจสอบแล้ว (Verified)** หมายถึง ผู้จัดทำเปิด DOI หรือ arXiv ผ่าน Crossref API
   และ arXiv API เพื่อยืนยันว่าชื่อเรื่อง ผู้แต่ง ปี และเลขหน้าตรงกับที่อ้างจริง
2. **จาก apa7.md** หมายถึง รายการที่ปรากฏอยู่ในแฟ้มบรรณานุกรมของโครงงานแล้ว
   แต่ยังไม่ได้ตรวจซ้ำแบบรายรายการในรอบนี้
3. **ยังไม่มีแหล่งอ้างอิง** หมายถึง ขั้นตอนที่เป็นวิศวกรรมภายในหรือข้อกำหนดรูปแบบไฟล์
   ซึ่งไม่ใช่งานวิจัย จึงไม่มีการอ้างอิงงานวิจัยรองรับ และระบุไว้ตรง ๆ ในหัวข้อ 6

ในเอกสารนี้ไม่มีการสร้างรายการอ้างอิงขึ้นเอง หากรายการใดตรวจสอบไม่สำเร็จ จะระบุว่า
ตรวจสอบไม่สำเร็จ ไม่ใช่ยืนยันแล้ว

---

## 2. ตารางสรุปการอ้างอิงรายขั้นตอน

| ขั้นตอน | เทคนิคที่ใช้ | แหล่งอ้างอิง | สถานะ |
|---|---|---|---|
| 1 รับ HTTP Request | REST API, Multipart upload | (Ramírez, 2018), (Pallets, 2010) | จาก apa7.md |
| 2 ถอดรหัสภาพ | การอ่านค่าส่วนหัว EXIF และปรับทิศภาพอัตโนมัติ | (CIPA, 2019) | ยังไม่มีแหล่งอ้างอิงงานวิจัย |
| 3.1 ตรวจความละเอียด | ขั้นต่ำ 32 x 32 พิกเซล | ไม่มี (ข้อกำหนดทางวิศวกรรม) | ยังไม่มีแหล่งอ้างอิง |
| 3.2 ตรวจคอนทราสต์ | ความแปรปรวนระดับสีเทา | ไม่มี (สถิติพื้นฐาน) | ยังไม่มีแหล่งอ้างอิง |
| 3.3 ตรวจภาพเบลอ | Laplacian Variance | (Pech-Pacheco et al., 2000) | ตรวจสอบแล้ว |
| 3.4 ตรวจว่าเป็นมาตรวัดน้ำ | Zero-shot Image Classification ด้วย SigLIP 2 | (Tschannen et al., 2025) | จาก apa7.md |
| 3.4 ประมวลผลแบบจำลอง | Hugging Face Transformers, PyTorch | (Wolf et al., 2020), (Paszke et al., 2019) | ตรวจสอบแล้ว |
| 3.5 ตัดสินผ่านหรือไม่ผ่าน | Relative Margin ระหว่าง Positive และ Negative Prompt | ไม่มี (ผลงานของผู้จัดทำเอง) | ยังไม่มีแหล่งอ้างอิง |
| 4 ครอบภาพ ROI | Heuristic แถบกลางภาพ | (Laroca et al., 2021) | ตรวจสอบแล้ว |
| 5.1 ตรวจจับตัวเลข | YOLO26 แบบ NMS-free | (Redmon et al., 2016), (Jocher et al., 2026) | ตรวจสอบแล้ว |
| 5.2 แก้ปัญหาลูกล้อหมุนค้าง | การจัดกลุ่มกล่องด้วยค่า IoM และการตัดสินด้วยค่า Confidence | (Liao et al., 2019), (Martinelli et al., 2023) | จาก apa7.md |
| 5.3 แยกหน่วยลูกบาศก์เมตรกับลิตร | HSV และ CIELAB a* ตามกติกา OIML | (International Organization of Legal Metrology, 2024), (Rodríguez et al., 2014), (Alfraheed, 2024) | จาก apa7.md |
| 5.3 แยกสีแบบเรียนรู้เชิงลึก | การแยกตัวเลขดำและแดงด้วย Deep Learning | (Nguyen Van et al., 2025), (Syahfahlevi et al., 2026) | จาก apa7.md |
| 5.4 แปลงภาพเป็นภาพขาวดำ | Otsu Thresholding | (Otsu, 1979) | ตรวจสอบแล้ว |
| 6.1 ประมาณมุมเอียง | Template Matching ด้วย TM_CCORR | (Alves et al., 2026) | ตรวจสอบแล้ว (อ่านไฟล์จริง) |
| 6.2 หมุนภาพกลับให้ตรง | Geometric Image Transformation | (OpenCV, อ้างถึงใน Bradski, 2000) | ยังไม่ตรวจสอบ |
| 7.1 ประกอบผลการอ่าน | สถาปัตยกรรมสองขั้นตอน | (Laroca et al., 2021) | ตรวจสอบแล้ว |
| 7.2 แก้ภาพกลับหัว | การกลับลำดับหลักตามตำแหน่งหลักทศนิยม | (Salomon et al., 2022) | จาก apa7.md |
| 8 สร้างคำตอบ JSON | การตรวจสอบโครงสร้างข้อมูลด้วย Pydantic | (Colvin et al., 2026) | ตรวจสอบแล้ว |

---

## 3. รายละเอียดรายขั้นตอน

### ขั้นตอนที่ 1 การรับ HTTP Request

API ให้บริการสองรูปแบบ ได้แก่ FastAPI ซึ่งเป็น ASGI แบบไม่ประสานเวลา และ Flask ซึ่งเป็น WSGI
น้ำหนักเบาสำหรับส่วนต่อประสานผู้ใช้และระบบเดิม การเลือกใช้ทั้งสอง Framework ควบคู่กันอ้างอิง
แนวปฏิบัติจาก (Ramírez, 2018) สำหรับ FastAPI และ (Pallets, 2010) สำหรับ Flask

FastAPI รับภาพผ่าน `POST /api/v1/ocr/water-meter` แบบ multipart และ
`POST /api/v1/ocr/water-meter/base64` แบบ JSON โดยเรียกประมวลผลผ่าน `asyncio.to_thread()`
เพื่อไม่ให้งานประมวลผลแบบจำลองไปปิดกั้น Event Loop ของ ASGI

### ขั้นตอนที่ 2 การถอดรหัสภาพ

ระบบอ่านไบต์ภาพด้วย `PIL.Image.open()` แล้วเรียก `ImageOps.exif_transpose()` เพื่อปรับทิศภาพ
ตามข้อมูล EXIF ก่อนแปลงเป็น RGB ขั้นตอนนี้สำคัญเพราะภาพจากโทรศัพท์มือถือมักบันทึกทิศทางการหมุน
ไว้ในส่วนหัวไฟล์แทนการหมุนพิกเซลจริง การอ่านค่าส่วนหัว EXIF เป็นไปตามมาตรฐาน
(CIPA, 2019) ซึ่งเป็นข้อกำหนดรูปแบบไฟล์ ไม่ใช่งานวิจัย จึงไม่มีงานวิจัยรองรับในตาราง

### ขั้นตอนที่ 3 การคัดกรองด้วย Stage 1

การไล่ตรวจตามลำดับจากเงื่อนไขที่ถูกที่สุดไปหาแพงที่สุด เป็นแนวปฏิบัติที่สอดคล้องกับหลักการ
ประมวลผลแบบสองขั้นตอนใน (Laroca et al., 2021) ซึ่งชี้ว่าการกรองภาพที่ใช้งานไม่ได้ตั้งแต่ต้น
ช่วยลดภาระการคำนวณในขั้นถัดไป

การตรวจภาพเบลอด้วยค่าความแปรปรวนของตัวดำเนินการ Laplacian อ้างอิงวิธีเปรียบเทียบ
ตัวชี้วัดการโฟกัสใน (Pech-Pacheco et al., 2000) ซึ่งเป็นงานที่ใช้กันแพร่หลายในการตรวจ
ความคมชัดของภาพจากค่าพลังงานขอบ

การตรวจว่าเป็นมาตรวัดน้ำหรือไม่ ใช้ SigLIP 2 ทำ Zero-shot Classification โดยให้คะแนน
ภาพเทียบกับข้อความบรรยายบวกและลบ แนวทาง SigLIP 2 อ้างอิง (Tschannen et al., 2025)
ส่วนการนำแบบจำลองมาใช้ผ่านไลบรารี Transformers และ PyTorch อ้างอิง
(Wolf et al., 2020) และ (Paszke et al., 2019)

เกณฑ์ตัดสินผ่านหรือไม่ผ่านของขั้นนี้ เป็นผลการทดลองของผู้จัดทำเอง โดยเปรียบเทียบส่วนต่าง
ระหว่างคะแนนสูงสุดของข้อความบรรยายบวกกับลบ ไม่ใช่ค่าคงที่จากงานวิจัยใด การเลือกเกณฑ์นี้
มาจากการวัดบนชุดข้อมูลที่มีภาพบวก 100 ภาพและภาพลบ 219 ภาพ และตรวจสอบแบบ Held-out
ซ้ำ 400 รอบ

### ขั้นตอนที่ 4 การครอบภาพ ROI

ระบบประมาณตำแหน่งหน้าปัดเป็นแถบกลางภาพด้วยอัตราส่วนคงที่ การสมมติตำแหน่งตามโครงสร้าง
มาตรวัดทั่วไปสอดคล้องกับแนวทาง Localization ก่อน Recognition ใน (Laroca et al., 2021)
อย่างไรก็ตาม ตำแหน่งในเวอร์ชันนี้ยังไม่ได้มาจากการเรียนรู้ จึงระบุเป็นข้อจำกัดของระบบ

### ขั้นตอนที่ 5 การตรวจจับตัวเลขด้วย Stage 2

การตรวจจับวัตถุแบบขั้นตอนเดียวอ้างอิงสถาปัตยกรรม YOLO จาก (Redmon et al., 2016)
ส่วนการนำ YOLO26 มาใช้ผ่านไลบรารี Ultralytics อ้างอิงบทความของโครงการเอง
(Jocher et al., 2026) ซึ่งระบุว่าสถาปัตยกรรมนี้ไม่ต้องใช้การระงับค่าสูงสุดที่ไม่ใช่ค่าสูงสุด
(Non-Maximum Suppression) ในขั้นตอนการทำนาย และรายงานเวลาประมวลผล 1.7 ถึง 11.8 มิลลิวินาที
บนการ์ด NVIDIA T4 ด้วย TensorRT

การแก้ปัญหาลูกล้อตัวเลขหมุนค้างระหว่างสองค่า ซึ่งทำให้กล่องตรวจจับซ้อนกันในหลักเดียว
อ้างอิงการกำหนดเงื่อนไขเชิงตำแหน่งเพื่อป้องกันการนับตัวเลขซ้ำจาก (Liao et al., 2019)
และ (Martinelli et al., 2023)

การแยกตัวเลขหลักดำซึ่งแทนลูกบาศก์เมตรออกจากหลักแดงซึ่งแทนลิตร ยึดกติกาสีตามมาตรฐาน
ระหว่างประเทศ (International Organization of Legal Metrology, 2024) โดยใช้การกำหนดค่า
ช่วงสี HSV อ้างอิง (Rodríguez et al., 2014) ร่วมกับช่องสี CIELAB a* ซึ่งคงทนต่อแสงสี
อ้างอิง (Alfraheed, 2024) และเทียบเคียงกับผลการแยกสีด้วยการเรียนรู้เชิงลึกใน
(Nguyen Van et al., 2025) และ (Syahfahlevi et al., 2026)

การแปลงภาพเป็นภาพขาวดำเพื่อวิเคราะห์การกระจายตัวของหมึก ใช้วิธีเลือกค่าขีดแบ่งอัตโนมัติ
จากฮิสโตแกรม อ้างอิง (Otsu, 1979)

### ขั้นตอนที่ 6 การแก้ไขภาพเอียง

การประมาณมุมเอียงโดยหมุนแม่แบบไล่ตามช่วงมุมแล้วเลือกมุมที่สหสัมพันธ์สูงสุด อ้างอิงวิธี
ใน (Alves et al., 2026) ซึ่งรายงานความแม่นยำร้อยละ 77.1 ที่ค่าคลาดเคลื่อนไม่เกิน 2.5 องศา
และระบุว่ามีความไม่เสถียรที่สุดที่มุมต่ำ งานนี้จึงปรับปรุงสามประการ ได้แก่ การปรับค่า
สหสัมพันธ์ด้วยค่าปกติ L2 การใช้การเติมขอบแบบจำลองแทนการเติมสีดำ และการค้นแบบ
หยาบไปละเอียดภายในช่วงมุมที่จำกัด

การหมุนภาพด้วยการแปลงเชิงเรขาคณิตดำเนินการผ่านฟังก์ชันของ OpenCV ซึ่งอ้างอิง
(Bradski, 2000) ทั้งนี้ผู้จัดทำยังไม่ได้ตรวจสอบเลข DOI ของรายการนี้ เนื่องจากเป็นบทความ
ในนิตยสารที่ไม่มี DOI กำกับ

### ขั้นตอนที่ 7 การประกอบผลการอ่าน

การเรียงกล่องตัวเลขตามแกนหลักและการกลับลำดับเมื่อตรวจพบว่าภาพกลับหัว อ้างอิงแนวทาง
การแก้ปัญหาความคลาดเคลื่อนจากมุมมองในภาพถ่ายไม่จำกัดสภาพจาก (Laroca et al., 2021)
และ (Salomon et al., 2022) ซึ่งแสดงให้เห็นว่าการทำ Localization ร่วมกับการวิเคราะห์
ตำแหน่งเชิงเรขาคณิตช่วยลดความคลาดเคลื่อนในการอ่านค่าหน้าปัดได้

### ขั้นตอนที่ 8 การสร้างคำตอบ

การตรวจสอบและแปลงโครงสร้างคำตอบเป็น JSON ดำเนินการผ่าน Pydantic ซึ่งอ้างอิง
(Colvin et al., 2026) ทั้งนี้ผู้จัดทำยังไม่ได้ตรวจสอบรายการนี้ในรอบนี้

---

## 4. ตาราง Framework และ Library

เวอร์ชันในตารางเป็นเวอร์ชันที่ติดตั้งจริงใน `uv.lock` ของโครงงาน ณ วันที่จัดทำเอกสาร
แบบแผน APA 7 สำหรับซอฟต์แวร์กำหนดให้ระบุเวอร์ชันที่ใช้งานจริงกำกับเสมอ

| ส่วนประกอบ | เวอร์ชันที่ใช้ | ใช้ในขั้นตอน | รายการอ้างอิง APA 7 | สถานะ |
|---|---|---|---|---|
| Python | 3.15.2 | ทั้งระบบ | (Python Software Foundation, 2026) | ยังไม่ตรวจสอบ |
| FastAPI | 0.165.0 | 1 | (Ramírez, 2018) | จาก apa7.md |
| Uvicorn | 0.54.0 | 1 | (Trylesinski & Christie, 2026) | ตรวจสอบแล้ว |
| Flask | 3.1.3 | 1 | (Pallets, 2010) | จาก apa7.md |
| Pillow | 13.0.0 | 2 | (Pillow contributors, 2026) | ไม่มี CITATION.cff |
| NumPy | 2.5.5 | 3, 5, 6 | (Harris et al., 2020) | ตรวจสอบแล้ว |
| PyTorch | 2.15.0 | 3, 5 | (Paszke et al., 2019) | ตรวจสอบแล้ว |
| TorchVision | 0.29.2 | 3, 5 | (Paszke et al., 2019) | ตรวจสอบแล้ว |
| Transformers | 5.27.0 | 3 | (Wolf et al., 2020) | ตรวจสอบแล้ว |
| OpenCV | 5.1.0.95 | 5, 6 | (Bradski, 2000) | ยังไม่ตรวจสอบ |
| Ultralytics | 8.4.216 | 5 | (Jocher et al., 2026) | ตรวจสอบแล้ว |
| Pydantic | 2.14.4 | 8 | (Colvin et al., 2026) | ตรวจสอบแล้ว |
| Pydantic Settings | 2.16.3 | ทั้งระบบ | (Colvin et al., 2026) | ตรวจสอบแล้ว |
| pytest | 9.2.0 | การทดสอบ | (pytest-dev, 2026) | ไม่มี CITATION.cff |
| uv | 0.13.6 | การจัดการสภาพแวดล้อม | (Astral, 2026) | ไม่มี CITATION.cff |

ข้อสังเกตสำหรับการอ้างอิง: รายการ Transformers มีสถานะเป็นทั้งงานวิจัย (Wolf et al., 2020)
และซอฟต์แวร์ (ไลบรารี Hugging Face Transformers) หากอ้างในฐานะซอฟต์แวร์ ต้องระบุเวอร์ชัน
และผู้จัดทำเพิ่มเติม

รายการ Ultralytics ควรอ้างเป็นบทความวิจัย (Jocher et al., 2026) ไม่ใช่ซอฟต์แวร์
เนื่องจากแฟ้ม `CITATION.cff` ของโครงการกำหนด `preferred-citation` เป็นบทความไว้แล้ว
และบทความนั้นระบุคุณลักษณะ NMS-free ซึ่งตรงกับที่ระบบนี้ใช้จริง

---

## 5. รายการอ้างอิงฉบับเต็ม

### 5.1 รายการที่ตรวจสอบแล้ว

รายการในหัวข้อนี้ ผู้จัดทำเปิด DOI ผ่าน Crossref API หรือ arXiv API แล้วยืนยันว่าชื่อเรื่อง
ผู้แต่ง ปี เลขหน้า และชื่อวารสารหรือการประชุมตรงกับที่อ้างจริง รวมทั้งอ่านไฟล์ต้นฉบับของ
Alves et al. (2026) โดยตรง

Alves, T. S., Costa, J. B., Dutra, Y. B., Melo, T. E., Printes, A. L., & Torné, I. G. (2026). Robust battery rotation estimation for industrial robotics using OpenCV and template matching. In Y. Iano, O. Saotome, R. Arthur, G. H. C. Cabrera, M. Z. Vizuete, & K. K. Patel (Eds.), *Proceedings of the 11th Brazilian Technology Symposium (BTSym'25)* (pp. 51–60). Springer Nature Switzerland. https://doi.org/10.1007/978-3-032-24262-4_6

Harris, C. R., Millman, K. J., van der Walt, S. J., Gommers, R., Virtanen, P., Cournapeau, D., Wieser, E., Taylor, J., Berg, S., Smith, N. J., Kern, R., Picus, M., Hoyer, S., van Kerkwijk, M. H., Brett, M., Haldane, A., del Río, J. F., Wiebe, M., Peterson, P., … Oliphant, T. E. (2020). Array programming with NumPy. *Nature*, *585*(7825), 357–362. https://doi.org/10.1038/s41586-020-2649-2

International Organization of Legal Metrology. (2024). *Water meters for cold potable water and hot water: Part 1. Metrological and technical requirements* (OIML R 49-1:2024). https://www.oiml.org/

Laroca, R., Araujo, A. B., Zanlorensi, L. A., de Almeida, E. C., & Menotti, D. (2021). Towards image-based automatic meter reading in unconstrained scenarios: A robust and efficient approach. *IEEE Access*, *9*, 67569–67584. https://doi.org/10.1109/ACCESS.2021.3077415

Otsu, N. (1979). A threshold selection method from gray-level histograms. *IEEE Transactions on Systems, Man, and Cybernetics*, *9*(1), 62–66. https://doi.org/10.1109/TSMC.1979.4310076

Paszke, A., Gross, S., Massa, F., Lerer, A., Bradbury, J., Chanan, G., Killeen, T., Lin, Z., Gimelshein, N., Antiga, L., Desmaison, A., Köpf, A., Yang, E., DeVito, Z., Raison, M., Tejani, A., Chilamkurthy, S., Steiner, B., Fang, L., … Chintala, S. (2019). PyTorch: An imperative style, high-performance deep learning library. In *Advances in Neural Information Processing Systems 32* (pp. 8024–8035). Curran Associates. https://arxiv.org/abs/1912.01703

Pech-Pacheco, J. L., Cristóbal, G., Chamorro-Martínez, J., & Fernández-Valdivia, J. (2000). Diatom autofocusing in brightfield microscopy: A comparative study. In *Proceedings 15th International Conference on Pattern Recognition (ICPR-2000)* (Vol. 3, pp. 314–317). IEEE. https://doi.org/10.1109/ICPR.2000.903548

Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016). You only look once: Unified, real-time object detection. In *2016 IEEE Conference on Computer Vision and Pattern Recognition (CVPR)* (pp. 779–788). IEEE. https://doi.org/10.1109/CVPR.2016.91

Wolf, T., Debut, L., Sanh, V., Chaumond, J., Delangue, C., Moi, A., Cistac, P., Rault, T., Louf, R., Funtowicz, M., Davison, J., Shleifer, S., von Platen, P., Ma, C., Jernite, Y., Plu, J., Xu, C., Le Scao, T., Gugger, S., … Rush, A. M. (2020). HuggingFace's Transformers: State-of-the-art natural language processing. *arXiv*. https://arxiv.org/abs/1910.03771

Jocher, G., Qiu, J., Liu, M., Lyu, S., Akyon, F. C., & Kalfaoglu, M. E. (2026). Ultralytics YOLO26: Unified real-time end-to-end vision models. *arXiv*. https://doi.org/10.48550/arXiv.2606.03748

Colvin, S., Jolibois, E., Ramezani, H., Garcia Badaracco, A., Dorsey, T., Montague, D., Matveenko, S., Trylesinski, M., Runkle, S., Hewitt, D., Hall, A., & Plot, V. (2026). *Pydantic Validation* (Version 2.14.4) [Computer software]. https://github.com/pydantic/pydantic

Trylesinski, M., & Christie, T. (2026). *Uvicorn* (Version 0.54.0) [Computer software]. https://uvicorn.dev/

### 5.2 รายการที่ยังไม่ได้ตรวจสอบ หรือไม่มีประกาศการอ้างอิงอย่างเป็นทางการ

Bradski, G. (2000). The OpenCV library. *Dr. Dobb's Journal of Software Tools*, *25*(11), 120–125.

CIPA. (2019). *Exchangeable image file format for digital still cameras: Exif Version 2.32* (CIPA DC-008-Translation-2019). Camera & Imaging Products Association.

รายการต่อไปนี้ โครงการต้นทางไม่ได้ประกาศแฟ้ม `CITATION.cff` หรือข้อกำหนดการอ้างอิงอย่างเป็นทางการ
จึงใช้รูปแบบ APA 7 สำหรับซอฟต์แวร์ที่มีหน่วยงานเป็นผู้แต่ง (กลุ่มผู้แต่ง) ซึ่งเป็นแนวปฏิบัติที่ถูกต้อง
ตามแบบแผน แต่ผู้จัดทำเป็นผู้กำหนดรูปแบบเอง ไม่ใช่รูปแบบที่โครงการต้นทางประกาศ ควรแจ้งอาจารย์ผู้ตรวจ

Astral. (2026). *uv* (Version 0.13.6) [Computer software]. https://docs.astral.sh/uv

Pillow contributors. (2026). *Pillow* (Version 13.0.0) [Computer software]. https://python-pillow.org

pytest-dev. (2026). *pytest* (Version 9.2.0) [Computer software]. https://pytest.org

Python Software Foundation. (2026). *Python* (Version 3.15.2) [Computer software]. https://www.python.org

รายการที่เหลือตามตารางในหัวข้อ 2 และ 4 (Alfraheed, 2024; Liao et al., 2019; Martinelli et al., 2023; Nguyen Van et al., 2025; Pallets, 2010; Ramírez, 2018; Rodríguez et al., 2014; Salomon et al., 2022; Syahfahlevi et al., 2026; Tschannen et al., 2025) ปรากฏอยู่ในแฟ้ม `apa7.md` ของโครงงานแล้ว ให้อ้างจากแฟ้มนั้นเพื่อไม่ให้เกิดรายการซ้ำซ้อน

---

## 6. จุดที่ยังไม่มีแหล่งอ้างอิงงานวิจัยรองรับ

รายการต่อไปนี้เป็นขั้นตอนที่ทำงานจริงในระบบ แต่ยังไม่มีงานวิจัยรองรับโดยตรง หากอาจารย์ผู้ตรวจ
ต้องการให้อ้างอิงทุกขั้นตอน จำเป็นต้องหาแหล่งเพิ่มเติมในหัวข้อเหล่านี้

1. **เกณฑ์ Relative Margin ของ Stage 1** เป็นผลการทดลองเฉพาะของโครงงานนี้ ยังไม่มีงานวิจัย
   อื่นใช้เกณฑ์เดียวกัน ควรเขียนอธิบายว่าเป็นวิธีการที่พัฒนาขึ้นเองและแสดงผลการวัดกำกับ
2. **เงื่อนไขตรวจความละเอียดและคอนทราสต์** เป็นค่าที่ตั้งขึ้นเอง ไม่ได้มาจากงานวิจัย
3. **การประมาณตำแหน่ง ROI แบบแถบกลางภาพ** เป็นการตั้งสมมติฐานเชิงเรขาคณิต หากต้องการ
   อ้างอิงควรเปลี่ยนเป็นวิธีที่อ้างอิงได้ หรือระบุชัดว่าเป็นข้อจำกัด
4. **การจัดกลุ่มกล่องด้วยค่า Intersection over Minimum** ผู้จัดทำยังไม่พบงานวิจัยที่นิยามค่านี้
   โดยตรง งานที่อ้างถึงใช้ Intersection over Union ควรตรวจสอบก่อนอ้าง
5. **โปรไฟล์การฉายเพื่อหามุมเอียง** เป็นวิธีคลาสสิกในงานปรับภาพเอกสารตรง แต่ยังไม่ได้เลือก
   งานอ้างอิงที่ยืนยันได้
6. **เกณฑ์เลือกผลรอบการตรวจจับที่ดีกว่า** เป็นกติกาที่โครงงานกำหนดขึ้นเอง
7. **รายการอ้างอิงซอฟต์แวร์** เช่น Uvicorn, Pillow, Pydantic, pytest, uv ต้องตรวจสอบปีและ
   ผู้จัดทำให้ถูกต้องก่อนใช้ เนื่องจากแบบแผน APA 7 การอ้างอิงซอฟต์แวร์ต้องระบุเวอร์ชันที่ใช้จริง

การยืนยันรายการอ้างอิงสามารถทำซ้ำได้โดยเปิด `https://api.crossref.org/works/<DOI>` สำหรับ
รายการที่มี DOI และ `https://export.arxiv.org/api/query?id_list=<arXiv ID>` สำหรับรายการ
ที่อยู่บน arXiv

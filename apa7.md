# Academic Literature Review & Bibliography (APA 7th Edition)
## Automatic Water Meter OCR System: SigLIP 2 & YOLO26 Architecture

This document compiles peer-reviewed journal articles and benchmark studies underpinning the two-stage water meter OCR architecture. Each entry includes full APA 7th citation details, journal quality verification (Scimago SJR Quartile / Publisher), and a concise synthesis of technical relevance to our pipeline.

---

### 1. Foundational Architecture & Benchmark Dataset

**Citation (APA 7th):**  
Laroca, R., Araujo, A. B., Zanlorensi, L. A., de Almeida, E. C., & Menotti, D. (2021). Towards image-based automatic meter reading in unconstrained scenarios: A robust and efficient approach. *IEEE Access*, *9*, 67569–67584. https://doi.org/10.1109/ACCESS.2021.3077415

- **Journal Quality Check:** Q1 (Scimago / JCR), SJR ~0.92, Publisher: IEEE.
- **Relevance to System:** Provides the foundational two-stage detection-and-recognition methodology for reading utility meters under unconstrained environmental conditions (severe angles, specular glare, dust, and varying illumination). Introduced benchmark evaluation metrics for character-level and meter-level recognition accuracy.

---

### 2. The Mechanical Rolling Half-Digit Problem & Grid Constraints

**Citation (APA 7th):**  
Liao, S., Zhou, P., Wang, L., & Su, S. (2019). Reading digital numbers of water meter with deep learning based object detector. In *Pattern Recognition and Computer Vision* (PRCV 2019), Lecture Notes in Computer Science (Vol. 11858, pp. 280–291). Springer. https://doi.org/10.1007/978-3-030-31726-3_24

- **Quality Check:** Peer-reviewed Conference Proceedings (PRCV / Springer LNCS), Benchmark source for the public XMU-W-M dataset.
- **Relevance to System:** Systematically defines and addresses the "half-character" or rolling-wheel problem in mechanical odometer drums, where numbers transition vertically between states. Formulates digit reading via bounding box spatial constraints along the horizontal axis, preventing duplicate-digit collision errors.

---

### 3. Deep Learning for Real-World Water Meter Reading & Smart Grids

**Citation (APA 7th):**  
Martinelli, F., Mercaldo, F., & Santone, A. (2023). Water meter reading for smart grid monitoring. *Sensors*, *23*(1), Article 75. https://doi.org/10.3390/s23010075

- **Journal Quality Check:** Q1 / Q2 (Scimago / JCR), SJR ~0.80, Publisher: MDPI.
- **Relevance to System:** Validates lightweight real-time object detection models for automatic digit localization on water meters in real-world municipal deployments. Demonstrates high resilience against perspective distortions and low-light environments.

---

### 4. Unconstrained Dial & Pointer Angle Estimation

**Citation (APA 7th):**  
Salomon, G., Laroca, R., & Menotti, D. (2022). Image-based automatic dial meter reading in unconstrained scenarios. *Measurement*, *204*, Article 112025. https://doi.org/10.1016/j.measurement.2022.112025

- **Journal Quality Check:** Q1 (Scimago / JCR), Impact Factor ~5.6, Publisher: Elsevier.
- **Relevance to System:** Outlines robust regression methodologies for analog pointer meters (circular dials measuring sub-liter units), demonstrating how bounding-box localization couples with angle prediction to eliminate parallax errors.

---

### 5. Multi-Model Evaluation on Mechanical Water Meters

**Citation (APA 7th):**  
Liang, Y., Liao, Y., Li, S., Wang, Y., & Chen, X. (2022). Research on water meter reading recognition based on deep learning. *Scientific Reports*, *12*(1), Article 13248. https://doi.org/10.1038/s41598-022-17255-3

- **Journal Quality Check:** Q1 (Scimago / JCR), Impact Factor ~4.6, Publisher: Nature Portfolio.
- **Relevance to System:** Provides an empirical performance comparison across object detection backbones (Faster R-CNN, SSD, YOLO) on stained, aged, and rusted utility meters, showing that modern one-stage and NMS-free detectors offer the highest inference speed with equivalent or superior mAP.

---

### 6. Stage 1 Visual Grounding & Quality Gatekeeper (SigLIP 2)

**Citation (APA 7th):**  
Tschannen, M., Zhai, X., Beyer, L., Mustafa, B., Haris, M., & Houlsby, N. (2025). *SigLIP 2: Multilingual vision-language encoders with improved semantic understanding, localization, and dense features* (arXiv:2502.14786). arXiv. https://doi.org/10.48550/arXiv.2502.14786

- **Quality Check:** Pre-print & Model Architecture by Google Research / Google DeepMind.
- **Relevance to System:** Powers Stage 1 of our pipeline. SigLIP 2's sigmoid loss and dense localization features provide zero-shot image validation (rejecting non-meter images or unreadable blur) and semantic region-of-interest (ROI) grounding prior to digit decoding.

---

### 7. Baseline Inspiration Project

**Citation (APA 7th):**  
Radyhin, A. (2023). *OCR-Water-Meter: Reading water meter values using deep learning* [Source code repository]. GitHub. https://github.com/Andrii-Radyhin/OCR-Water-Meter

- **Relevance to System:** Primary project inspiration. Established the two-stage paradigm (U-Net segmentation for counter localization + Faster R-CNN for digit recognition). Our design modernizes this architecture by replacing U-Net with SigLIP 2 for semantic verification/ROI guidance, and replacing Faster R-CNN with YOLO26 for high-speed, NMS-free digit sequence decoding.

---

### 8. High-Performance Asynchronous Web API Service (FastAPI)

**Citation (APA 7th):**  
Ramírez, S. (2018). *FastAPI: Modern, high-performance, web framework for building APIs with Python 3.8+* [Computer software]. https://github.com/fastapi/fastapi  
- **Documentation & Source:** https://fastapi.tiangolo.com  
- **Relevance to System:** Powers the primary asynchronous REST API service layer. Provides high-throughput non-blocking request handling, automatic request validation via Pydantic v2, native OpenAPI (Swagger/ReDoc) schema generation, and efficient streaming file upload processing for computer vision model inference.

---

### 9. Lightweight WSGI Service Adapter (Flask)

**Citation (APA 7th):**  
Pallets. (2010). *Flask: A lightweight WSGI web application framework* [Computer software]. https://github.com/pallets/flask  
- **Documentation & Source:** https://flask.palletsprojects.com  
- **Relevance to System:** Powers the secondary backward-compatibility service adapter. Provides a lightweight, minimalist WSGI microframework wrapper around the core inference pipeline for seamless integration into legacy Python backends and testing environments.

---

### 10. International Metrological Color Convention (Cubic Meters vs. Liters)

**Citation (APA 7th):**  
International Organization of Legal Metrology. (2024). *Water meters for cold potable water and hot water: Part 1. Metrological and technical requirements* (OIML R 49-1:2024). https://www.oiml.org/

- **Quality Check:** International Legal Metrology Standard (OIML).
- **Relevance to System:** Establishes the formal color-coding rule for water meter indicating devices: **black** designates the cubic metre ($\text{m}^3$) and its integer multiples, whereas **red** designates sub-multiples of a cubic metre (liters / fractional decimals) on numbers, wheels, pointers, or aperture frames. Our monotonic suffix-partition solver in `ColorUnitSeparator` enforces this physical constraint (contiguous black $\text{m}^3$ prefix followed by contiguous red liter suffix).

---

### 11. HSV Chromatic Segmentation for Red Decimal Dials

**Citation (APA 7th):**  
Rodríguez, M., Berdugo, G., Jabba, D., Calle, M., & Jimeno, M. (2014). HD_MR: A new algorithm for number recognition in electrical meters. *Turkish Journal of Electrical Engineering & Computer Sciences*, *22*(1), 87–96. https://doi.org/10.3906/elk-1202-34

- **Quality Check:** Peer-reviewed Journal (TÜBİTAK Academic Journals, indexed in SCIE / Scopus).
- **Relevance to System:** Introduces dual-range **HSV (Hue, Saturation, Value)** thresholding to decouple chromaticity from uneven ambient illumination and protective-glass reflections, isolating red-colored / red-framed decimal digits from black integer wheels before sequence reconstruction.

---

### 12. Multi-Color-Space Illumination Robustness (HSV & CIELAB $L^*a^*b^*$)

**Citation (APA 7th):**  
Alfraheed, M. (2024). Computer vision-based method for digitizing the surface of the dial instrument and tracking the pointer's movement. *Jordan Journal of Electrical Engineering*, *10*(3), 397–414. https://doi.org/10.5455/jjee.204-1700170952

- **Quality Check:** Peer-reviewed Journal (Scopus-indexed).
- **Relevance to System:** Benchmarks RGB, HSV, YCbCr, and CIELAB ($L^*a^*b^*$) color spaces on analog meter faces under glare and cast shadows. Demonstrates that combining HSV hue masking with the **CIELAB $a^*$ (green-to-red opponent) channel** eliminates false positives from warm shadows on black digits while preserving faded crimson/red liter indicators.

---

### 13. Deep Learning Separation of Black ($\text{m}^3$) and Red (Liter) Water Meter Digits

**Citation (APA 7th):**  
Nguyen Van, B., Hoang Nguyen, A., Tran-Trung, K., Ho Huong, T., Duong Thi Hong, H., Nguyen Trung, H., & Truong Hoang, V. (2025). Water meter reading based on text recognition techniques and deep learning. *IEEE Access*, *13*, 41422–41434. https://doi.org/10.1109/ACCESS.2025.3547225

- **Quality Check:** Q1 (Scimago / JCR), Publisher: IEEE.
- **Relevance to System:** Models mechanical water meter displays explicitly according to their dual-color numerical layout (black digits indicating billing volume in $\text{m}^3$ and red digits indicating fractional liters), validating two-stage region localization followed by color-aware sequence parsing.

---

### 14. YOLO + OCR Color-Aware Water Meter Digit Recognition

**Citation (APA 7th):**  
Syahfahlevi, F. A., Sudianto, S., & Sa'adah, A. (2026). Enhancing water meter digit recognition using YOLO-OCR. *Engineering, Technology & Applied Science Research*, *16*(3), 34838–34846. https://doi.org/10.48084/etasr.17291

- **Quality Check:** Peer-reviewed Journal (Scopus / Web of Science ESCI indexed).
- **Relevance to System:** Demonstrates a YOLO + OCR recognition pipeline explicitly distinguishing black cubic-meter integers from red liter decimal counters to prevent 1000× unit-scaling errors in automated municipal water billing.

---

### 15. In-Plane Rotation Estimation via OpenCV Template Matching

**Citation (APA 7th):**  
Alves, T. S., Costa, J. B., Dutra, Y. B., Melo, T. E., Printes, A. L., & Torné, I. G. (2026). Robust battery rotation estimation for industrial robotics using OpenCV and template matching. In Y. Iano, O. Saotome, R. Arthur, G. H. C. Cabrera, M. Z. Vizuete, & K. K. Patel (Eds.), *Proceedings of the 11th Brazilian Technology Symposium (BTSym'25)* (pp. 51–60). Springer Nature Switzerland. https://doi.org/10.1007/978-3-032-24262-4_6

- **Quality Check:** Peer-reviewed conference proceedings (BTSym / Springer SIST series), Publisher: Springer Nature Switzerland.
- **Relevance to System:** Source of the in-plane rotation and deskew stage implemented in `rotation.py`. The paper segments an object by HSV mask, locates its blob centre through Canny + `findContours` + `contourArea`, crops tightly to avoid wasted computation, then rotates a candidate template through an angle range and keeps the angle with the highest `cv2.matchTemplate` correlation (`TM_CCORR`), shrinking the template beforehand to limit the empty wedges that rotation creates in the corners. It reports 77.1 % of samples within a 2.5° error over a 0–45° range, with the worst stability at low angles (0–10°) where neighbouring correlation coefficients are nearly equal — a caution we carry into our own accuracy claims.
- **Deviations in our adaptation:** The paper's object is a circular CR2450 battery, which carries no intrinsic orientation cue, so a template is mandatory. A row of meter digits *does* carry that cue, so the default estimator fits a line through the detected digit boxes and requires no reference asset; the template search is retained as an optional path (`OCR_ROTATION_TEMPLATE_PATH`). We additionally normalise the correlation by the rotated template's L2 norm, because raw `TM_CCORR` is not amplitude-normalised and therefore rewards angles that merely retain more in-frame pixels, and we use `BORDER_REPLICATE` when deskewing to remove the dark corner wedges the paper itself reports.



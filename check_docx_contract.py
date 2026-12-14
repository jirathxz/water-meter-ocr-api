# -*- coding: utf-8 -*-
"""Standalone checker for the AGENT.md §9 formatting contract.

Usage:
    python -X utf8 check_docx_contract.py [file.docx]

Reads the shipped .docx package with lxml only (no rebuild, no Word) and prints
PASS/FAIL per contract item. Item numbers match AGENT.md §9.

Scope notes learned from the real file (2026-12-09):
  * The template cover uses the Heading1 style for its own lines, so "1 Heading1"
    means exactly one Heading1 carrying a <w:br/> (the chapter title).
  * The cover is not a separate section; cover spacers are empty body paragraphs
    before the first Heading2.
  * Runs may legitimately have no rPr at all and inherit the (Thai-patched) style,
    so item 13 asserts the effective invariant: nothing carries en-US and every
    rFonts that is present names a complex-script face.
"""
import re
import sys
import zipfile
from collections import Counter

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
WP = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
M = f"{{{W}}}"
EMU_LIMIT = 5400000  # 150 mm
THAI_FONT = "TH Sarabun New"


def q(name):
    return f"{M}{name}"


def pstyle(p):
    pPr = p.find(q("pPr"))
    if pPr is None:
        return None
    st = pPr.find(q("pStyle"))
    return st.get(q("val")) if st is not None else None


def runs_with_text(el):
    return [r for r in el.findall(f".//{q('r')}") if r.findall(q("t"))]


def inside_table(el, body):
    n = el.getparent()
    while n is not None and n is not body:
        if n.tag == q("tbl"):
            return True
        n = n.getparent()
    return False


def main(path):
    with zipfile.ZipFile(path) as z:
        parts = {n: z.read(n) for n in z.namelist() if n.endswith(".xml")}
    doc = etree.fromstring(parts["word/document.xml"])
    styles_parts = {k: v for k, v in parts.items() if k.startswith("word/styles")}
    text_parts = {k: v for k, v in parts.items()
                  if k.startswith(("word/document", "word/header", "word/footer"))}
    body = doc.find(q("body"))
    paras = [p for p in body.iter(q("p")) if p.getparent() is body]
    in_table = [p for p in body.iter(q("p")) if p.getparent() is not body]

    results = []

    def check(num, label, ok, detail=""):
        results.append((num, label, bool(ok), detail))

    # 1 — ZWSP ------------------------------------------------------------
    zwsp = sum(v.decode("utf-8", "replace").count("\u200b") for v in text_parts.values())
    check(1, "ZWSP = 0", zwsp == 0, f"count={zwsp}")

    # 2/3/4 — hard prohibitions -------------------------------------------
    counts = {
        "numPr": len(doc.findall(f".//{q('numPr')}")),
        "pBdr": len(doc.findall(f".//{q('pBdr')}")),
        "wp:anchor": len(doc.findall(f".//{{{WP}}}anchor")),
    }
    check(2, "no bullet (w:numPr)", counts["numPr"] == 0, f"count={counts['numPr']}")
    check(3, "no horizontal rule (w:pBdr)", counts["pBdr"] == 0, f"count={counts['pBdr']}")
    check(4, "no floating image (wp:anchor)", counts["wp:anchor"] == 0, f"count={counts['wp:anchor']}")

    # 5 — 14 pt only inside tables ----------------------------------------
    bad14 = []
    for r in runs_with_text(doc):
        if inside_table(r, body):
            continue
        for tag in ("sz", "szCs"):
            for e in r.findall(q(tag)):
                if e.get(q("val")) == "28":
                    bad14.append("".join(t.text or "" for t in r.findall(q("t")))[:40])
    check(5, "no 14 pt outside tables", not bad14, f"count={len(bad14)} {bad14[:3]}")

    # 6 — Normal style -----------------------------------------------------
    normal = next(s for s in etree.fromstring(parts["word/styles.xml"]).findall(q("style"))
                  if s.get(q("styleId")) == "Normal")
    sp = normal.find(f"{q('pPr')}/{q('spacing')}")
    jc = normal.find(f"{q('pPr')}/{q('jc')}")
    ok6 = (sp is not None and sp.get(q("after")) == "0" and sp.get(q("line")) == "240"
           and sp.get(q("lineRule")) == "auto" and jc is not None
           and jc.get(q("val")) == "thaiDistribute")
    check(6, "Normal after=0 line=240 auto + thaiDistribute", ok6,
          f"after={sp.get(q('after')) if sp is not None else None} "
          f"line={sp.get(q('line')) if sp is not None else None} "
          f"jc={jc.get(q('val')) if jc is not None else None}")

    # 7 — real tabs, zero ruler indent ------------------------------------
    lead = Counter()
    ind_bad = []
    for p in paras:
        pPr = p.find(q("pPr"))
        if pPr is not None:
            ind = pPr.find(q("ind"))
            if ind is not None and any(ind.get(q(a)) not in (None, "0")
                                       for a in ("left", "firstLine", "right")):
                ind_bad.append("".join(t.text or "" for t in p.findall(f".//{q('t')}"))[:30])
        n = 0
        for r in p.findall(q("r")):
            hit_t = False
            for child in r:
                if child.tag == q("tab"):
                    n += 1
                elif child.tag == q("t"):
                    hit_t = True
                    break
            if hit_t:
                break
        lead[n] += 1
    check(7, "real leading tabs + zero ruler indent", not ind_bad and lead[1] > 0,
          f"tabs={dict(sorted(lead.items()))} indented={len(ind_bad)}")

    # 8 — captions and emphasis -------------------------------------------
    texts = ["".join(t.text or "" for t in p.findall(f".//{q('t')}")) for p in paras]
    cap_colon = [t for t in texts if re.match(r"\s*(ภาพที่|ตารางที่)\s*\d+\.\d+\s*:", t)]
    star = [t for t in texts if re.search(r"\*\S[^*]{0,120}\*", t) or t.strip().startswith("*")]
    check(8, "caption has no ':' and no emphasis '*'", not cap_colon and not star,
          f"colon={len(cap_colon)} star={len(star)}")

    # 9 — chapter title: exactly one Heading1 with a soft break -----------
    ch = [p for p in paras if pstyle(p) == "Heading1" and p.findall(f".//{q('br')}")]
    other_h1 = [p for p in paras if pstyle(p) == "Heading1" and not p.findall(f".//{q('br')}")]
    ok9 = len(ch) == 1
    check(9, "1 chapter heading = Heading1 + <w:br/>", ok9,
          f"chapter={len(ch)} cover_lines={len(other_h1)}")

    # 10 — no Heading3/Heading4 -------------------------------------------
    deep = [p for p in paras if pstyle(p) in ("Heading3", "Heading4")]
    check(10, "no Heading3/Heading4 paragraphs", not deep, f"count={len(deep)}")

    # 11 — image size -------------------------------------------------------
    widths = [int(e.get("cx")) for e in doc.findall(f".//{{{WP}}}extent")]
    check(11, "every image <= 150 mm", not widths or max(widths) <= EMU_LIMIT,
          f"count={len(widths)} max_cx={max(widths) if widths else None}")

    # 12 — keepNext on the real headings ----------------------------------
    no_keep = [("".join(t.text or "" for t in p.findall(f".//{q('t')}")) or "(br)")[:30]
               for p in paras
               if (pstyle(p) in ("Heading1", "Heading2"))
               and (pstyle(p) == "Heading2" or p.findall(f".//{q('br')}"))
               and (p.find(q("pPr")) is None or p.find(q("pPr")).find(q("keepNext")) is None)]
    check(12, "chapter Heading1 + Heading2 carry keepNext", not no_keep, f"missing={no_keep[:3]}")

    # 13 — Thai-safe runs (effective invariant) ----------------------------
    style_blob = b"".join(styles_parts.values())
    en_in_styles = len(re.findall(rb'w:lang[^>]*w:val="en-US"', style_blob))
    en_lang = []
    for r in runs_with_text(doc):
        for lg in r.findall(f".//{q('lang')}"):
            if lg.get(q("val")) == "en-US":
                en_lang.append("".join(t.text or "" for t in r.findall(q("t")))[:30])
    bad_fonts = []
    styled = 0
    for r in runs_with_text(doc):
        rPr = r.find(q("rPr"))
        if rPr is None:
            continue
        rf = rPr.find(q("rFonts"))
        if rf is not None and rf.get(q("cs")) not in (None, THAI_FONT):
            bad_fonts.append("".join(t.text or "" for t in r.findall(q("t")))[:30])
        if (rf is not None and rf.get(q("cs")) == THAI_FONT and rPr.find(q("cs")) is not None
                and rPr.find(q("lang")) is not None
                and rPr.find(q("lang")).get(q("val")) == "th-TH"):
            styled += 1
    ok13 = not en_in_styles and not en_lang and not bad_fonts
    check(13, "no en-US anywhere; rFonts.cs sane", ok13,
          f"styles_en={en_in_styles} runs_en={len(en_lang)} bad_cs={len(bad_fonts)} "
          f"explicit_thai_runs={styled}/{len(runs_with_text(doc))}")

    # 14 — empty paragraphs only in the cover block ------------------------
    first_h2 = next((i for i, p in enumerate(paras) if pstyle(p) == "Heading2"), len(paras))
    empt = [i for i, p in enumerate(paras)
            if not "".join(t.text or "" for t in p.findall(f".//{q('t')}")).strip()
            and not p.findall(f".//{q('drawing')}")]
    after = [i for i in empt if i >= first_h2]
    check(14, "no empty paragraph after the cover", not after,
          f"cover_spacers={len(empt) - len(after)} after_cover={len(after)} first_h2={first_h2}")

    # ---------------------------------------------------------------- report
    print(f"file: {path}")
    print(f"body paragraphs: {len(paras)}  table-cell paragraphs: {len(in_table)}  "
          f"tables: {len(doc.findall(f'.//{q(chr(116) + chr(98) + chr(108))}'))}")
    print("-" * 78)
    fails = 0
    for num, label, ok, detail in results:
        fails += 0 if ok else 1
        print(f"[{'PASS' if ok else 'FAIL'}] {num:>2}. {label:<42} {detail}")
    print("-" * 78)
    print("ALL PASS" if not fails else f"{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "chapter-1-renew.docx"))

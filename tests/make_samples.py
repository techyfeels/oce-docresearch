"""Generate synthetic test documents for the acceptance tests.

These stand in for OCE's real test documents (to be supplied by OCE).
Creates: text plan PDF, scanned (image-only) plan PDF, Word addendum (.docx and
legacy .doc), Excel schedule (.xlsx and legacy .xls), .txt, .csv and
no-match files.

Usage:  python tests/make_samples.py [output_dir]
"""
from __future__ import annotations

import io
import os
import pathlib
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "samples")

ARCH_C = (24 * 72, 18 * 72)  # 24" x 18" sheet in points


def plan_pdf(path):
    from reportlab.lib.colors import black, grey
    from reportlab.pdfgen import canvas

    W, H = ARCH_C
    c = canvas.Canvas(path, pagesize=ARCH_C)

    def frame(sheet, title):
        c.setStrokeColor(black)
        c.setLineWidth(2)
        c.rect(36, 36, W - 72, H - 72)
        # title block bottom-right
        c.rect(W - 36 - 360, 36, 360, 140)
        c.setFont("Helvetica-Bold", 28)
        c.drawString(W - 36 - 340, 120, sheet)
        c.setFont("Helvetica", 14)
        c.drawString(W - 36 - 340, 90, title)
        c.drawString(W - 36 - 340, 64, "RIVERSIDE ELEMENTARY - PHASE 2")
        c.drawString(W - 36 - 340, 46, "PROJECT NO. 24-118   DATE 03/14/2026")

    # --- Page 1: floor plan with general notes
    frame("A-101", "FIRST FLOOR PLAN")
    c.setLineWidth(6)
    c.setStrokeColor(grey)
    for x0, y0, x1, y1 in [(120, 300, 1100, 300), (120, 300, 120, 1150), (1100, 300, 1100, 1150),
                           (120, 1150, 1100, 1150), (500, 300, 500, 1150), (800, 700, 1100, 700)]:
        c.line(x0, y0, x1, y1)
    c.setFont("Helvetica", 16)
    c.drawString(250, 800, "CLASSROOM 104")
    c.drawString(600, 900, "CORRIDOR 100")
    c.drawString(850, 500, "STORAGE 106")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(520, 720, "P1")
    c.drawString(810, 720, "P3")
    c.setFillColor(black)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(1200, 1150, "GENERAL NOTES")
    c.setFont("Helvetica", 14)
    notes = [
        '1. ALL INTERIOR PARTITIONS SHALL BE 5/8" TYPE X GYP. BD. ON',
        '   3-5/8" 20 GA. MTL STUDS AT 16" O.C. UNLESS NOTED OTHERWISE.',
        "2. REFER TO SHEET A-501 FOR PARTITION TYPES AND UL ASSEMBLIES.",
        "3. PROVIDE CORNER BEAD AT ALL OUTSIDE CORNERS.",
        "4. RATED PARTITIONS TO DECK WITH DEFLECTION TRACK.",
        "5. CONTRACTOR TO VERIFY ALL DIMENSIONS IN FIELD.",
    ]
    for i, n in enumerate(notes):
        c.drawString(1200, 1110 - i * 26, n)
    c.showPage()

    # --- Page 2: partition types
    frame("A-501", "PARTITION TYPES")
    c.setFont("Helvetica-Bold", 20)
    c.drawString(120, 1150, "PARTITION TYPES")
    c.setFont("Helvetica", 14)
    rows = [
        ("P1", "1-HR FIRE RATED - UL DESIGN U419", '(1) LAYER 5/8" TYPE X GWB EACH SIDE, 3-5/8" METAL STUD'),
        ("P2", "NON-RATED", '(1) LAYER 5/8" GYPSUM BOARD EACH SIDE, SOUND ATTENUATION BATT'),
        ("P3", "2-HR SHAFT WALL - UL DES U415", '1" SHAFTLINER, (2) LAYERS 5/8" TYPE C, C-H STUDS'),
        ("P4", "WET AREAS", "5/8\" MOISTURE-RESISTANT GYPSUM, CEMENT BOARD AT TILE"),
    ]
    y = 1080
    for t, rating, desc in rows:
        c.rect(120, y - 60, 120, 80)
        c.setFont("Helvetica-Bold", 22)
        c.drawString(160, y - 30, t)
        c.setFont("Helvetica", 14)
        c.drawString(270, y, rating)
        c.drawString(270, y - 26, desc)
        y -= 140
    c.setFont("Helvetica-Bold", 16)
    c.drawString(120, 420, "FINISH NOTES")
    c.setFont("Helvetica", 14)
    c.drawString(120, 390, "PROVIDE LEVEL 5 FINISH AT ALL CORRIDOR WALLS. LEVEL 4 ELSEWHERE.")
    c.drawString(120, 364, "INSTALL CONTROL JOINTS AT MAXIMUM 30'-0\" O.C.")
    # vertical note (rotated text) - only found when ocr_rotations includes 90 on scans
    c.saveState()
    c.translate(1600, 300)
    c.rotate(90)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(0, 0, "RESILIENT CHANNEL AT CEILINGS")
    c.restoreState()
    c.showPage()
    c.save()


def scanned_pdf(src_pdf, path, dpi=200):
    """Rasterise a PDF like a scanner would (slight skew, noise, JPEG) - image only, no text layer."""
    import pymupdf
    from PIL import Image, ImageFilter

    random.seed(7)
    src = pymupdf.open(src_pdf)
    out = pymupdf.open()
    for page in src:
        pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY)
        img = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        img = img.rotate(0.4, expand=False, fillcolor=255, resample=Image.BICUBIC)
        img = img.filter(ImageFilter.GaussianBlur(0.6))
        px = img.load()
        for _ in range(int(img.width * img.height * 0.002)):  # speckle noise
            px[random.randrange(img.width), random.randrange(img.height)] = random.choice((0, 90, 160))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=70)
        p = out.new_page(width=page.rect.width, height=page.rect.height)
        p.insert_image(p.rect, stream=buf.getvalue())
    out.save(path, deflate=True)
    assert all(not pg.get_text().strip() for pg in out), "scan must have no text layer"


def addendum_docx(path):
    import docx

    d = docx.Document()
    d.add_heading("ADDENDUM NO. 1", 0)
    d.add_paragraph("Project: Riverside Elementary - Phase 2    Date: March 21, 2026")
    d.add_heading("Changes to Specifications", 1)
    d.add_paragraph("Item 1: Section 09 21 16 Gypsum Board Assemblies - Revise paragraph 2.2.A to "
                    "require Type C gypsum board at all 2-hour shaft enclosures.")
    d.add_paragraph("Item 2: Add corner bead at all exposed outside corners in corridors.")
    d.add_heading("Changes to Drawings", 1)
    t = d.add_table(rows=1, cols=3)
    t.style = "Table Grid"
    for i, h in enumerate(["Sheet", "Change", "Remarks"]):
        t.rows[0].cells[i].text = h
    for row in [("A-501", "Partition P2: add resilient channel one side", "Acoustic upgrade"),
                ("A-101", "Corridor walls to receive abuse resistant board to 8'-0\" AFF", "Owner request")]:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = v
    d.sections[0].footer.paragraphs[0].text = "Addendum 1 - Page 1 of 1"
    d.save(path)


def schedule_xlsx(path):
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "Partition Schedule"
    ws.append(["Type", "Description", "UL Design", "Rating", "Stud"])
    ws.append(["P1", '5/8" Type X GWB each side', "UL U419", "1 HR", '3-5/8" 20ga'])
    ws.append(["P3", "Shaft wall - 1\" shaftliner + (2) 5/8\" Type C", "UL U415", "2 HR", "2-1/2\" C-H"])
    ws.append(["P5", "Furring channel at CMU, 5/8\" gypsum board", "-", "Non-rated", '7/8" hat'])
    ws2 = wb.create_sheet("Finish Schedule")
    ws2.append(["Room", "Wall Finish", "Notes"])
    ws2.append(["Corridor 100", "Level 5", "Abuse resistant to 8'-0\""])
    ws2.append(["Classroom 104", "Level 4", "Paint"])
    wb.save(path)


def libreoffice_convert(src, fmt, out_dir):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from docsearch.extractors import find_soffice  # same lookup as the module (Windows/macOS paths)
    soffice = find_soffice({})
    if not soffice:
        print(f"  (LibreOffice not found - skipping legacy .{fmt} sample)")
        return None
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([soffice, "--headless", "--norestore", "-env:UserInstallation=" + pathlib.Path(prof).as_uri(),
                        "--convert-to", fmt, "--outdir", out_dir, src],
                       capture_output=True, timeout=180)
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(src))[0] + "." + fmt)
    return out if os.path.isfile(out) else None


def no_match_files(out):
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
    import docx

    c = canvas.Canvas(os.path.join(out, "G_electrical_only.pdf"), pagesize=letter)
    c.setFont("Helvetica", 12)
    for i, line in enumerate(["E-201 POWER PLAN", "PANEL LP-1  208Y/120V  225A MLO",
                              "CIRCUIT 12: 20A 1P RECEPTACLES CLASSROOM",
                              "ALL CONDUCTORS COPPER THHN, MINIMUM #12 AWG"]):
        c.drawString(72, 700 - i * 20, line)
    c.save()
    d = docx.Document()
    d.add_paragraph("Meeting minutes: parking lot striping and landscaping schedule.")
    d.save(os.path.join(out, "G_minutes_no_terms.docx"))


def main():
    os.makedirs(OUT, exist_ok=True)
    mixed = os.path.join(OUT, "E_mixed_project")
    os.makedirs(mixed, exist_ok=True)

    print("Creating samples in", OUT)
    plan_pdf(os.path.join(OUT, "A_plan_text.pdf"))
    scanned_pdf(os.path.join(OUT, "A_plan_text.pdf"), os.path.join(OUT, "B_plan_scanned.pdf"))
    addendum_docx(os.path.join(OUT, "C_addendum_01.docx"))
    schedule_xlsx(os.path.join(OUT, "D_partition_schedule.xlsx"))
    libreoffice_convert(os.path.join(OUT, "C_addendum_01.docx"), "doc", OUT)
    libreoffice_convert(os.path.join(OUT, "D_partition_schedule.xlsx"), "xls", OUT)
    with open(os.path.join(OUT, "C_rfi_response.txt"), "w", encoding="utf-8") as fh:
        fh.write("RFI 007 RESPONSE\n\nConfirm deflection track at head of all rated partitions.\n"
                 "Metal stud gauge per structural.\n")
    with open(os.path.join(OUT, "D_wall_types.csv"), "w", encoding="utf-8", newline="") as fh:
        fh.write("Type,Description,Rating\nP1,5/8 in Type X gypsum board,1 HR\nP6,Shaft wall,2 HR\n")
    no_match_files(OUT)

    shutil.copy(os.path.join(OUT, "A_plan_text.pdf"), mixed)
    shutil.copy(os.path.join(OUT, "C_addendum_01.docx"), mixed)
    shutil.copy(os.path.join(OUT, "D_partition_schedule.xlsx"), mixed)
    for f in sorted(os.listdir(OUT)):
        print("  ", f)


if __name__ == "__main__":
    main()

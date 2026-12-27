"""Create fake supplier invoices for testing. All companies are made up.

Run:  python samples/make_samples.py
"""

import io
from pathlib import Path

import pdfplumber
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

OUT = Path(__file__).parent


def table(c, x, y, rows, widths, header=True):
    for i, row in enumerate(rows):
        cx = x
        c.setFont("Helvetica-Bold" if header and i == 0 else "Helvetica", 9.5)
        for cell, w in zip(row, widths):
            if isinstance(cell, str) and cell[:1].isdigit() and i > 0 or (i == 0 and cell in ("Qty", "Unit price", "Amount")):
                c.drawRightString(cx + w - 6, y, cell)
            else:
                c.drawString(cx + 4, y, cell)
            cx += w
        if i == 0 and header:
            c.line(x, y - 5, x + sum(widths), y - 5)
        y -= 18
    return y


def invoice_classic(path):
    """Clean US-style invoice with labels on the right."""
    c = canvas.Canvas(str(path), pagesize=LETTER)
    W, H = LETTER
    c.setFont("Helvetica-Bold", 18)
    c.drawString(50, H - 60, "Northwind Paper Supply Co.")
    c.setFont("Helvetica", 9.5)
    for i, line in enumerate(["412 Harbor Street", "Portland, OR 97204", "billing@northwindpaper.example"]):
        c.drawString(50, H - 78 - i * 13, line)

    c.setFont("Helvetica-Bold", 22)
    c.drawRightString(W - 50, H - 60, "INVOICE")
    c.setFont("Helvetica", 10)
    for i, line in enumerate(["Invoice Number: NW-20481", "Invoice Date: 2026-11-03", "Due Date: 2026-12-03"]):
        c.drawRightString(W - 50, H - 82 - i * 14, line)

    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, H - 150, "Bill To")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 164, "Brightline Studio LLC")
    c.drawString(50, H - 177, "88 Elm Avenue, Austin, TX 78701")

    rows = [
        ["Description", "Qty", "Unit price", "Amount"],
        ["A4 copy paper, 80gsm (box of 5 reams)", "12", "24.50", "294.00"],
        ["Recycled kraft envelopes (pack of 500)", "4", "38.75", "155.00"],
        ["Archival storage boxes", "10", "9.90", "99.00"],
    ]
    y = table(c, 50, H - 230, rows, [300, 50, 80, 80])
    c.line(50, y + 8, 530, y + 8)
    c.setFont("Helvetica", 10)
    c.drawString(380, y - 10, "Subtotal:")
    c.drawRightString(526, y - 10, "$548.00")
    c.drawString(380, y - 26, "Tax (8.25%):")
    c.drawRightString(526, y - 26, "$45.21")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(380, y - 46, "Total Due:")
    c.drawRightString(526, y - 46, "$593.21")
    c.setFont("Helvetica", 9)
    c.drawString(50, 60, "Payment terms: Net 30. Currency: USD.")
    c.save()


def invoice_eu(path):
    """European layout: VAT, euro amounts, day-first dates, header block on the left."""
    c = canvas.Canvas(str(path), pagesize=A4)
    W, H = A4
    c.setFillColor(colors.HexColor("#0f4c5c"))
    c.rect(0, H - 90, W, 90, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(40, H - 50, "Kestrel Logistics GmbH")
    c.setFont("Helvetica", 9)
    c.drawString(40, H - 68, "Hafenstrasse 12, 20457 Hamburg  |  VAT ID DE000000000")
    c.setFillColor(colors.black)

    c.setFont("Helvetica-Bold", 14)
    c.drawString(40, H - 130, "Tax Invoice")
    c.setFont("Helvetica", 10)
    info = [("Invoice No.", "KL/2026/0917"), ("Issue Date", "14/11/2026"), ("Payment Due", "28/11/2026"), ("Customer", "Marlow Trading Ltd")]
    for i, (k, v) in enumerate(info):
        c.drawString(40, H - 152 - i * 15, f"{k}:")
        c.drawString(140, H - 152 - i * 15, v)

    rows = [
        ["Service", "Qty", "Unit price", "Amount"],
        ["Road freight Hamburg to Rotterdam (pallet)", "6", "185.00", "1110.00"],
        ["Warehouse storage, November", "1", "420.00", "420.00"],
        ["Customs documentation fee", "1", "65.00", "65.00"],
    ]
    y = table(c, 40, H - 240, rows, [300, 50, 80, 85])
    c.setFont("Helvetica", 10)
    c.drawString(360, y - 12, "Subtotal")
    c.drawRightString(551, y - 12, "EUR 1,595.00")
    c.drawString(360, y - 28, "VAT (19%)")
    c.drawRightString(551, y - 28, "EUR 303.05")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(360, y - 48, "Grand Total")
    c.drawRightString(551, y - 48, "EUR 1,898.05")
    c.save()


def invoice_with_error(path):
    """Invoice whose total does not add up, to show the review flags."""
    c = canvas.Canvas(str(path), pagesize=LETTER)
    W, H = LETTER
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, H - 60, "Copperleaf IT Services")
    c.setFont("Helvetica", 10)
    c.drawString(50, H - 76, "Supplier: Copperleaf IT Services")
    c.drawString(50, H - 100, "Invoice # CL-7730")
    c.drawString(50, H - 114, "Invoice Date: November 20, 2026")
    c.drawString(50, H - 128, "Due Date: November 10, 2026")

    rows = [
        ["Item", "Qty", "Unit price", "Amount"],
        ["Managed IT support, November", "1", "1200.00", "1200.00"],
        ["Laptop setup and imaging", "3", "75.00", "225.00"],
    ]
    y = table(c, 50, H - 170, rows, [300, 50, 80, 80])
    c.drawString(380, y - 10, "Subtotal:")
    c.drawRightString(526, y - 10, "$1,425.00")
    c.drawString(380, y - 26, "Tax:")
    c.drawRightString(526, y - 26, "$0.00")
    c.setFont("Helvetica-Bold", 11)
    c.drawString(380, y - 46, "Total:")
    c.drawRightString(526, y - 46, "$1,452.00")
    c.save()


def scanned_copy(src, dst):
    """Turn a PDF into an image-only PDF, like a scan. Needs OpenAI mode to read."""
    with pdfplumber.open(src) as pdf:
        img = pdf.pages[0].to_image(resolution=130).original
    buf = io.BytesIO()
    img.convert("L").save(buf, format="PNG")
    buf.seek(0)
    c = canvas.Canvas(str(dst), pagesize=LETTER)
    c.drawImage(ImageReader(buf), 0, 0, *LETTER)
    c.save()


if __name__ == "__main__":
    invoice_classic(OUT / "01_northwind_clean.pdf")
    invoice_eu(OUT / "02_kestrel_eu_vat.pdf")
    invoice_with_error(OUT / "03_copperleaf_needs_review.pdf")
    scanned_copy(OUT / "01_northwind_clean.pdf", OUT / "04_northwind_scanned.pdf")
    print("Wrote 4 sample invoices to", OUT)

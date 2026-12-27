from datetime import date
from pathlib import Path

from dotenv import load_dotenv

# Read settings from the .env file in the project folder before anything else uses them.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import or_, select

from .db import Invoice, SessionLocal, init_db
from .extractor import extract_invoice, validate

STATIC = Path(__file__).parent / "static"
MAX_MB = 10

app = FastAPI(title="Invoice Extractor")
app.mount("/static", StaticFiles(directory=STATIC), name="static")
init_db()


class InvoiceIn(BaseModel):
    invoice_number: str | None = None
    vendor_name: str | None = None
    invoice_date: date | None = None
    due_date: date | None = None
    subtotal: float | None = None
    tax_amount: float | None = None
    total_amount: float | None = None
    currency: str | None = None
    file_name: str | None = None


def to_dict(inv: Invoice) -> dict:
    return {
        c: (v.isoformat() if hasattr(v, "isoformat") else v)
        for c in Invoice.__table__.columns.keys()
        for v in [getattr(inv, c)]
    }


# ---------- Pages ----------

@app.get("/")
def upload_page():
    return FileResponse(STATIC / "index.html")


@app.get("/invoices")
def list_page():
    return FileResponse(STATIC / "list.html")


# ---------- API ----------

@app.post("/api/extract")
async def extract(file: UploadFile = File(...)):
    """Step 1: upload a PDF and get extracted fields back for review. Nothing is saved yet."""
    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(400, "Please upload a PDF file.")
    data = await file.read()
    if len(data) > MAX_MB * 1024 * 1024:
        raise HTTPException(400, f"File is larger than {MAX_MB} MB.")
    try:
        result = extract_invoice(data)
    except Exception as e:  # bad PDF, API error, etc.
        raise HTTPException(500, f"Could not read this invoice: {e}")
    result["file_name"] = file.filename
    return result


@app.post("/api/invoices")
def save(inv: InvoiceIn):
    """Step 2: save the fields after the user has reviewed and edited them."""
    payload = inv.model_dump()
    check = {k: (v.isoformat() if isinstance(v, date) else v) for k, v in payload.items()}
    flags = validate(check)
    with SessionLocal() as s:
        row = Invoice(**payload, flags="; ".join(flags) or None)
        s.add(row)
        s.commit()
        s.refresh(row)
        return to_dict(row)


@app.get("/api/invoices")
def list_invoices(
    q: str | None = Query(None, description="Search invoice number or vendor"),
    vendor: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    needs_review: bool | None = None,
):
    stmt = select(Invoice).order_by(Invoice.created_at.desc())
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Invoice.invoice_number.ilike(like), Invoice.vendor_name.ilike(like)))
    if vendor:
        stmt = stmt.where(Invoice.vendor_name == vendor)
    if date_from:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    if needs_review is True:
        stmt = stmt.where(Invoice.flags.is_not(None))
    elif needs_review is False:
        stmt = stmt.where(Invoice.flags.is_(None))
    with SessionLocal() as s:
        return [to_dict(r) for r in s.scalars(stmt).all()]


@app.get("/api/vendors")
def vendors():
    with SessionLocal() as s:
        rows = s.scalars(select(Invoice.vendor_name).distinct().order_by(Invoice.vendor_name)).all()
        return [r for r in rows if r]


@app.delete("/api/invoices/{invoice_id}")
def delete(invoice_id: int):
    with SessionLocal() as s:
        row = s.get(Invoice, invoice_id)
        if not row:
            raise HTTPException(404, "Not found")
        s.delete(row)
        s.commit()
        return {"deleted": invoice_id}

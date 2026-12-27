"""Invoice extraction: PDF -> text (or page image) -> OpenAI -> validated fields.

Fields match the Upwork brief: invoice number, vendor name, invoice date,
due date, total amount and tax amount. Subtotal and currency are extra and
are used for validation.
"""

import base64
import io
import json
import os
import re
from datetime import date

import pdfplumber

FIELDS = [
    "invoice_number",
    "vendor_name",
    "invoice_date",
    "due_date",
    "subtotal",
    "tax_amount",
    "total_amount",
    "currency",
]

SCHEMA = {
    "type": "object",
    "properties": {
        "invoice_number": {"type": ["string", "null"]},
        "vendor_name": {"type": ["string", "null"], "description": "The company that issued the invoice (the seller), not the customer."},
        "invoice_date": {"type": ["string", "null"], "description": "ISO format YYYY-MM-DD"},
        "due_date": {"type": ["string", "null"], "description": "ISO format YYYY-MM-DD"},
        "subtotal": {"type": ["number", "null"]},
        "tax_amount": {"type": ["number", "null"]},
        "total_amount": {"type": ["number", "null"]},
        "currency": {"type": ["string", "null"], "description": "3-letter code, e.g. USD"},
    },
    "required": FIELDS,
    "additionalProperties": False,
}

PROMPT = (
    "You extract data from supplier invoices. Return only what is printed on the "
    "invoice. If a field is missing or unreadable, return null. Never guess. "
    "Dates must be YYYY-MM-DD. Amounts must be plain numbers without currency symbols "
    "or thousands separators. The vendor is the seller who issued the invoice, not the "
    "'Bill To' customer."
)


# ---------- PDF reading ----------

def read_pdf(pdf_bytes: bytes, max_pages: int = 3) -> tuple[str, list[str]]:
    """Return (text, page_images_b64). Images are only made when there is no text layer (scans)."""
    text_parts, images = [], []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages[:max_pages]:
            text_parts.append(page.extract_text() or "")
        text = "\n".join(text_parts).strip()
        if len(text) < 20:  # probably a scanned PDF
            for page in pdf.pages[:max_pages]:
                buf = io.BytesIO()
                page.to_image(resolution=150).original.save(buf, format="PNG")
                images.append(base64.b64encode(buf.getvalue()).decode())
    return text, images


# ---------- Extraction ----------

def extract_with_openai(text: str, images: list[str]) -> dict:
    from openai import OpenAI

    client = OpenAI()  # reads OPENAI_API_KEY
    if text:
        user_content = [{"type": "text", "text": f"Invoice text:\n\n{text}"}]
    else:
        user_content = [{"type": "text", "text": "This is a scanned invoice. Read it from the images."}]
        user_content += [
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img}"}} for img in images
        ]

    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
        temperature=0,
        messages=[{"role": "system", "content": PROMPT}, {"role": "user", "content": user_content}],
        response_format={
            "type": "json_schema",
            "json_schema": {"name": "invoice", "schema": SCHEMA, "strict": True},
        },
    )
    return json.loads(resp.choices[0].message.content)


def _find(pattern: str, text: str):
    m = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return m.group(1).strip() if m else None


def _num(s):
    if s is None:
        return None
    s = re.sub(r"[^\d.\-]", "", s)
    try:
        return float(s)
    except ValueError:
        return None


def _iso(s):
    """Best-effort date normalizer for the offline extractor."""
    if not s:
        return None
    from datetime import datetime

    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%d %b %Y", "%b %d, %Y", "%B %d, %Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date().isoformat()
        except ValueError:
            pass
    return s


def extract_offline(text: str) -> dict:
    """Simple label-based fallback so the app runs without an API key.
    It only works on clean, labelled invoices. Use the OpenAI mode for real documents."""
    skip = {"invoice", "tax invoice", "bill", "receipt"}
    first_line = next((l.strip() for l in text.splitlines() if l.strip() and l.strip().lower() not in skip), None)
    amt = r"[:\s]*[A-Z$€£]*\s*([\d,]+\.\d{2})"
    return {
        "invoice_number": _find(r"invoice\s*(?:no\b\.?|number|#)[:\s#]*([A-Z0-9\-/]+)", text),
        "vendor_name": _find(r"^(?:from|vendor|supplier)[:\s]+(.+)$", text) or first_line,
        "invoice_date": _iso(_find(r"(?:invoice\s*date|date\s*issued|issue\s*date)[:\s]+([\w ,/.\-]+?)\s*$", text)),
        "due_date": _iso(_find(r"(?:due\s*date|payment\s*due)[:\s]+([\w ,/.\-]+?)\s*$", text)),
        "subtotal": _num(_find(r"sub\s*-?total" + amt, text)),
        "tax_amount": _num(_find(r"(?:tax|vat|gst)(?:\s*\([^)]*\))?" + amt, text)),
        "total_amount": _num(_find(r"(?:total\s*due|amount\s*due|grand\s*total|^total)" + amt, text)),
        "currency": _find(r"\b(USD|EUR|GBP|CAD|AUD|PKR|AED)\b", text) or ("USD" if "$" in text else None),
    }


# ---------- Validation ----------

def validate(d: dict) -> list[str]:
    """Return a list of human-readable warnings. Any warning means 'needs review'."""
    flags = []
    for f in ("invoice_number", "vendor_name", "invoice_date", "total_amount"):
        if d.get(f) in (None, ""):
            flags.append(f"Missing {f.replace('_', ' ')}")

    for f in ("invoice_date", "due_date"):
        v = d.get(f)
        if v:
            try:
                date.fromisoformat(v)
            except (ValueError, TypeError):
                flags.append(f"{f.replace('_', ' ').capitalize()} is not a valid date: {v}")

    try:
        if d.get("invoice_date") and d.get("due_date"):
            if date.fromisoformat(d["due_date"]) < date.fromisoformat(d["invoice_date"]):
                flags.append("Due date is before invoice date")
    except (ValueError, TypeError):
        pass

    sub, tax, tot = d.get("subtotal"), d.get("tax_amount"), d.get("total_amount")
    if sub is not None and tot is not None and abs((sub + (tax or 0)) - tot) > 0.02:
        flags.append(f"Subtotal + tax ({sub + (tax or 0):.2f}) does not match total ({tot:.2f})")
    if tot is not None and tot <= 0:
        flags.append("Total is zero or negative")
    return flags


def extract_invoice(pdf_bytes: bytes) -> dict:
    text, images = read_pdf(pdf_bytes)
    use_ai = bool(os.getenv("OPENAI_API_KEY")) and os.getenv("EXTRACTOR", "openai") != "offline"

    if use_ai:
        data, mode = extract_with_openai(text, images), "openai"
    elif text:
        data, mode = extract_offline(text), "offline"
    else:
        data, mode = {f: None for f in FIELDS}, "offline"

    flags = validate(data)
    if not text and not use_ai:
        flags.insert(0, "Scanned PDF: add an OpenAI key to read scans")
    return {"fields": data, "flags": flags, "mode": mode, "scanned": not text}

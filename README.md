# AI Invoice Extractor

Upload a supplier invoice PDF. AI pulls out the key fields, you check and fix them on a review screen, and the invoice is saved to a searchable database.

> Demo project built to show an end-to-end invoice automation workflow. All sample invoices and companies are made up.

## The problem

Many finance and operations teams still read supplier invoices by hand and copy the details into spreadsheets. It's slow, boring and easy to get wrong. This tool reads each PDF with AI, lets a person check and fix the result, and saves it to a database the team can search.

| Requirement | Where it is |
|---|---|
| OpenAI API for document parsing | `app/extractor.py` (structured JSON output, vision for scans) |
| Extract invoice number, vendor, invoice date, due date, total, tax | `FIELDS` in `app/extractor.py` |
| Editable review screen before saving | `/` (upload page) |
| PostgreSQL storage | `app/db.py` + `docker-compose.yml` |
| Record list with search and filters | `/invoices` |
| Dockerized deployment | `Dockerfile`, `docker-compose.yml` |

## What makes it reliable

- **No guessing.** The model is told to return `null` for anything it can't read, and the output is forced into a fixed JSON schema.
- **Automatic checks.** Every invoice is checked before saving:
  - required fields are present
  - dates are valid, and the due date is not before the invoice date
  - subtotal + tax equals the total
  Anything that fails is flagged **Needs review**, both on the review screen and in the saved list.
- **Scanned PDFs work.** If a PDF has no text layer, the pages are sent to the model as images.
- **Runs without an API key.** A simple label-based extractor is used as a fallback, so you can demo the app offline.

## Run it

### Option 1: Python (quickest)

```bash
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Open http://localhost:8000. Data is saved to a local SQLite file.

To use AI, make a copy of `.env.example`, name it `.env`, and add your key. The app reads it on start. It works with an OpenAI key, or a free Gemini key from Google AI Studio (see the comments in `.env.example`). With no key it runs in offline mode.

### Option 2: Docker with PostgreSQL

```bash
cp .env.example .env          # add your OPENAI_API_KEY
docker compose up --build
```

Open http://localhost:8000.

## Sample invoices

`samples/make_samples.py` creates 4 test invoices. All the companies are made up.

| File | What it tests |
|---|---|
| `01_northwind_clean.pdf` | Clean US invoice, labels on the right |
| `02_kestrel_eu_vat.pdf` | European layout, VAT, euros, day-first dates |
| `03_copperleaf_needs_review.pdf` | Total doesn't add up and the due date is wrong, so it gets flagged |
| `04_northwind_scanned.pdf` | Image-only scan (needs OpenAI mode) |

## API

| Method | Path | What it does |
|---|---|---|
| POST | `/api/extract` | Upload a PDF and get the fields back. Nothing is saved yet. |
| POST | `/api/invoices` | Save the reviewed fields |
| GET | `/api/invoices?q=&vendor=&date_from=&date_to=&needs_review=` | List, search and filter |
| GET | `/api/vendors` | Vendor list for the filter |
| DELETE | `/api/invoices/{id}` | Delete a record |

Interactive docs: http://localhost:8000/docs

## Tech

FastAPI, SQLAlchemy (PostgreSQL or SQLite), pdfplumber, OpenAI structured outputs, vanilla HTML/JS, Docker.

## Next steps

- Next.js + TypeScript frontend
- Line-item extraction into a second table
- Email inbox trigger: invoices sent to an address are processed automatically
- Export to Google Sheets or QuickBooks

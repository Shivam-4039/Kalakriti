"""
Extracts the official Geographical Indication (GI) registry table
from IP India's published PDF documents and converts it into a
clean CSV for further processing into gi_registry.json.

Different PDF sources may have different column layouts (e.g. some
include "Status" and "Date of Filing", some don't). This script
does NOT assume a fixed column count — instead it reads each
table's own header row and builds a column mapping dynamically.
This means adding a new/future GI PDF with a slightly different
layout should still work without code changes.

This is a ONE-TIME / PERIODIC utility — GI registrations don't
change often. Re-run manually whenever IP India publishes an
updated PDF, or when you find additional source PDFs to add.

Usage:
    python extract_gi_registry.py

Output:
    AI_Model/gi_mapping/raw/gi_registry_raw.csv
"""

import re
import csv
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Optional

import requests
import pdfplumber


# ──────────────────────────────────────────────────────────
# CONFIG — add more PDF URLs here anytime you find additional
# official GI registry documents. Nothing else needs to change.
# ──────────────────────────────────────────────────────────
GI_PDF_SOURCES = [
    "https://ipindia.gov.in/storage/uploads/docs-operator/aa9ef4c8-ae0e-4717-9181-52b6a9479b82.pdf",
    "https://ipindia.gov.in/storage/uploads/docs-operator/0dfdca05-ef05-4e45-bf5b-68b5eb5d8507.pdf",
]

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "raw"
PDF_CACHE_DIR = RAW_DIR / "pdf_cache"
OUTPUT_CSV = RAW_DIR / "gi_registry_raw.csv"

RAW_DIR.mkdir(parents=True, exist_ok=True)
PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)

# Matches section separator rows like "FROM APRIL 2004 – MARCH 2005"
# which must be skipped (not actual data rows, not headers either).
SECTION_HEADER_PATTERN = re.compile(r"^FROM\s+\w+\s+\d{4}", re.IGNORECASE)

# ──────────────────────────────────────────────────────────
# DYNAMIC HEADER DETECTION
#
# Instead of assuming a fixed column count/order, we scan each
# table's header row and match cell text against these keyword
# groups (after stripping punctuation/spaces/case) to figure out
# which column index corresponds to which field.
#
# IMPORTANT: Each list contains MULTIPLE spelling/abbreviation
# variants on purpose. PDFs from different years/sources often
# use slightly different header wording (e.g. "Sl.No." vs "S.No."
# vs "Serial Number"). Missing a variant here silently breaks
# header detection for that entire document, so when adding new
# PDF sources in the future, check this list first if extraction
# produces 0 records.
# ──────────────────────────────────────────────────────────
HEADER_FIELD_KEYWORDS = {
    "serial_no": ["sno", "slno", "serialno", "srno"],
    "application_no": ["appno", "applicationno", "applicationnumber"],
    "gi_name": ["geographicalindication", "geographicalindications"],
    "goods_category": ["goods"],
    "state": ["state"],
    "status": ["status"],
    "date_of_filing": ["dateoffiling", "dateoffilling", "dateoffile"],
}

# A header row must identify AT LEAST these fields to be usable.
# goods_category/status/date_of_filing are treated as optional
# since not every source PDF includes them.
REQUIRED_HEADER_FIELDS = {"serial_no", "application_no", "gi_name", "state"}


def normalize_header_cell(cell: str) -> str:
    """Strips punctuation/spaces and lowercases, so 'S.No', 'S. No.',
    'Sl.No.', 'SNo' all normalize to comparable strings."""
    return re.sub(r"[^a-z0-9]", "", (cell or "").lower())


def detect_header_mapping(row: list) -> Optional[dict]:
    """Checks if a row is a valid table header. If so, returns a
    dict mapping field_name -> column_index. Returns None otherwise."""
    mapping = {}
    for idx, cell in enumerate(row):
        normalized = normalize_header_cell(cell)
        if not normalized:
            continue
        for field_name, keywords in HEADER_FIELD_KEYWORDS.items():
            if field_name in mapping:
                continue
            if any(keyword in normalized for keyword in keywords):
                mapping[field_name] = idx

    if REQUIRED_HEADER_FIELDS.issubset(mapping.keys()):
        return mapping
    return None


def is_section_header(row: list) -> bool:
    joined = " ".join(str(cell) for cell in row if cell).strip()
    return bool(SECTION_HEADER_PATTERN.match(joined))


@dataclass
class GIRecord:
    serial_no: str
    application_no: str
    gi_name: str
    goods_category: str = ""
    state: str = ""
    status: str = ""
    date_of_filing: str = ""
    source_pdf: str = ""


def row_to_record(row: list, mapping: dict, source_pdf: str) -> Optional[GIRecord]:
    """Builds a GIRecord using the column mapping detected from
    this table's header. Returns None if the GI name is missing
    (treated as not a real data row)."""
    def get(field_name: str) -> str:
        idx = mapping.get(field_name)
        if idx is None or idx >= len(row):
            return ""
        raw_value = row[idx] or ""
        return raw_value.strip().replace("\n", " ")

    gi_name = get("gi_name")
    if not gi_name:
        return None

    return GIRecord(
        serial_no=get("serial_no"),
        application_no=get("application_no"),
        gi_name=gi_name,
        goods_category=get("goods_category"),
        state=get("state"),
        status=get("status"),
        date_of_filing=get("date_of_filing"),
        source_pdf=source_pdf,
    )


def download_pdf(url: str) -> Path:
    """Downloads a PDF only if not already cached locally."""
    filename = url.split("/")[-1]
    local_path = PDF_CACHE_DIR / filename

    if local_path.exists():
        print(f"[cache] Using already downloaded: {filename}")
        return local_path

    print(f"[download] Fetching {url}")
    response = requests.get(
        url, timeout=30,
        headers={"User-Agent": "Mozilla/5.0 (Kalakriti-GI-Extractor/1.0)"}
    )
    response.raise_for_status()
    local_path.write_bytes(response.content)
    print(f"[download] Saved to {local_path}")
    return local_path


def extract_records_from_pdf(pdf_path: Path) -> list[GIRecord]:
    """Extracts GI records from a single PDF. The header mapping is
    re-detected whenever a new header row is encountered (handles
    PDFs where the header repeats on every page), and is carried
    forward across rows/pages until a new header appears."""
    records: list[GIRecord] = []
    skipped_rows: list[list] = []
    current_mapping: Optional[dict] = None
    header_detections = 0

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables()

            for table in tables:
                for row in table:
                    if not row or all(
                        cell is None or str(cell).strip() == "" for cell in row
                    ):
                        continue

                    if is_section_header(row):
                        continue

                    header_mapping = detect_header_mapping(row)
                    if header_mapping:
                        current_mapping = header_mapping
                        header_detections += 1
                        continue

                    if current_mapping is None:
                        # No usable header seen yet in this document —
                        # we can't safely interpret this row's columns.
                        skipped_rows.append(row)
                        continue

                    record = row_to_record(row, current_mapping, pdf_path.name)
                    if record is None:
                        skipped_rows.append(row)
                        continue

                    records.append(record)

    print(f"[info] {pdf_path.name}: header row detected {header_detections} time(s)")

    if skipped_rows:
        print(f"[warn] {pdf_path.name}: skipped {len(skipped_rows)} rows "
              f"(no header context yet, or missing GI name).")
        for row in skipped_rows[:5]:
            print(f"        example skipped row: {row}")

    return records


def main():
    all_records: list[GIRecord] = []

    for url in GI_PDF_SOURCES:
        pdf_path = download_pdf(url)
        records = extract_records_from_pdf(pdf_path)
        print(f"[extract] {pdf_path.name}: found {len(records)} records")
        all_records.extend(records)

    if not all_records:
        print("[error] No records extracted from any PDF. Share the "
              "printed output above with the developer for review.")
        return

    fieldnames = list(asdict(all_records[0]).keys())
    with open(OUTPUT_CSV, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for record in all_records:
            writer.writerow(asdict(record))

    print(f"\n[done] Extracted {len(all_records)} total GI records.")
    print(f"[done] Saved to {OUTPUT_CSV}")
    print(f"\nNEXT STEP: Open {OUTPUT_CSV.name} and check a sample of "
          f"rows — especially ones with merged serial numbers like "
          f"'1 & 2'. Then this gets converted into the final "
          f"gi_registry.json in the next script.")


if __name__ == "__main__":
    main()
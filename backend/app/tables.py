"""The rows of a CSV or Excel file, as text. Files are read here on this computer and are not kept."""

import csv
import io
import logging
import math
import zipfile
from datetime import date, datetime, time

import openpyxl

log = logging.getLogger(__name__)
BIGGEST = 5_000_000  # bytes
UNPACKED = 60_000_000  # bytes. An Excel file is a zip, and a small zip can unpack to fill the memory
ROWS = 50_000
COLUMNS = 100


class BadFile(Exception):
    """A file that cannot be read. The message says why."""


def read(data: bytes) -> dict[str, list[list[str]]]:
    """Each sheet's rows, by its name. A CSV file is one sheet without a name.

    What the file holds decides, not its name: brokers call all kinds of files .xls.
    """
    if data.startswith(b"PK\x03\x04"):
        return _excel(data)
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise BadFile(
            "This Excel file is an old one or has a password. Open it, save it as .xlsx without one, and retry."
        )
    if data.startswith(b"%PDF"):
        raise BadFile("This is a PDF. Download your trade history from your broker as CSV or Excel.")
    text = _text(data)
    if "\0" in text:
        raise BadFile("This is not a CSV or Excel file.")
    if text.lstrip()[:200].lower().startswith(("<html", "<!doctype", "<table", "<?xml")):
        raise BadFile("This is a web page, not a CSV or Excel file. Open it in Excel, save it as .xlsx, and retry.")
    commas, tabs = (sum(line.count(c) for line in text.splitlines()[:40]) for c in ",\t")
    try:
        return {"": list(csv.reader(io.StringIO(text), delimiter="\t" if tabs > commas else ","))}
    except csv.Error as exc:
        raise BadFile("This file could not be read as CSV.") from exc


def _text(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _cell(value: object) -> str:
    if isinstance(value, datetime | date):
        return value.isoformat()[:10]
    if value is None or isinstance(value, bool | time):
        return ""
    if isinstance(value, float):
        return repr(value) if math.isfinite(value) else ""
    return str(value)


def _excel(data: bytes) -> dict[str, list[list[str]]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as packed:
            if sum(f.file_size for f in packed.infolist()) > UNPACKED:
                raise BadFile("That Excel file is too large. Save only the sheet with your trades.")
        # Formulas are read as the result Excel saved, and are never run.
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        out = {}
        for sheet in book.worksheets:
            if sheet.sheet_state != "visible":
                continue
            sheet.reset_dimensions()  # some programs save a wrong size, which would hide rows
            rows = out[sheet.title] = []
            for row in sheet.iter_rows(max_col=COLUMNS, values_only=True):
                if len(rows) == ROWS:
                    raise BadFile(f"A sheet in this file has more than {ROWS:,} rows. Save only your trades.")
                cells = [_cell(v) for v in row]
                while cells and not cells[-1]:
                    cells.pop()
                rows.append(cells)
        book.close()
        return out
    except BadFile:
        raise
    except Exception as exc:  # a damaged file can fail in any way
        log.warning("An Excel file could not be read: %s", type(exc).__name__)
        raise BadFile("This Excel file could not be read. Open it, save it again as .xlsx, and retry.") from exc

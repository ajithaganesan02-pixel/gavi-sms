"""Zero-dependency pure-Python CSV & XLSX spreadsheet parser and generator."""

import csv
import io
import logging
import zipfile
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Tuple
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from app.core.exceptions import BadRequestException

logger = logging.getLogger("gavisms.spreadsheet_utils")

MAX_IMPORT_BYTES = 10 * 1024 * 1024  # 10 MB
MAX_XML_ENTRY_BYTES = 25 * 1024 * 1024  # Zip-bomb guard
MAX_IMPORT_ROWS = 10000

_XLSX_NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def _col_ref_to_index(cell_ref: str) -> int:
    """Convert Excel column reference like 'B12' or 'AA4' to 0-based column index."""
    col_idx = 0
    for ch in cell_ref:
        if "A" <= ch.upper() <= "Z":
            col_idx = col_idx * 26 + (ord(ch.upper()) - ord("A") + 1)
        else:
            break
    return max(0, col_idx - 1)


def _normalize_excel_number(raw_val: str) -> str:
    """Preserve phone-number digits accurately when Excel encodes integers or scientific notation."""
    txt = (raw_val or "").strip()
    if not txt:
        return ""
    if txt.endswith(".0") and txt[:-2].lstrip("-").isdigit():
        return txt[:-2]
    if "e+" in txt.lower() or "e-" in txt.lower():
        try:
            dec = Decimal(txt)
            if dec == dec.to_integral_value():
                return format(dec.quantize(Decimal(1)), "f")
            return format(dec.normalize(), "f")
        except (InvalidOperation, ValueError):
            return txt
    return txt


def _read_zip_xml(zf: zipfile.ZipFile, member_name: str) -> ET.Element:
    """Safely extract & parse an XML member inside an XLSX ZIP archive."""
    info = zf.getinfo(member_name)
    if info.file_size > MAX_XML_ENTRY_BYTES:
        raise BadRequestException("Uploaded XLSX file exceeds safe XML size limit")
    data = zf.read(member_name)
    if b"<!DOCTYPE" in data[:2048].upper() or b"<!ENTITY" in data[:2048].upper():
        raise BadRequestException("Unsupported XML declaration in uploaded XLSX file")
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise BadRequestException(f"Malformed XLSX worksheet XML: {exc}") from exc


def _resolve_first_sheet_path(zf: zipfile.ZipFile) -> str:
    """Locate the first worksheet path inside an XLSX package."""
    names = set(zf.namelist())
    if "xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names:
        try:
            wb_root = _read_zip_xml(zf, "xl/workbook.xml")
            rels_root = _read_zip_xml(zf, "xl/_rels/workbook.xml.rels")
            rel_map: Dict[str, str] = {}
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                target = rel.attrib.get("Target")
                if rid and target:
                    clean = target.lstrip("/")
                    rel_map[rid] = clean if clean.startswith("xl/") else f"xl/{clean}"
            for elem in wb_root.iter():
                if elem.tag.endswith("sheet"):
                    for k, v in elem.attrib.items():
                        if k.endswith("id") and v in rel_map and rel_map[v] in names:
                            return rel_map[v]
        except BadRequestException:
            raise
        except Exception as exc:
            logger.debug("Falling back to default worksheet ordering: %s", exc)

    for fallback in sorted(
        n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
    ):
        return fallback
    raise BadRequestException("No worksheet found inside uploaded XLSX file")


def _parse_xlsx_rows(content: bytes) -> List[List[str]]:
    """Parse raw cell grid from an XLSX archive without third-party Excel libraries."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile as exc:
        raise BadRequestException("Uploaded file is not a valid .xlsx Excel workbook") from exc

    with zf:
        names = set(zf.namelist())
        shared_strings: List[str] = []
        if "xl/sharedStrings.xml" in names:
            sst_root = _read_zip_xml(zf, "xl/sharedStrings.xml")
            for si in sst_root:
                if si.tag.endswith("si"):
                    text_parts = [
                        t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t"
                    ]
                    shared_strings.append("".join(text_parts))

        sheet_path = _resolve_first_sheet_path(zf)
        sheet_root = _read_zip_xml(zf, sheet_path)

        grid: List[List[str]] = []
        for elem in sheet_root.iter():
            if not elem.tag.endswith("row"):
                continue
            row_cells: Dict[int, str] = {}
            max_idx = -1
            sequential_idx = 0
            for cell in elem:
                if not cell.tag.endswith("}c") and cell.tag != "c":
                    continue
                ref = cell.attrib.get("r", "")
                col_idx = _col_ref_to_index(ref) if ref else sequential_idx
                sequential_idx = col_idx + 1
                ctype = cell.attrib.get("t", "")

                value = ""
                if ctype == "inlineStr":
                    value = "".join(
                        t.text or "" for t in cell.iter() if t.tag.endswith("}t") or t.tag == "t"
                    )
                else:
                    v_elem = next(
                        (child for child in cell if child.tag.endswith("}v") or child.tag == "v"),
                        None,
                    )
                    raw_text = (v_elem.text or "") if v_elem is not None else ""
                    if ctype == "s":
                        try:
                            s_idx = int(raw_text)
                            value = (
                                shared_strings[s_idx] if 0 <= s_idx < len(shared_strings) else ""
                            )
                        except ValueError:
                            value = raw_text
                    elif ctype in ("str", "e"):
                        value = raw_text
                    elif ctype == "b":
                        value = "TRUE" if raw_text == "1" else "FALSE"
                    else:
                        value = _normalize_excel_number(raw_text)

                cleaned_val = value.strip()
                row_cells[col_idx] = cleaned_val
                if col_idx > max_idx:
                    max_idx = col_idx

            if max_idx >= 0:
                row_list = [row_cells.get(i, "") for i in range(max_idx + 1)]
                if any(cell != "" for cell in row_list):
                    grid.append(row_list)
            if len(grid) > MAX_IMPORT_ROWS + 1:
                raise BadRequestException(
                    f"Maximum {MAX_IMPORT_ROWS:,} rows per bulk import batch exceeded"
                )
        return grid


def _parse_csv_rows(content: bytes) -> List[List[str]]:
    """Decode CSV/TXT bytes cleanly (handling UTF-8 BOM & latin-1 fallback) into a grid."""
    text = None
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = content.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise BadRequestException("Could not decode uploaded CSV text encoding")

    rows: List[List[str]] = []
    reader = csv.reader(io.StringIO(text))
    for row in reader:
        cleaned = [str(c or "").strip() for c in row]
        if any(cell != "" for cell in cleaned):
            rows.append(cleaned)
        if len(rows) > MAX_IMPORT_ROWS + 1:
            raise BadRequestException(
                f"Maximum {MAX_IMPORT_ROWS:,} rows per bulk import batch exceeded"
            )
    return rows


def parse_spreadsheet_bytes(
    filename: str, content: bytes
) -> Tuple[List[str], List[Dict[str, str]]]:
    """Parse uploaded CSV or XLSX file bytes into normalized column headers and row dicts."""
    if not content:
        raise BadRequestException("Uploaded file is empty")
    if len(content) > MAX_IMPORT_BYTES:
        raise BadRequestException("File exceeds maximum allowed size of 10 MB")

    lower_name = (filename or "").lower()
    is_xlsx = lower_name.endswith(".xlsx") or content[:4] == b"PK\x03\x04"

    if is_xlsx:
        grid = _parse_xlsx_rows(content)
    elif lower_name.endswith((".csv", ".txt")):
        grid = _parse_csv_rows(content)
    else:
        raise BadRequestException("Unsupported file format. Please upload a .csv or .xlsx file.")

    if len(grid) < 2:
        raise BadRequestException("File must include a header row and at least 1 data row")

    raw_headers = grid[0]
    headers: List[str] = []
    seen_headers: Dict[str, int] = {}
    for idx, hdr in enumerate(raw_headers):
        base = hdr.strip() or f"Column_{idx + 1}"
        count = seen_headers.get(base, 0) + 1
        seen_headers[base] = count
        headers.append(base if count == 1 else f"{base} ({count})")

    records: List[Dict[str, str]] = []
    for row in grid[1:]:
        record: Dict[str, str] = {}
        has_any = False
        for col_idx, col_name in enumerate(headers):
            val = row[col_idx].strip() if col_idx < len(row) else ""
            if val:
                has_any = True
            record[col_name] = val
        if has_any:
            records.append(record)

    if not records:
        raise BadRequestException("No non-empty contact rows detected below the header row")

    return headers, records


def _index_to_col_letter(col_idx: int) -> str:
    """Convert 0-based column index to Excel column letters (0 -> 'A', 26 -> 'AA')."""
    result = ""
    num = col_idx + 1
    while num > 0:
        num, rem = divmod(num - 1, 26)
        result = chr(65 + rem) + result
    return result


def build_csv_bytes(headers: List[str], rows: List[List[str]]) -> bytes:
    """Serialize headers and sample rows into UTF-8 CSV bytes."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def build_xlsx_bytes(headers: List[str], rows: List[List[str]]) -> bytes:
    """Build a valid minimal OpenXML .xlsx workbook cleanly in pure Python."""
    all_rows = [headers, *rows]
    sheet_rows_xml: List[str] = []
    for r_idx, row in enumerate(all_rows, start=1):
        cells_xml: List[str] = []
        for c_idx, val in enumerate(row):
            col_letter = _index_to_col_letter(c_idx)
            cell_ref = f"{col_letter}{r_idx}"
            safe_text = escape(str(val or ""))
            cells_xml.append(f'<c r="{cell_ref}" t="inlineStr"><is><t>{safe_text}</t></is></c>')
        sheet_rows_xml.append(f'<row r="{r_idx}">{"".join(cells_xml)}</row>')

    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<worksheet xmlns="{_XLSX_NS_MAIN}">'
        f"<sheetData>{''.join(sheet_rows_xml)}</sheetData>"
        "</worksheet>"
    )
    workbook_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<workbook xmlns="{_XLSX_NS_MAIN}" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Contacts" sheetId="1" r:id="rId1"/></sheets>'
        "</workbook>"
    )
    wb_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    root_rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
        'Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    content_types_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )

    out = io.BytesIO()
    with zipfile.ZipFile(out, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml.encode("utf-8"))
        zf.writestr("_rels/.rels", root_rels_xml.encode("utf-8"))
        zf.writestr("xl/workbook.xml", workbook_xml.encode("utf-8"))
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels_xml.encode("utf-8"))
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml.encode("utf-8"))
    return out.getvalue()

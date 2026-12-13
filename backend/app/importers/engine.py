"""Parse, validate and load spreadsheet imports (PLT-10). Validate first, then commit."""

import csv
import io
import re
from datetime import date, datetime

from openpyxl import Workbook, load_workbook

from app.core.db import db
from app.core.money import to_minor
from app.importers.schemas import Entity

MAX_ROWS = 20_000
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TRUE = {"yes", "y", "true", "1", "x"}
FALSE = {"no", "n", "false", "0", ""}


MAX_ROWS = 20000  # P28 (SEC4-10): a spreadsheet bomb must not exhaust memory


def read_rows(filename: str, content: bytes) -> list[dict]:
    if filename.lower().endswith(".csv"):
        text = content.decode("utf-8-sig")
        rows = []
        for r in csv.DictReader(io.StringIO(text)):
            rows.append(r)
            if len(rows) > MAX_ROWS:
                raise ValueError(f"The file has more than {MAX_ROWS} rows. Split it into smaller files.")
        return rows
    wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    headers = [str(h).strip() if h is not None else "" for h in next(it, [])]
    rows = []
    for values in it:
        if all(v in (None, "") for v in values):
            continue
        rows.append({h: v for h, v in zip(headers, values) if h})
        if len(rows) > MAX_ROWS:
            raise ValueError(f"The file has more than {MAX_ROWS} rows. Split it into smaller files.")
    return rows


def _header_map(entity: Entity, headers: list[str]) -> dict[str, str]:
    """Accept either the field name or its label as the column header."""
    norm = {h.strip().lower(): h for h in headers}
    out = {}
    for f in entity.fields:
        for cand in (f.name.lower(), f.label.lower()):
            if cand in norm:
                out[f.name] = norm[cand]
                break
    return out


def _coerce(f, raw, row_currency):
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if f.type == "int":
        if isinstance(raw, float) and not raw.is_integer():
            raise ValueError("must be a whole number")
        return int(str(raw).replace(",", "").split(".")[0]) if not isinstance(raw, (int, float)) else int(raw)
    if f.type == "money":
        return to_minor(str(raw).replace(",", ""), row_currency or "PHP")
    if f.type == "date":
        if isinstance(raw, datetime):
            return raw.date().isoformat()
        if isinstance(raw, date):
            return raw.isoformat()
        return date.fromisoformat(str(raw).strip()[:10]).isoformat()
    if f.type == "bool":
        s = str(raw).strip().lower()
        if s in TRUE:
            return True
        if s in FALSE:
            return False
        raise ValueError("must be yes or no")
    s = str(raw).strip()
    if f.type == "email":
        s = s.lower()
        if not EMAIL.match(s):
            raise ValueError("is not a valid email")
    if f.type == "enum" and s not in (f.enum or []):
        upper = {e.upper(): e for e in f.enum or []}
        if s.upper() in upper:
            return upper[s.upper()]
        raise ValueError(f"must be one of {', '.join(f.enum or [])}")
    return s


async def validate(entity: Entity, rows: list[dict]) -> dict:
    if len(rows) > MAX_ROWS:
        raise ValueError(f"Files are limited to {MAX_ROWS:,} rows; split it up")
    headers = list(rows[0].keys()) if rows else []
    hmap = _header_map(entity, headers)
    errors, clean, seen = [], [], {}
    missing_cols = [f.label for f in entity.fields if f.required and f.name not in hmap]
    if missing_cols:
        return {"total": len(rows), "valid": 0, "invalid": len(rows), "existing": 0, "new": 0, "errors": [
            {"row": 1, "field": c, "message": "required column is missing"} for c in missing_cols], "rows": []}

    refs: dict[tuple, set] = {}
    for f in entity.fields:
        if f.ref:
            coll, fld = f.ref
            refs[f.ref] = {d[fld] async for d in db[coll].find({}, {fld: 1})}

    for i, raw in enumerate(rows, start=2):  # row 1 is the header
        out, row_err = {}, []
        cur_raw = raw.get(hmap.get("currency", ""), None)
        row_currency = str(cur_raw).strip().upper() if cur_raw else None
        for f in entity.fields:
            try:
                v = _coerce(f, raw.get(hmap[f.name]) if f.name in hmap else None, row_currency)
            except (ValueError, ArithmeticError) as e:
                row_err.append({"row": i, "field": f.label, "message": f"{e}"})
                continue
            if v is None and f.required:
                row_err.append({"row": i, "field": f.label, "message": "is required"})
            elif v is not None and f.ref and v not in refs[f.ref]:
                row_err.append({"row": i, "field": f.label, "message": f"'{v}' not found; import {f.ref[0]} first"})
            out[f.name] = v
        key = tuple(out.get(k) for k in entity.key)
        if not row_err and key in seen:
            row_err.append({"row": i, "field": "/".join(entity.key), "message": f"duplicate of row {seen[key]}"})
        if row_err:
            errors.extend(row_err)
        else:
            seen[key] = i
            clean.append({"_row": i, **out})

    existing = 0
    for r in clean:
        if await db[entity.collection].find_one({k: r[k] for k in entity.key}, {"_id": 1}):
            r["_exists"] = True
            existing += 1
    invalid_rows = len({e["row"] for e in errors})
    return {"total": len(rows), "valid": len(clean), "invalid": invalid_rows, "existing": existing,
            "new": len(clean) - existing, "errors": errors, "rows": clean}


def template(entity: Entity) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = entity.label[:31]
    ws.append([f.label for f in entity.fields])
    ws.append([f.example for f in entity.fields])
    ws.freeze_panes = "A2"
    for i, f in enumerate(entity.fields, start=1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(14, len(f.label) + 4)
    info = wb.create_sheet("Instructions")
    info.append(["Column", "Required", "Type", "Allowed values / notes"])
    for f in entity.fields:
        note = ", ".join(f.enum) if f.enum else (f"must match an existing {f.ref[0]} {f.ref[1]}" if f.ref else "")
        if f.type == "money":
            note = "plain number in the row's currency, e.g. 1250.00"
        if f.type == "date":
            note = "YYYY-MM-DD"
        info.append([f.label, "yes" if f.required else "", f.type, note])
    info.append([])
    info.append([f"Unique key: {' + '.join(entity.key)}. Delete the example row before importing."])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

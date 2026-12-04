"""Data export (PLT-12). Modules register datasets; any of them can be downloaded as CSV or Excel.

Columns are (key, label) or (key, label, kind) where key may be dotted ("actor.name") and kind
is "money" (needs a sibling currency field) or "date".
"""

import csv
import io
from collections.abc import Callable
from typing import Any
from dataclasses import dataclass, field
from datetime import datetime

from openpyxl import Workbook

from app.core.money import from_minor


@dataclass
class Dataset:
    name: str
    label: str
    collection: str
    module: str
    columns: list[tuple]
    scoped: bool = False
    sort: list[tuple] = field(default_factory=lambda: [("_id", 1)])
    base_filter: dict = field(default_factory=dict)
    # optional per-user narrowing on top of company scope, e.g. engineers export only their own tickets
    user_filter: Callable[[dict], Any] | None = None  # returns a filter dict (or an awaitable of one)


DATASETS: dict[str, Dataset] = {}


def register(ds: Dataset):
    DATASETS[ds.name] = ds


def _get(doc, key):
    for part in key.split("."):
        doc = doc.get(part) if isinstance(doc, dict) else None
    return doc


FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_text(v: str) -> str:
    """CSV/formula injection guard: text a spreadsheet would run as a formula gets a leading apostrophe. Public forms
    (website inquiries, portal requests) put untrusted text into exported lists."""
    return "'" + v if v.startswith(FORMULA_START) else v


def cell(doc: dict, col: tuple):
    v = _cell(doc, col)
    return safe_text(v) if isinstance(v, str) else v


def _cell(doc: dict, col: tuple):
    key, kind = col[0], (col[2] if len(col) > 2 else None)
    v = _get(doc, key)
    if v is None:
        return ""
    if kind == "money":
        cur = _get(doc, key.rsplit(".", 1)[0] + ".currency" if "." in key else "currency") or "PHP"
        return float(from_minor(int(v), cur))
    if isinstance(v, datetime):
        return v.isoformat(timespec="seconds")
    if isinstance(v, (list, tuple)):
        return ", ".join(str(x) for x in v)
    if isinstance(v, dict):
        return "; ".join(f"{k}={x}" for k, x in v.items())
    return v


def to_csv(rows: list[dict], columns: list[tuple]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([c[1] for c in columns])
    for r in rows:
        w.writerow([cell(r, c) for c in columns])
    return ("﻿" + buf.getvalue()).encode()  # BOM so Excel opens UTF-8 correctly


def to_xlsx(rows: list[dict], columns: list[tuple], title: str) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31]
    ws.append([c[1] for c in columns])
    for r in rows:
        ws.append([cell(r, c) for c in columns])
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()

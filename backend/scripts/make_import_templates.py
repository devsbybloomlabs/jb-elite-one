"""Regenerate templates/import/*.xlsx from app/importers/schemas.py.

Run from backend/: .venv/bin/python scripts/make_import_templates.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.importers.engine import template  # noqa: E402
from app.importers.schemas import ENTITIES  # noqa: E402

out = Path(__file__).resolve().parents[2] / "templates" / "import"
out.mkdir(parents=True, exist_ok=True)
for e in ENTITIES.values():
    (out / f"{e.name}.xlsx").write_bytes(template(e))
    print(out / f"{e.name}.xlsx")

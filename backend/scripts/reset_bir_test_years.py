"""Dev only: clear the far-off years (2040 to 2100) that the BIR form tests use, so each run finds an empty year again.

    cd backend && .venv/bin/python -m scripts.reset_bir_test_years

`tests/test_bir_forms.py` and `e2e/tests/p14-bir-forms.spec.js` each take a year with no withholding register and no
form drafts; after about 60 runs every year is used. Only rows dated 2040 or later are removed (real filings never are)."""

import asyncio

from app.core.db import db


async def main():
    r = await db.bir_ewt.delete_many({"date": {"$gte": "2040-01-01", "$lte": "2100-12-31"}})
    print(f"bir_ewt: {r.deleted_count}")
    r = await db.bir_forms.delete_many({"period": {"$regex": r"^(20[4-9]\d|2100)"}})
    print(f"bir_forms: {r.deleted_count}")


if __name__ == "__main__":
    asyncio.run(main())

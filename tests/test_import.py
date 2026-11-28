import io
import uuid

import requests
from openpyxl import load_workbook

from conftest import BASE


def upload(h, entity, csv_text):
    return requests.post(f"{BASE}/import/{entity}/validate", headers=h,
                         files={"file": (f"{entity}.csv", csv_text.encode(), "text/csv")})


def test_template_download(admin):
    r = requests.get(f"{BASE}/import/customers/template", headers=admin)
    wb = load_workbook(io.BytesIO(r.content))
    assert wb.active["A1"].value == "Customer code" and "Instructions" in wb.sheetnames


def test_validate_commit_and_rollback(admin):
    code = f"T-{uuid.uuid4().hex[:6]}"
    csv_text = (
        "Customer code,Customer name,Company,Country,Credit limit,Currency,Account owner email,Payment terms (days)\n"
        f"{code},Test Fab Inc,JBE-PH,PH,\"1,250,000.50\",PHP,owner@jbelite.demo,30\n"
        f"{code},Duplicate Fab,JBE-PH,PH,10,PHP,,\n"
        f"{code}-2,,JBE-XX,PH,abc,PHP,not-an-email,\n"
    )
    v = upload(admin, "customers", csv_text).json()
    assert v["valid"] == 1 and v["invalid"] == 2
    fields = {(e["row"], e["field"]) for e in v["errors"]}
    assert (3, "code") in fields  # duplicate key
    assert {(4, "Customer name"), (4, "Company"), (4, "Credit limit"), (4, "Account owner email")} <= fields
    assert v["preview"][0]["credit_limit"] == 125000050

    c = requests.post(f"{BASE}/import/batches/{v['batch_id']}/commit", headers=admin, json={"mode": "insert_only"}).json()
    assert c["inserted"] == 1
    # contacts reference the customer that now exists
    v2 = upload(admin, "contacts", f"Customer code,Full name,Email,Company\n{code},Ana,ana-{code}@x.com,JBE-PH\nNOPE,Bo,bo@x.com,JBE-PH\n").json()
    assert v2["valid"] == 1 and "import customers first" in v2["errors"][0]["message"]

    rb = requests.post(f"{BASE}/import/batches/{v['batch_id']}/rollback", headers=admin).json()
    assert rb["deleted"] == 1


def test_missing_required_column(admin):
    v = upload(admin, "suppliers", "Supplier name\nAcme\n").json()
    assert v["valid"] == 0 and any(e["field"] == "Supplier code" for e in v["errors"])

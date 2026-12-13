import csv
import io

import requests
from openpyxl import load_workbook

from conftest import BASE, headers_for


def test_csv_export(admin):
    r = requests.get(f"{BASE}/export/users", headers=admin, params={"format": "csv"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0][:2] == ["Email", "Name"] and any("admin@jbelite.demo" in row for row in rows)


def test_xlsx_export(admin):
    r = requests.get(f"{BASE}/export/fx_rates", headers=admin, params={"format": "xlsx"})
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws["A1"].value == "Date" and ws.max_row > 100


def test_export_needs_permission():
    qa = headers_for("qa@jbelite.demo")
    assert requests.get(f"{BASE}/export/users", headers=qa).status_code == 403
    names = [d["name"] for d in requests.get(f"{BASE}/export", headers=qa).json()["items"]]
    assert "users" not in names


def test_exports_take_no_url_token(admin):
    # P25 (SEC-B2-5): exports download with the header only; neither the access token nor a media token in the URL works
    access = admin["Authorization"].split()[1]
    assert requests.get(f"{BASE}/export/approvals", params={"token": access}).status_code == 401
    media = requests.post(f"{BASE}/auth/media-token", headers=admin).json()["token"]
    assert requests.get(f"{BASE}/export/approvals", params={"token": media}).status_code == 401
    assert requests.get(f"{BASE}/export/approvals", headers=admin).status_code == 200

"""Mock current payroll tool: the platform's payslips for the period, with every fourth employee off by a little
(rounding or a missed allowance), as a legacy register would be during a parallel run."""

import hashlib

from app.core.db import db


class MockPayrollTool:
    name = "mock"

    async def fetch_register(self, company_id: str, period: str) -> list[dict]:
        per: dict = {}
        async for s in db.payslips.find({"company_id": company_id, "period": period,
                                         "status": {"$in": ["computed", "approved", "paid"]}}):
            no = s["employee"].get("employee_no")
            r = per.setdefault(no, {"employee_no": no, "name": s["employee"]["name"], "gross_minor": 0,
                                    "deductions_minor": 0, "net_minor": 0})
            ded = s["employee_contrib_minor"] + s["withholding_minor"] + s["other_deductions_minor"] + s["advance_deductions_minor"]
            r["gross_minor"] += s["gross_minor"] + s["commission_minor"] + s["reimbursement_minor"]
            r["deductions_minor"] += ded
            r["net_minor"] += s["net_minor"]
        rows = sorted(per.values(), key=lambda r: r["employee_no"] or "")
        for r in rows:
            h = int(hashlib.sha256(f"{company_id}{period}{r['employee_no']}".encode()).hexdigest(), 16)
            if h % 4 == 0:  # legacy tool rounds differently or misses an allowance
                diff = [50, -100, 150_000][h % 3]
                r["gross_minor"] += diff
                r["net_minor"] += diff
        return rows

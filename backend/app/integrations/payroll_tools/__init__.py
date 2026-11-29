"""Current payroll tool adapters (INT-06). During the parallel run the client's existing payroll keeps paying people;
its register for a period is pulled (adapter) or uploaded (CSV) and compared with the platform's payslips.

An adapter implements `async fetch_register(company_id, period) -> list[{employee_no, name, gross_minor,
deductions_minor, net_minor}]`. `mock` derives a register from the platform's own payslips with small deterministic
differences, so the comparison has something to flag. PLACEHOLDER until access to the client's tool (input 4)."""

from typing import Protocol


class PayrollTool(Protocol):
    name: str

    async def fetch_register(self, company_id: str, period: str) -> list[dict]: ...


def get_tool(name: str) -> PayrollTool:
    if name == "mock":
        from app.integrations.payroll_tools.mock import MockPayrollTool
        return MockPayrollTool()
    raise NotImplementedError(f"No payroll tool adapter for {name!r} yet (needs access to the current tool, input 4)")

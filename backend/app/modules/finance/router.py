"""/api/finance: invoice to ledger (P4), plus /api/accounting, the Manager.io-style area (P12, manager.py) - receivables, payables, collections, bank, ledger, statements, budgets."""

from fastapi import APIRouter

from app.core import jobs
from app.modules.finance import hooks
from app.modules.finance.analyst import router as analyst_router
from app.modules.finance.bank import router as bank_router
from app.modules.finance.collections import router as collections_router
from app.modules.finance.invoices import router as invoices_router
from app.modules.finance.ledger import router as ledger_router
from app.modules.finance.manager import router as manager_router
from app.modules.finance.reports import router as reports_router
from app.modules.finance.bir_forms import router as bir_router
from app.modules.finance.books import router as books_router

router = APIRouter()
for r in (ledger_router, invoices_router, collections_router, bank_router, reports_router, analyst_router, manager_router, books_router, bir_router):
    router.include_router(r)


async def _sync_job() -> dict:
    return await hooks.sync()


jobs.register("finance_sync", _sync_job, description="Post anything the finance hooks missed (FIN-05)", hour=1, minute=30)

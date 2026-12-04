from motor.motor_asyncio import AsyncIOMotorClient

from app.core import config

client = AsyncIOMotorClient(config.MONGO_URL, tz_aware=True)
db = client[config.DB_NAME]


def get_db():
    return db


async def ensure_indexes():
    await db.users.create_index("email", unique=True)
    await db.login_attempts.create_index("at", expireAfterSeconds=86400)
    await db.login_attempts.create_index([("email", 1), ("at", -1)])
    await db.audit_log.create_index([("at", -1)])
    await db.audit_log.create_index([("entity", 1), ("entity_id", 1), ("at", -1)])
    await db.audit_log.create_index([("actor.id", 1), ("at", -1)])
    await db.fx_rates.create_index([("currency", 1), ("date", -1)])
    await db.job_runs.create_index([("job", 1), ("started_at", -1)])
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("created_at", -1)])
    await db.notifications.create_index([("user_id", 1), ("read", 1), ("tier", 1)])  # PLT-09 unread-count poll
    await db.approvals.create_index([("status", 1), ("created_at", 1)])
    await db.approvals.create_index([("requester.id", 1), ("created_at", -1)])
    await db.rules_history.create_index([("key", 1), ("replaced_at", -1)])
    await db.ai_reviews.create_index([("status", 1), ("assigned_to", 1), ("created_at", -1)])
    await db.import_batches.create_index([("created_at", -1)])
    await db.customers.create_index("code")
    # P4 finance
    await db.journal_entries.create_index("idempotency_key", unique=True,
                                          partialFilterExpression={"idempotency_key": {"$type": "string"}})
    await db.journal_entries.create_index([("company_id", 1), ("date", 1)])
    await db.journal_entries.create_index([("company_id", 1), ("lines.account", 1), ("date", 1)])
    await db.journal_entries.create_index("source.id")
    await db.accounts.create_index([("company_id", 1), ("code", 1)], unique=True)
    await db.invoices.create_index([("company_id", 1), ("status", 1), ("due_date", 1)])
    await db.invoices.create_index("so_id")
    await db.invoices.create_index([("customer_code", 1), ("status", 1)])
    await db.invoices.create_index("number")
    await db.receipts.create_index("invoice_id")
    await db.receipts.create_index([("company_id", 1), ("currency", 1), ("reconciled", 1), ("date", 1)])
    await db.supplier_invoices.create_index([("company_id", 1), ("ap.status", 1), ("ap.due_date", 1)])
    await db.ap_payments.create_index([("supplier_invoice_id", 1), ("status", 1)])
    await db.bank_lines.create_index("hash", unique=True)
    await db.bank_lines.create_index([("bank_account_id", 1), ("status", 1), ("date", -1)])
    await db.budgets.create_index([("company_id", 1), ("year", 1)])
    await db.finance_insights.create_index([("at", -1)])
    await db.payments.create_index("finance_status")
    # P5 (each module owns its index function)
    from app.core.approvals import ensure_indexes as approval_indexes
    await approval_indexes()
    from app.modules.hr.inputs import ensure_indexes as p5_contract_indexes
    await p5_contract_indexes()
    # P5 HR indexes
    from app.modules.hr.router import ensure_indexes as p5_hr_indexes
    await p5_hr_indexes()
    # P5 expenses indexes
    from app.modules.expenses.router import ensure_indexes as p5_expense_indexes
    await p5_expense_indexes()
    # P5 KPI indexes
    from app.modules.kpi.router import ensure_indexes as p5_kpi_indexes; await p5_kpi_indexes()  # noqa: E702
    from app.modules.service.router import ensure_indexes as p6_indexes; await p6_indexes()  # noqa: E702
    from app.modules.intel.router import ensure_indexes as p7_indexes; await p7_indexes()  # noqa: E702
    from app.modules.portal.router import ensure_indexes as p8_portal_indexes; await p8_portal_indexes()  # noqa: E702
    from app.modules.marketing.router import ensure_indexes as p8_mkt_indexes; await p8_mkt_indexes()  # noqa: E702
    from app.modules.public.router import ensure_indexes as p8_web_indexes; await p8_web_indexes()  # noqa: E702
    from app.modules.devices.router import ensure_indexes as p9_dev_indexes; await p9_dev_indexes()  # noqa: E702
    from app.modules.location.router import ensure_indexes as p9_loc_indexes; await p9_loc_indexes()  # noqa: E702
    from app.core.idempotency import ensure_indexes as p9_idem_indexes; await p9_idem_indexes()  # noqa: E702
    await db.contacts.create_index("email")
    await db.installed_equipment.create_index("serial_no")
    await db.suppliers.create_index("code")
    await db.inventory_items.create_index([("sku", 1), ("location", 1)])
    await db.price_list_items.create_index([("sku", 1), ("currency", 1), ("company_id", 1)])
    await db.employees.create_index("employee_no")
    await db.stock_movements.create_index([("sku", 1), ("at", -1)])
    await db.stock_movements.create_index([("at", -1)])
    await db.stock_reservations.create_index([("ref_id", 1), ("status", 1)])
    await db.stock_reservations.create_index([("status", 1), ("expires_at", 1)])
    for coll in ("opportunities", "quotations", "sales_orders", "purchase_requests", "purchase_orders", "shipments"):
        await db[coll].create_index([("status" if coll != "opportunities" else "stage", 1), ("created_at", -1)])
        await db[coll].create_index("number")
    await db.quotations.create_index("customer_code")
    await db.sales_orders.create_index([("status", 1), ("committed_date", 1)])  # PLT-09 dashboard open deliveries
    await db.sales_orders.create_index("customer_code")
    await db.purchase_orders.create_index("sales_order_ids")
    await db.supplier_invoices.create_index([("supplier_code", 1), ("invoice_no", 1)])
    await db.payments.create_index("so_id")
    await db["files.files"].create_index([("metadata.entity", 1), ("metadata.entity_id", 1)])
    # P2 comms + Teams support
    await db.messages.create_index("external_id", unique=True)
    await db.messages.create_index([("status", 1), ("received_at", -1)])
    await db.messages.create_index([("assigned_to.id", 1), ("status", 1)])
    await db.tasks.create_index([("assigned_to.id", 1), ("status", 1), ("due_at", 1)])
    await db.ai_usage.create_index([("at", -1)])
    await db.ai_failures.create_index([("source", 1), ("at", -1)])
    await db.support_conversations.create_index("chat_id", unique=True)
    await db.support_conversations.create_index([("status", 1), ("last_message_at", -1)])
    await db.support_messages.create_index([("conversation_id", 1), ("at", 1)])
    await db.support_messages.create_index("ext_id", unique=True, sparse=True)
    await db.support_events.create_index([("status", 1), ("next_at", 1)])
    await db.contacts.create_index("teams_user_id", sparse=True)
    # P3 field sales
    await db.visits.create_index([("rep.id", 1), ("planned_at", -1)])
    await db.visits.create_index([("customer_code", 1), ("checkin.at", -1)])
    await db.visits.create_index([("company_id", 1), ("status", 1), ("planned_at", -1)])
    await db.visits.create_index("number")
    await db.forecast_signals.create_index([("customer_code", 1), ("created_at", -1)])
    await db.forecast_signals.create_index("visit_id")
    await db.sales_orders.create_index([("deal.rep.id", 1), ("po_date", 1)])
    await db.sales_orders.create_index("deal.type")
    await db.sales_orders.create_index([("company_id", 1), ("po_date", -1)])
    await db.sales_orders.create_index([("customer_code", 1), ("po_date", -1)])
    await db.sales_orders.create_index([("po_date", -1)])
    await db.visits.create_index([("company_id", 1), ("planned_at", -1)])
    await db.visits.create_index([("planned_at", -1)])
    await db.opportunities.create_index([("owner.id", 1), ("stage", 1)])
    await db.installed_equipment.create_index([("customer_code", 1), ("replacement_date", 1)])

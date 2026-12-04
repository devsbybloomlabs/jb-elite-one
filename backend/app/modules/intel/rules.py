"""P7 rule defaults. PLACEHOLDER until the rulebook (input 3), scorecard criteria, machine data samples (input 6) and
market feed approvals arrive. Every value is editable in super admin."""

from app.rules import seed

DEFAULT_FORECAST = {  # FCT-01..08
    "periods": ["week", "month", "quarter", "year"],
    "stage_probability": {"lead": 0.10, "rfq": 0.30, "quoted": 0.60},   # FCT-08 weighted pipeline
    "signal_probability": 0.40,         # open visit forecast signals (FCT-07)
    "ai_switch_min_closed": 60,         # closed won+lost deals before the history model replaces stage weights
    "default_cycle_days": {"lead": 90, "rfq": 60, "quoted": 30},  # predicted PO date when no expected close
    "scenarios": {"best": {"probability_factor": 1.3, "include_leads": True},
                  "worst": {"probability_factor": 0.6, "min_probability": 0.5}},
}
DEFAULT_DELAY_BUFFER = {"min_samples": 3, "percentile": 80, "max_buffer_days": 21, "recent_weight_days": 180}  # PUR-04
DEFAULT_SUPPLIER_FLAGS = {"window_days": 90, "late_deliveries": 3, "days_late_min": 2, "defective_lines": 2}  # PUR-07
DEFAULT_SCORECARD = {  # PUR-08 (JB Elite's criteria pending)
    "supplier": {"delivery": 0.5, "pricing": 0.3, "support": 0.2},
    "customer": {"payment": 0.4, "revenue": 0.4, "growth": 0.2},
    "bands": {"A": 80, "B": 60, "C": 0},
}
DEFAULT_PART_LIFECYCLE = {  # MAI-04 expected life in days per wear part; "*" fallback
    "SPR-VAC-PAD": 120, "SPR-SUCTION": 90, "SPR-BELT-TH": 365, "PIN-POGO-38": 180, "*": 270,
}
DEFAULT_MACHINE_THRESHOLDS = {  # MAI-02/03/06
    "ppj_min": 2000,            # parts per jam below this is a fault signal
    "ppj_drop_pct": 25,         # PPJ down this much vs the earlier half of the window = deterioration
    "recurring_alarm_count": 3,  # same alarm this many times in the window = recurring failure
    "remote_fix_max_severity": "minor",
}
DEFAULT_CROSS_SELL = {"replacement_within_days": 365, "spares_gap_days": 180, "kit_categories": ["kit"]}  # FCT-06
DEFAULT_MARKET_FEED = {  # INT-09: only mock/public sources until JB Elite approves a licensed feed
    "sources": [{"key": "mock_public", "label": "Public news (mock)", "licensed": False, "enabled": True}],
    "potential_per_factory_php_minor": 1_500_000_000,
    "target_weights": {"per_unit": 10, "units_cap": 50, "per_year_installed": 5, "age_cap": 25, "existing_customer": 10,
                       "recent_change": 10, "seen_on_visit": 10, "market_signal": 10, "competitor_weakness": 5,
                       "recent_days": 90, "trade_in_years": 4},  # CMI-07 target ranking
}
DEFAULT_CEO_TARGETS = {"revenue_pct_of_bookings": 100, "gross_margin_pct": 30}  # CEO-02 revenue and GP targets
DEFAULT_MGMT_REPORTS = [  # CEO-08
    {"key": "sales_by_period", "label": "Sales by period"},
    {"key": "pipeline_forecast", "label": "Pipeline and forecast"},
    {"key": "receivables_aging", "label": "Receivables aging"},
    {"key": "service_performance", "label": "Service performance"},
    {"key": "supplier_performance", "label": "Supplier performance"},
    {"key": "kpi_commissions", "label": "KPIs and commissions"},
]


async def seed_rules(db):
    async def put(key, value, label, description):
        await seed(db, key, value, category="intelligence", label=label, description=description, placeholder=True)

    await put("forecast_policy", DEFAULT_FORECAST, "Sales forecast",
              "Stage probabilities, visit signal weight, when the history model takes over, PO timing and scenario "
              "factors (FCT-01..08)")
    await put("delay_buffer_policy", DEFAULT_DELAY_BUFFER, "Supplier delay buffers",
              "How supplier delay history becomes a buffer on customer ETAs (PUR-04)")
    await put("supplier_flag_policy", DEFAULT_SUPPLIER_FLAGS, "Supplier performance flags",
              "Late or defective deliveries in a window that flag a supplier (PUR-07)")
    await put("scorecard_criteria", DEFAULT_SCORECARD, "Scorecard criteria",
              "Supplier and customer scorecard weights and bands; JB Elite's criteria pending (PUR-08)")
    await put("part_lifecycle", DEFAULT_PART_LIFECYCLE, "Parts lifecycle",
              "Expected life in days per wear part, refined by machine history (MAI-04)")
    await put("machine_thresholds", DEFAULT_MACHINE_THRESHOLDS, "Machine fault thresholds",
              "PPJ, deterioration and recurring alarm limits for machine analysis and remote diagnosis (MAI-02/03/06)")
    await put("cross_sell_policy", DEFAULT_CROSS_SELL, "Cross-sell",
              "When replacement, conversion kit, spares and contract opportunities are suggested (FCT-06)")
    await put("market_feed", DEFAULT_MARKET_FEED, "Market data sources",
              "Public and licensed market data sources and the market potential estimate (INT-09, CMI-06)")
    await put("ceo_targets", DEFAULT_CEO_TARGETS, "CEO targets",
              "Revenue target as a % of the bookings target and the gross margin target (CEO-02)")
    await put("management_reports", DEFAULT_MGMT_REPORTS, "Management reports",
              "Standard management reports offered for export (CEO-08)")

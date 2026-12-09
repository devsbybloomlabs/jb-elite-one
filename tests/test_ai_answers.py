"""P20 QA: JB AI answers the question that was asked (mock planner). Each question goes to the records that answer it,
for the role asking, and the reply is written for a person: names and amounts, no record ids, and a plain "I can't"
when the role does not include the module."""

import re

import pytest
import requests
from conftest import BASE, headers_for

from app.ai.agent import intents as I
from app.ai.agent import planner

ROUTES = [
    # (question, intent key) -- the order of INTENTS decides these, so a new pattern must not steal them
    ("which customers haven't I visited this month", "not_visited"),
    ("customers not visited in 60 days", "not_visited"),
    ("pipeline by stage", "deals"),
    ("deals won last month", "deals"),
    ("deals stuck in quoted for 30 days", "deals"),
    ("deals over 1M at risk", "deals"),
    ("what is our win rate", "funnel"),
    ("how is my team doing against target", "team_targets"),
    ("how am I doing against my target", "my_targets"),
    ("quotes waiting for my approval", "quotes"),
    ("how many leads this week and how many converted", "leads"),
    ("website leads this week", "leads"),
    ("any customer complaints in my inbox", "complaints"),
    ("any new RFQs for me today", "rfq_inbox"),
    ("RFQs waiting for replies", "purchase_rfqs"),
    ("which supplier is most often late", "supplier_scores"),
    ("late suppliers", "supplier_scores"),
    ("status of PO-PH-2026-0042", "po_no"),
    ("POs arriving this week", "pos"),
    ("spend with suppliers this month", "supplier_spend"),
    ("PRs waiting for my approval", "prs"),
    ("how many PIN-POGO-27 in stock", "sku"),
    ("SHP-PH-2026-0014", "shp_no"),
    ("overdue deliveries", "late_shipments"),
    ("shipments with no tracking number", "shipments"),
    ("delivered but not invoiced", "not_invoiced"),
    ("what do I need to ship today", "to_ship"),
    ("overdue invoices", "overdue"),
    ("machines at risk", "machines"),
    ("tickets closed this week", "tickets"),
    ("unassigned work orders", "work_orders"),
    ("my jobs today", "work_orders"),
    ("summarize my week", "brief"),
    ("morning brief", "brief"),
    ("last year vs this year", "year_on_year"),
    ("biggest customer in Singapore", "top_customers"),
]


@pytest.mark.parametrize("question,key", ROUTES)
def test_question_goes_to_the_records_that_answer_it(question, key):
    steps = planner.plan(question)
    assert steps and steps[0].get("intent") == key, (question, steps and steps[0].get("intent"))


def test_a_new_question_is_not_read_as_a_follow_up():
    # "website leads this week" after a visits answer used to continue the visits question
    assert planner.plan("website leads this week", "visits")[0]["intent"] == "leads"
    assert planner.plan("and February?", "forecast")[0]["intent"] == "forecast"
    assert planner.plan("what about next quarter", "forecast")[0]["intent"] == "forecast"


def test_customer_names_skip_document_words():
    assert I.customer_name("open POs for Advantest") == "Advantest"
    assert I.customer_name("show me Laguna Microdevices contacts") == "Laguna Microdevices"
    assert I.customer_name("what clients are due for repairs") is None


def test_a_draft_is_text_to_copy_never_a_send():
    step = planner.plan("draft a follow-up to Pacific Semicon Assembly")[0]
    assert "say" in step and "Dear Pacific Semicon Assembly team" in step["say"]
    assert "don't send emails" in step["say"] and "method" not in step


def chat(email, message):
    r = requests.post(f"{BASE}/ai/agent/chat", headers=headers_for(email), json={"message": message}, timeout=90)
    assert r.status_code == 200, r.text
    return r.json()


def test_show_me_a_customer_opens_the_record_with_its_link():
    res = chat("rep.ph@jbelite.demo", "show me Cavite Test Services")
    assert "Cavite Test Services (CUS-0003)" in res["answer"]
    assert any(s.get("link") == "/sales/customers/CUS-0003" for s in res["sources"])


def test_contacts_come_from_the_customer_record():
    res = chat("rep.ph@jbelite.demo", "show me Laguna Microdevices contacts")
    assert re.search(r"\d+ contacts? at Laguna Microdevices", res["answer"]), res["answer"]


def test_a_customer_outside_the_reps_companies_is_not_shown():
    res = chat("rep.sg@jbelite.demo", "show me Laguna Microdevices contacts")
    assert "couldn't find a customer called Laguna Microdevices" in res["answer"]


def test_pipeline_answers_with_values_per_stage():
    res = chat("salesmgr@jbelite.demo", "pipeline by stage")
    assert res["answer"].startswith("Open deals: ") and "By stage:" in res["answer"]
    assert re.search(r"(PHP|USD|SGD|THB) [\d.,]+", res["answer"])


def test_inbox_lines_read_as_messages_not_ids():
    res = chat("admin@jbelite.demo", "show my inbox messages")
    assert not re.search(r"\bmsg_[0-9a-f]{8,}", res["answer"]), res["answer"]


def test_supplier_lateness_names_the_worst_supplier():
    res = chat("purchasing@jbelite.demo", "which supplier is most often late")
    assert "On-time delivery by supplier, worst first:" in res["answer"] or "No supplier deliveries" in res["answer"]


def test_stock_for_one_sku_by_location():
    res = chat("buyer@jbelite.demo", "how many PIN-POGO-27 in stock")
    assert res["answer"].startswith("PIN-POGO-27") and "available across" in res["answer"]


def test_overdue_deliveries_are_logistics_not_invoices():
    res = chat("shipping@jbelite.demo", "overdue deliveries")
    assert res["steps"][0]["intent"] == "late_shipments"
    assert "invoice" not in res["answer"].lower()


def test_not_invoiced_says_plainly_when_the_role_cannot_see_invoices():
    res = chat("shipping@jbelite.demo", "delivered but not invoiced")
    assert "not the invoices" in res["answer"] or "no invoice yet" in res["answer"] or "has an invoice" in res["answer"]


def test_engineer_free_question_answers_who_is_free():
    res = chat("service@jbelite.demo", "which engineers are free tomorrow")
    assert res["answer"].startswith(("Free tomorrow", "Nobody is free tomorrow")), res["answer"]


def test_scorecard_questions_say_they_count_twelve_months():
    res = chat("ceo@jbelite.demo", "top customers this year")
    assert "12 months" in res["answer"] and "limit" not in res["answer"]

# P1 RFQ-to-Delivery

**Dates:** Nov 27–Dec 3  
**Exit:** RFQ → quotation → PO → delivery runs end to end on synthetic data

## Features

- [x] **SAL-01** Customer database
- [x] **SAL-02** Installed equipment records
- [x] **SAL-03** Sales pipeline
- [x] **SAL-04** Automatic quotation (built on PLACEHOLDER price list and lead-time rules; real values need inputs 2 and 3)
- [x] **SAL-05** Quotation approval
- [x] **SAL-06** Automated follow-ups
- [x] **INV-01** Real-time stock
- [x] **INV-02** Stock check during quotation
- [x] **INV-03** Live reservation
- [x] **INV-04** Stock movements
- [x] **INV-05** Reorder alerts
- [x] **INV-06** Automatic purchase requests
- [x] **INV-07** Multi-location
- [x] **PUR-01** Requisitions and POs
- [x] **PUR-02** Supplier RFQs
- [x] **PUR-03** Lead time tracking
- [x] **PUR-05** Approval workflow
- [x] **PUR-06** Three-way matching
- [x] **LOG-02** Order tracking
- [x] **LOG-03** Committed vs actual dates (rule-based delay_check job; learned supplier buffers come with PUR-04 in a later phase)
- [x] **LOG-04** Customer updates (5 days / status change) (5-day and status-change updates via the AI gateway; the supplier-email hold is a manual "Log supplier update" until CSX-06)
- [x] **LOG-05** Delay alerts
- [x] **LOG-06** Proof of delivery
- [x] **LOG-07** Payment records (USD wires) (stored with proof of transfer in GridFS; customer invoice number is free text until P4 finance)
- [x] **LOG-08** Shipping status
- [x] **CEO-01** Dashboard v1 (question bar is a keyword matcher over live figures until the Claude adapter in P2)

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-11-28 | local dev (no deploy yet) | internal | P1 built: 65 API tests and 54 E2E tests green; full RFQ-to-delivery flow runs in the UI |

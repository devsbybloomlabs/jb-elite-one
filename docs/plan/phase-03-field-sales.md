# P3 Field Sales

**Dates:** Dec 3–6  
**Exit:** Visit check-in → recording → minutes → action items → PO matching visible on heat map

## Features

- [x] **SAL-07** GPS visit check-in (arrival photo + browser GPS, distance to customer pin, rule `visit_checkin_radius_m`)
- [ ] **SAL-08** Visit recording and transcription (built and tested end to end: consent, audio stored, transcript, AI minutes; real speech-to-text waits for a provider choice, see CLIENT-BLOCKERS)
- [x] **SAL-09** Action items from visits (confirmed minutes create opportunities, rep and logistics tasks, forecast signals)
- [x] **SAL-10** Visit-to-PO matching (worked vs windfall on every PO, manager corrections, nightly `deal_matching`)
- [x] **SAL-11** Heat maps and territory planning (heat layer, territories, penetration, missed-opportunity flags)
- [x] **SAL-12** Targets and commission forecast (placeholder targets and commission plan)
- [x] **INT-04** Maps and GPS (Leaflet + OSM tiles by default; production provider pending)
- [x] **AI-01** (P3 half) visit summaries and next-best actions in visit minutes

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|

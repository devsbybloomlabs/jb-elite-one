/// <reference types="jest" />
// MOB-03: the after-work report form refuses what the server would refuse, before anything is queued.
import { emptyReport, ReportForm, validateReport } from "../src/features/jobs/report";

const good = (over: Partial<ReportForm> = {}): ReportForm => ({
  ...emptyReport(), findings: "Vacuum pump seal worn", actions: "Replaced seal kit and tested cycle",
  signoff: "Maria Santos", ...over,
});

test("a complete fixed report builds the request body with trimmed text and integer quantities", () => {
  const r = validateReport(good({ findings: "  Vacuum pump seal worn  ", parts: [{ sku: " SEAL-01 ", qty: "2" }],
    root_cause: "  age  " }));
  expect(r.errors).toEqual({});
  expect(r.body).toEqual({
    findings: "Vacuum pump seal worn", actions: "Replaced seal kit and tested cycle", root_cause: "age",
    severity: "minor", parts_used: [{ sku: "SEAL-01", qty: 2 }], fixed: true, follow_up: null,
    customer_signoff_name: "Maria Santos",
  });
});

test("the text fields need the server's minimum length", () => {
  const r = validateReport(good({ findings: "ok", actions: "" }));
  expect(r.body).toBeNull();
  expect(r.errors.findings).toMatch(/at least 3/);
  expect(r.errors.actions).toMatch(/at least 3/);
});

test("a report that is not fixed needs a follow-up", () => {
  const r = validateReport(good({ fixed: false, follow_up: "  " }));
  expect(r.body).toBeNull();
  expect(r.errors.follow_up).toBeTruthy();
  const ok = validateReport(good({ fixed: false, follow_up: "Order new board" }));
  expect(ok.body?.follow_up).toBe("Order new board");
  expect(ok.body?.fixed).toBe(false);
});

test("sign-off name is required", () => {
  expect(validateReport(good({ signoff: "M" })).errors.signoff).toBeTruthy();
});

test("parts: SKU and quantity required, no duplicates, whole numbers only, blank rows ignored", () => {
  expect(validateReport(good({ parts: [{ sku: "", qty: "1" }] })).errors.parts).toMatch(/SKU/);
  expect(validateReport(good({ parts: [{ sku: "A-1", qty: "0" }] })).errors.parts).toMatch(/1 to 10000/);
  expect(validateReport(good({ parts: [{ sku: "A-1", qty: "1.5" }] })).errors.parts).toMatch(/whole number/);
  expect(validateReport(good({ parts: [{ sku: "A-1", qty: "1" }, { sku: "A-1", qty: "2" }] })).errors.parts).toMatch(/twice/);
  const r = validateReport(good({ parts: [{ sku: "", qty: "" }, { sku: "A-1", qty: "3" }] }));
  expect(r.body?.parts_used).toEqual([{ sku: "A-1", qty: 3 }]);
});

test("at most 50 parts", () => {
  const parts = Array.from({ length: 51 }, (_, i) => ({ sku: `P-${i}`, qty: "1" }));
  expect(validateReport(good({ parts })).errors.parts).toMatch(/50/);
});

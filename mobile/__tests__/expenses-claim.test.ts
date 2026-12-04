/// <reference types="jest" />
// Claim form: validation messages and what the receipt read prefills (EXP-01 on the phone).
import { emptyDraft, prefillFromOcr, validateClaimDraft } from "../src/features/expenses/claim";

const valid = { merchant: "Jollibee", date: "2026-12-04", amount: "1,250.00", currency: "PHP", description: "" };

test("a complete draft is valid and gives the minor amount", () => {
  expect(validateClaimDraft(valid, "2026-12-05")).toEqual({ errors: {}, amount_minor: 125000 });
});

test("each field reports its own error", () => {
  const { errors, amount_minor } = validateClaimDraft({ ...valid, merchant: "  ", date: "2026-12-40", amount: "0", currency: "EUR" }, "2026-12-05");
  expect(Object.keys(errors).sort()).toEqual(["amount", "currency", "date", "merchant"]);
  expect(errors.merchant).toMatch(/merchant/);
  expect(amount_minor).toBeUndefined();
});

test("a receipt date in the future is refused", () => {
  expect(validateClaimDraft({ ...valid, date: "2026-12-06" }, "2026-12-05").errors.date).toMatch(/future/);
});

test("an empty draft starts with today and PHP", () => {
  const d = emptyDraft("2026-12-05");
  expect(d).toMatchObject({ date: "2026-12-05", currency: "PHP", merchant: "", amount: "" });
});

test("OCR fills what it read and keeps what the user typed otherwise", () => {
  const typed = { ...emptyDraft("2026-12-05"), merchant: "My own name", description: "Lunch with client" };
  const filled = prefillFromOcr(typed, { merchant: "  Mang Inasal ", date: "2026-12-03", total_minor: 48950, currency: "PHP" });
  expect(filled).toMatchObject({ merchant: "Mang Inasal", date: "2026-12-03", amount: "489.50", currency: "PHP", description: "Lunch with client" });
});

test("OCR ignores unreadable or unsupported values", () => {
  const typed = { ...emptyDraft("2026-12-05"), merchant: "Keep", date: "2026-12-01", amount: "10.00" };
  const r = prefillFromOcr(typed, { merchant: null, date: "03/12/2026", total_minor: 0, currency: "JPY" });
  expect(r).toMatchObject({ merchant: "Keep", date: "2026-12-01", amount: "10.00", currency: "PHP" });
  expect(prefillFromOcr(typed, null)).toBe(typed);
});

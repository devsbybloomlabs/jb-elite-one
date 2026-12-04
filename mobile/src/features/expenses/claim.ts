// Claim form rules (EXP-01/02 on the phone): validation and what a receipt read prefills. The server stays the
// authority; these checks only save a round trip and keep the user's typing.
import { CURRENCIES, isCalendarDate, localISODate, majorText, parseAmount } from "./money";

export type ClaimDraft = {
  merchant: string;
  date: string;       // YYYY-MM-DD
  amount: string;     // major units as typed, e.g. "1,250.00"
  currency: string;
  description: string;
};

export type ClaimField = "merchant" | "date" | "amount" | "currency" | "description";
export type ClaimErrors = Partial<Record<ClaimField, string>>;

export const emptyDraft = (today = localISODate()): ClaimDraft => ({
  merchant: "", date: today, amount: "", currency: "PHP", description: "",
});

/** Returns the field errors (empty when valid) and the amount in minor units when the amount is valid. */
export function validateClaimDraft(d: ClaimDraft, today = localISODate()): { errors: ClaimErrors; amount_minor?: number } {
  const errors: ClaimErrors = {};
  const merchant = d.merchant.trim();
  if (!merchant) errors.merchant = "Add the merchant name";
  else if (merchant.length > 120) errors.merchant = "Keep the merchant name under 120 characters";
  if (!isCalendarDate(d.date)) errors.date = "Use the date as YYYY-MM-DD, for example 2026-12-01";
  else if (d.date > today) errors.date = "The receipt date can't be in the future";
  const amount = parseAmount(d.amount);
  const amount_minor = "minor" in amount ? amount.minor : undefined;
  if ("error" in amount) errors.amount = amount.error;
  if (!(CURRENCIES as readonly string[]).includes(d.currency)) errors.currency = "Pick PHP, THB, SGD or USD";
  if (d.description.trim().length > 500) errors.description = "Keep the description under 500 characters";
  return { errors, amount_minor: Object.keys(errors).length ? undefined : amount_minor };
}

export type Ocr = { merchant?: string | null; date?: string | null; total_minor?: number | null; currency?: string | null };

/** Fills what the receipt read; anything it could not read keeps what the user already typed. */
export function prefillFromOcr(draft: ClaimDraft, ocr: Ocr | null | undefined): ClaimDraft {
  if (!ocr) return draft;
  return {
    ...draft,
    merchant: ocr.merchant?.trim() ? ocr.merchant.trim().slice(0, 120) : draft.merchant,
    date: ocr.date && isCalendarDate(ocr.date) ? ocr.date : draft.date,
    amount: typeof ocr.total_minor === "number" && ocr.total_minor > 0 ? majorText(ocr.total_minor) : draft.amount,
    currency: ocr.currency && (CURRENCIES as readonly string[]).includes(ocr.currency) ? ocr.currency : draft.currency,
  };
}

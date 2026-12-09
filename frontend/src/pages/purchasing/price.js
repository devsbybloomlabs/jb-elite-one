/**
 * OPS-17: read a typed unit price strictly, so "52,00" (a decimal comma) is not saved as 5,200.00.
 * Accepts 1234.5, 1,234.50 and 52 (commas only as thousands separators, up to two decimals after a dot).
 * Returns integer minor units, or null when the text is not a clear amount.
 */
const PLAIN = /^(\d+(\.\d{1,2})?|\.\d{1,2})$/;
const GROUPED = /^\d{1,3}(,\d{3})+(\.\d{1,2})?$/;

export function priceMinor(text) {
  const v = String(text ?? "").trim().replace(/\s+/g, "");
  if (!PLAIN.test(v) && !GROUPED.test(v)) return null;
  return Math.round(parseFloat(v.replace(/,/g, "")) * 100);
}

/** The first price in `entries` ([label, text]) that is not a clear amount, as a message for a toast; null when all read. */
export function badPrice(entries) {
  const bad = entries.find(([, text]) => String(text ?? "").trim() !== "" && priceMinor(text) == null);
  if (!bad) return null;
  const hint = /^\d+,\d{1,2}$/.test(String(bad[1]).trim()) ? ` Use a dot for cents, e.g. ${String(bad[1]).trim().replace(",", ".")}.` : " Use digits with a dot for cents, e.g. 1,250.50.";
  return `The price for ${bad[0]} ("${bad[1]}") is not a clear amount.${hint}`;
}

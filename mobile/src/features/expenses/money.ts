// Money in integer minor units (cents, centavos). Parsing and formatting never go through floats.
export const CURRENCIES = ["PHP", "THB", "SGD", "USD"] as const;
export type Currency = (typeof CURRENCIES)[number];

const MAX_MINOR = 10 ** 11; // matches the server's amount_minor limit

export type AmountResult = { minor: number } | { error: string };

/** "1,234.5" -> 123450, with a reason when the text is not a valid amount. Commas only as thousands separators. */
export function parseAmount(input: string): AmountResult {
  const t = input.trim();
  if (!t) return { error: "Enter the amount, for example 1250.00" };
  if (t.includes(",") && !/^\d{1,3}(,\d{3})+(\.\d*)?$/.test(t)) {
    return { error: "Use commas only between thousands, for example 1,234.50" };
  }
  const m = /^(\d{1,12})(?:\.(\d{0,2}))?$/.exec(t.replace(/,/g, ""));
  if (!m) return { error: "Enter the amount in numbers with up to two decimals, for example 1250.00" };
  const minor = Number(m[1]) * 100 + Number((m[2] ?? "").padEnd(2, "0"));
  if (minor <= 0) return { error: "Amount must be more than 0" };
  if (minor > MAX_MINOR) return { error: "That amount is too large" };
  return { minor };
}

/** "1,234.5" -> 123450. Null unless it is a positive amount with at most two decimals. */
export function parseMajor(input: string): number | null {
  const r = parseAmount(input);
  return "minor" in r ? r.minor : null;
}

/** 123450 -> "1234.50" (the text a form field shows). */
export function majorText(minor: number): string {
  const abs = Math.abs(minor);
  return `${minor < 0 ? "-" : ""}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

/** 123450, "PHP" -> "PHP 1,234.50". */
export function formatMinor(minor: number | null | undefined, currency?: string | null): string {
  if (minor === null || minor === undefined) return "No amount";
  const [whole, frac] = majorText(minor).replace("-", "").split(".");
  const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return `${minor < 0 ? "-" : ""}${currency ? `${currency} ` : ""}${grouped}.${frac}`;
}

/** Local calendar day as YYYY-MM-DD (not UTC, so a late-evening receipt keeps today's date). */
export function localISODate(d: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
}

/** True when text is a real calendar date in YYYY-MM-DD form. */
export function isCalendarDate(text: string): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(text);
  if (!m) return false;
  const [y, mo, da] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const d = new Date(Date.UTC(y, mo - 1, da));
  return d.getUTCFullYear() === y && d.getUTCMonth() === mo - 1 && d.getUTCDate() === da;
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "2026-12-04" -> "Dec 4, 2026" (no time-zone shift for a plain calendar date). */
export function formatDay(ymd?: string | null): string {
  if (!ymd || !isCalendarDate(ymd)) return "No date";
  const [y, m, d] = ymd.split("-").map(Number);
  return `${MONTHS[m - 1]} ${d}, ${y}`;
}

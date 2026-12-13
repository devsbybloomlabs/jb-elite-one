/** Integer minor units + ISO code -> "PHP 1,250.00" */
export const fmtMoney = (minor, currency) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: currency || "PHP", currencyDisplay: "code" }).format((minor || 0) / 100);

const wholeFmt = {};
/** Whole units, rounded (not truncated): "PHP 1,235" for 1,234.99. For big dashboard figures. */
export const fmtWhole = (minor, currency) => {
  const cur = currency || "PHP";
  wholeFmt[cur] ||= new Intl.NumberFormat("en-US", { style: "currency", currency: cur, currencyDisplay: "code",
    minimumFractionDigits: 0, maximumFractionDigits: 0 });
  return wholeFmt[cur].format((minor || 0) / 100);
};

/** "PHP 103.4M" / "PHP 845K" for headline figures; put the exact amount in the title. */
export const fmtCompact = (minor, currency) => {
  const v = (minor || 0) / 100;
  const a = Math.abs(v);
  const s = a >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : a >= 1e6 ? `${(v / 1e6).toFixed(1)}M` : a >= 1e4 ? `${Math.round(v / 1e3)}K` : Math.round(v).toLocaleString();
  return `${currency || "PHP"} ${s}`;
};

/* P24 (UX-17): times show in the company's time zone (TIMEZONE, from /auth/me), not the viewer's browser zone, so a
   Manila clock-in reads 8:02 AM for a manager travelling in Bangkok too. Set once after sign-in. */
let ZONE;
export const setTimeZone = (tz) => { ZONE = tz || undefined; };
const zoned = (opts) => { try { return new Intl.DateTimeFormat("en-PH", { ...opts, timeZone: ZONE }); } catch { return new Intl.DateTimeFormat("en-PH", opts); } };

export const fmtDateTime = (iso) => (iso ? zoned({ dateStyle: "medium", timeStyle: "short" }).format(new Date(iso)) : "");

/** A timestamp's time of day, "8:02 AM", in the company's zone. */
export const fmtTime = (iso) => (iso ? zoned({ hour: "numeric", minute: "2-digit" }).format(new Date(iso)) : "");

/** A timestamp's day, "Dec 13" (or "Dec 13, 2025" in another year), in the company's zone. */
export const fmtDayShort = (iso, withYear) => (iso ? zoned(withYear ? { month: "short", day: "numeric", year: "numeric" } : { month: "short", day: "numeric" }).format(new Date(iso)) : "");

/** A date-only value ("2026-02-10") or timestamp as "Feb 10, 2026". Date-only strings are read as calendar days, not shifted by timezone. */
export const fmtDate = (v) => {
  if (!v) return "";
  const dayOnly = typeof v === "string" && /^\d{4}-\d{2}-\d{2}$/.test(v);
  const d = new Date(v);
  if (Number.isNaN(d.getTime())) return String(v);
  return dayOnly ? new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" }).format(d) : zoned({ dateStyle: "medium" }).format(d);
};

/** A timestamp's weekday, "Mon", in the company's zone. */
export const fmtWeekday = (iso) => (iso ? zoned({ weekday: "short" }).format(new Date(iso)) : "");

/** "Good morning" etc. by the hour in the company's zone (the welcome screen uses the same zone). */
export const greeting = (d = new Date()) => {
  const h = Number(zoned({ hour: "numeric", hourCycle: "h23" }).format(d)) % 24;
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
};

export const timeAgo = (iso) => {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};

const ROLE_NAMES = { ceo: "CEO", hr_officer: "HR Officer", super_admin: "Super Admin" };
export const roleLabel = (id) => ROLE_NAMES[id] || id.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

/** Today's date (YYYY-MM-DD) in the company's time zone, `back` days earlier if given (P27, UI3-9). */
export const companyToday = (back = 0, d = new Date()) => {
  const parts = Object.fromEntries(zoned({ year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(new Date(d.getTime() - back * 86400000)).map((p) => [p.type, p.value]));
  return `${parts.year}-${parts.month}-${parts.day}`;
};

// Today's date (YYYY-MM-DD) in the user's own time zone. toISOString() is UTC, which in Manila is still "yesterday"
// until 08:00 and made default dates (receipts, claims) fall before the documents they belong to.
export const localToday = (d = new Date()) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);

/** A month (YYYY-MM) in the user's own time zone, `back` months before this one: localMonth(1) is last month.
 * toISOString() is UTC: "the 1st of last month" read that way is the month before it in Manila until 08:00. */
export const localMonth = (back = 0, d = new Date()) => {
  const m = new Date(d.getFullYear(), d.getMonth() - back, 1);
  return `${m.getFullYear()}-${String(m.getMonth() + 1).padStart(2, "0")}`;
};

/** Distances: metres under 1 km ("850 m"), kilometres above ("25 km", "2.4 km"); same rule as the mobile app. */
export const fmtDistance = (m) => {
  if (m == null) return "";
  if (Math.round(m) < 1000) return `${Math.round(m)} m`;
  return `${(m / 1000).toFixed(m < 10_000 ? 1 : 0)} km`;
};

/** A month key ("2026-11" or a date in it) as "Nov 2026". */
export const fmtMonth = (v) => {
  if (!v) return "";
  const m = String(v).match(/^(\d{4})-(\d{2})/);
  if (!m) return String(v);
  return new Intl.DateTimeFormat("en-US", { month: "short", year: "numeric", timeZone: "UTC" }).format(new Date(Date.UTC(+m[1], +m[2] - 1, 1)));
};

/** "1 deal", "3 deals"; `many` for irregular plurals. Never "deal(s)". */
export const plural = (n, word, many) => `${(n ?? 0).toLocaleString()} ${n === 1 ? word : many || `${word}s`}`;

/** A rule or job's label or description without the build's feature IDs: "Monthly target per rep (SAL-12)." ->
 * "Monthly target per rep.", "Sales targets (PHP minor units)" -> "Sales targets". The IDs stay in the stored keys. */
export const withoutFeatureIds = (s) => String(s || "")
  .replace(/\s*\((?:\s*(?:[A-Z]{2,5}-\d{2}[A-Za-z0-9]*(?:\/\d{2})*)\s*(?:,|and)?\s*)+\)/g, "")
  .replace(/\b[A-Z]{2,5}-\d{2}(?:\/\d{2})*(?:,\s*[A-Z]{2,5}-\d{2}(?:\/\d{2})*)*:\s*/g, "")
  .replace(/\s*\(PHP minor units\)/g, "")
  .replace(/\s+\./g, ".")
  .trim();

/** True for a value that is one number ("PHP 732,500,000", "92%", 18): such a value must never break between digits.
 *  Intl writes a no-break space after a currency code, which \s covers. */
export const isNumeric = (v) => typeof v === "number" || (typeof v === "string" && /^[^\d]{0,6}-?[\d,.]+[KMB%]?$/.test(v.trim()));

export const money = (n) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);

export const compactMoney = (n) =>
  "$" + new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);

export const compact = (n) =>
  new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);

export const formatKpi = (kpi) =>
  kpi.format === "currency" ? compactMoney(kpi.value) : kpi.value >= 10000 ? compact(kpi.value) : new Intl.NumberFormat("en-US").format(kpi.value);

/** Integer minor units + ISO code -> "PHP 1,250.00" */
export const fmtMoney = (minor, currency = "PHP") =>
  new Intl.NumberFormat("en-US", { style: "currency", currency, currencyDisplay: "code" }).format((minor || 0) / 100);

export const fmtDateTime = (iso) =>
  iso ? new Intl.DateTimeFormat("en-PH", { dateStyle: "medium", timeStyle: "short" }).format(new Date(iso)) : "";

export const timeAgo = (iso) => {
  if (!iso) return "";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};

export const roleLabel = (id) => id.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());

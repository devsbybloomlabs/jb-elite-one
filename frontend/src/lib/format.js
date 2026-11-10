export const money = (n) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 }).format(n);

export const compactMoney = (n) =>
  "$" + new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);

export const compact = (n) =>
  new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format(n);

export const formatKpi = (kpi) =>
  kpi.format === "currency" ? compactMoney(kpi.value) : kpi.value >= 10000 ? compact(kpi.value) : new Intl.NumberFormat("en-US").format(kpi.value);

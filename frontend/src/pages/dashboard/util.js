export const php = (minor) =>
  "PHP " + new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 1 }).format((minor || 0) / 100);

export const pctText = (v) => (v == null ? "n/a" : `${v}%`);

/** Query params for the CEO view and the reports from the filter state (empty values dropped). */
export const filterParams = (f) => Object.fromEntries(Object.entries(f).filter(([, v]) => v !== "" && v != null));

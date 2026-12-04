// After-work report form: validation mirrors backend/app/modules/service/reports.py (ReportIn) so the engineer sees
// the problem before a write is queued. Pure, no React Native imports.

export const SEVERITIES = ["minor", "major", "critical"] as const;
export type Severity = (typeof SEVERITIES)[number];

export type PartLine = { sku: string; qty: string };

export type ReportForm = {
  findings: string;
  actions: string;
  root_cause: string;
  severity: Severity;
  parts: PartLine[];
  fixed: boolean;
  follow_up: string;
  signoff: string;
};

export type ReportErrors = Partial<Record<"findings" | "actions" | "root_cause" | "parts" | "follow_up" | "signoff", string>>;

export type ReportBody = {
  findings: string;
  actions: string;
  root_cause: string | null;
  severity: Severity;
  parts_used: { sku: string; qty: number }[];
  fixed: boolean;
  follow_up: string | null;
  customer_signoff_name: string;
};

export const emptyReport = (): ReportForm => ({
  findings: "", actions: "", root_cause: "", severity: "minor", parts: [], fixed: true, follow_up: "", signoff: "",
});

function text(v: string, min: number, max: number, msg: string): string | undefined {
  const t = v.trim();
  if (t.length < min) return msg;
  if (t.length > max) return `Keep it under ${max} characters`;
  return undefined;
}

export function validateReport(f: ReportForm): { errors: ReportErrors; body: ReportBody | null } {
  const errors: ReportErrors = {};
  errors.findings = text(f.findings, 3, 5000, "Describe what you found (at least 3 characters)");
  errors.actions = text(f.actions, 3, 5000, "Describe what you did (at least 3 characters)");
  if (f.root_cause.trim().length > 2000) errors.root_cause = "Keep the root cause under 2000 characters";
  errors.signoff = text(f.signoff, 2, 120, "Enter the name of the person who signed off (at least 2 characters)");
  if (!f.fixed && f.follow_up.trim().length < 1) errors.follow_up = "Say what follow-up is needed";
  if (!f.fixed && f.follow_up.trim().length > 2000) errors.follow_up = "Keep the follow-up under 2000 characters";

  const parts: { sku: string; qty: number }[] = [];
  const seen = new Set<string>();
  let partsError: string | undefined;
  for (const line of f.parts) {
    const sku = line.sku.trim();
    const qtyText = line.qty.trim();
    if (!sku && !qtyText) continue; // blank row
    if (!sku) { partsError = "Every part needs a SKU"; break; }
    if (seen.has(sku)) { partsError = `${sku} is listed twice; combine the quantities`; break; }
    const qty = Number(qtyText);
    if (!Number.isInteger(qty) || qty < 1 || qty > 10000) { partsError = `Quantity for ${sku} must be a whole number from 1 to 10000`; break; }
    seen.add(sku);
    parts.push({ sku, qty });
  }
  if (!partsError && parts.length > 50) partsError = "A report can list at most 50 parts";
  if (partsError) errors.parts = partsError;

  const bad = Object.values(errors).some(Boolean);
  if (bad) return { errors: Object.fromEntries(Object.entries(errors).filter(([, v]) => v)) as ReportErrors, body: null };
  return {
    errors: {},
    body: {
      findings: f.findings.trim(),
      actions: f.actions.trim(),
      root_cause: f.root_cause.trim() || null,
      severity: f.severity,
      parts_used: parts,
      fixed: f.fixed,
      follow_up: f.fixed ? null : f.follow_up.trim(),
      customer_signoff_name: f.signoff.trim(),
    },
  };
}

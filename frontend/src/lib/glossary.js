/**
 * What each number, heading, tab, filter, column and action on screen means (P11.1 info tips, made descriptive in
 * P14A). One place, so a metric is explained the same way everywhere. The "i" (components/ui/InfoTip.jsx) looks a
 * label up here; PageHeader, Card, SectionTabs, DataTable headings, form fields and Figure/Tile do it by themselves.
 *
 * An entry is [what it means, how it is worked out, what to do about it], or { title, text, how, action }.
 * Keys are the label people see, lower case. glossFor() also strips counts like "(180 runs)", a trailing period or
 * colon, and a "Net pay, June" style suffix. The data lives in lib/glossary-data/*.js, grouped by kind.
 * Targets and rules marked PLACEHOLDER in the rules still apply.
 */
import columns from "@/lib/glossary-data/columns";
import figures from "@/lib/glossary-data/figures";
import pages from "@/lib/glossary-data/pages";
import actions from "@/lib/glossary-data/actions";

// Later spreads win, so a figure's careful text beats the generic column text with the same label.
const RAW = { ...columns, ...pages, ...actions, ...figures };

const sentence = (s) => (s ? s.charAt(0).toUpperCase() + s.slice(1) : s);

/** Normalised entry: { title, text, how, action }. */
function shape(label, e) {
  if (Array.isArray(e)) return { title: sentence(label), text: e[0], how: e[1], action: e[2] };
  return { title: sentence(label), ...e };
}

const G = Object.fromEntries(Object.entries(RAW).map(([k, e]) => [k, shape(k, e)]));

export const norm = (s) => String(s || "").toLowerCase()
  .replace(/\(.*?\)/g, "").replace(/\s+in\s+\d+\s+days$/, "").replace(/[.:]+$/, "").replace(/\s+/g, " ").trim();

/** Explanation for a label, or null. Tries the full label, then the part before a comma ("Net pay, June" -> "net pay"). */
export function glossFor(label) {
  if (!label || typeof label !== "string") return null;
  const k = norm(label);
  const hit = G[k] || G[k.split(",")[0].trim()] || (k.startsWith("deals not updated") ? G["deals not updated"] : null);
  // the title keeps the words the person saw, not the lower-case key
  return hit ? { ...hit, title: sentence(label.replace(/\s*\(.*?\)\s*/g, " ").replace(/[.:]+$/, "").trim()) || hit.title } : null;
}

export const GLOSSARY_KEYS = Object.keys(G);

export default G;

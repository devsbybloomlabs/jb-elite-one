/**
 * P23 SOP step 4 ("ensure all mandatory fields are completed prior submission"): what a report template still needs
 * before it can be posted, checked on the device so the person sees it before sending (the server checks it again).
 * Returns plain phrases: ["Company", "What happened today", "2 photos for Site photos"].
 */
export function templateMissing(template, { answers = {}, company, photos = [] } = {}) {
  if (!template) return [];
  const images = photos.filter((p) => (p.type || "").startsWith("image/")).length;
  const miss = [];
  template.fields.forEach((f) => {
    if (f.type === "company") { if (f.required && !company) miss.push(f.label || "Company"); return; }
    if (f.type === "photo") {
      const need = f.min || 1;
      if (f.required !== false && images < need) miss.push(`${need} photo${need === 1 ? "" : "s"} for ${f.label}`);
      return;
    }
    if (!f.required) return;
    const v = answers[f.key];
    if (Array.isArray(v) ? !v.length : !String(v || "").trim()) miss.push(f.label);
  });
  return miss;
}

/** "Still needed: Company and 2 photos for Site photos." */
export const missingLine = (miss) => (miss.length ? `Still needed: ${miss.length > 1 ? `${miss.slice(0, -1).join(", ")} and ${miss[miss.length - 1]}` : miss[0]}.` : "");

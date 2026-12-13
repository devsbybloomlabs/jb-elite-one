/**
 * A month field (P27, UI3-14): a month list and a year list, so it looks like every other select and never shows the
 * browser's unstyled "----- --" placeholder. Same props as `<Input type="month">`: `value` is "YYYY-MM" or "", and
 * `onChange` gets `{ target: { value } }`. `max` / `min` ("YYYY-MM") bound the years and refuse later or earlier months.
 */
import { useId } from "react";
import { Field } from "@/components/ui";
import NativeSelect from "@/components/ui/NativeSelect";
import { companyYear } from "@/lib/format";

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export default function MonthInput({ label, value = "", onChange, max, min, required, disabled, className = "", hint, id, "aria-label": ariaLabel }) {
  const auto = useId();
  const fid = id || auto;
  const [y, m] = (value || "").split("-");
  const now = companyYear();
  const top = max ? Number(max.slice(0, 4)) : now + 1;
  const bottom = min ? Number(min.slice(0, 4)) : Math.min(now - 6, y ? Number(y) : now);
  const years = [];
  for (let i = top; i >= bottom; i -= 1) years.push(i);
  if (y && !years.includes(Number(y))) years.push(Number(y));
  const emit = (year, month) => onChange?.({ target: { value: year && month ? `${year}-${month}` : "" } });
  const allowed = (year, month) => (!max || `${year}-${month}` <= max) && (!min || `${year}-${month}` >= min);
  const pickMonth = (mo) => {
    if (!mo) return emit("", "");
    const year = y || String(Math.min(now, top));
    emit(allowed(year, mo) ? year : String(top), mo);
  };
  const pickYear = (yr) => {
    if (!yr) return emit("", "");
    let mo = m || "01";
    if (!allowed(yr, mo)) mo = max && yr === max.slice(0, 4) ? max.slice(5) : min ? min.slice(5) : mo;
    emit(yr, mo);
  };
  return (
    <Field id={`${fid}-m`} label={label} hint={hint} className={className.replace(/\bw-\d+\b/, "w-60")}>
      <div role="group" aria-label={label ? undefined : ariaLabel} className="grid grid-cols-[minmax(0,1fr)_5.5rem] gap-2">
        <NativeSelect id={`${fid}-m`} aria-label={`${label || "Month"}, month`} value={m || ""} disabled={disabled} required={required}
                      onChange={(e) => pickMonth(e.target.value)} className="py-2.5">
          {!required && <option value="">Month</option>}
          {required && !m && <option value="">Month</option>}
          {MONTHS.map((n, i) => <option key={n} value={String(i + 1).padStart(2, "0")}>{n}</option>)}
        </NativeSelect>
        <NativeSelect aria-label={`${label || "Month"}, year`} value={y || ""} disabled={disabled} required={required}
                      onChange={(e) => pickYear(e.target.value)} className="py-2.5 pl-3 pr-8">
          {(!required || !y) && <option value="">Year</option>}
          {years.map((yr) => <option key={yr} value={String(yr)}>{yr}</option>)}
        </NativeSelect>
      </div>
    </Field>
  );
}

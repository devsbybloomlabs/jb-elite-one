import { useEffect } from "react";
import { Select } from "@/components/ui";
import { useMyCompanies } from "@/lib/companies";

/** Company picker limited to the user's companies; renders nothing when there is only one to choose. */
export default function CompanySelect({ value, onChange, all, className = "w-56", label = "Company" }) {
  const cos = useMyCompanies();
  const opts = [...(all && cos.length > 1 ? [{ value: "", label: "All companies" }] : []), ...cos];
  useEffect(() => {
    if (!all && opts.length && !opts.some((o) => o.value === value)) onChange(opts[0].value);
  }, [opts.length, value, all]); // eslint-disable-line react-hooks/exhaustive-deps
  if (cos.length <= 1 && (all || opts.length <= 1)) return null; // one company: nothing to choose
  return <Select label={label} className={className} value={value} onChange={(e) => onChange(e.target.value)} options={opts} />;
}

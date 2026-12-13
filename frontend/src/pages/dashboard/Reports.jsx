import { FileSpreadsheet } from "lucide-react";
import ExportButtons from "@/components/ui/ExportButtons";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import SpotlightCard from "@/components/ui/motion/SpotlightCard";
import { filterParams } from "./util";
import { companyToday } from "@/lib/format";

/** CEO-08: standard management reports for the current filters, as Excel or CSV. A Spotlight Card (P21 H2, Full only). */
export default function Reports({ filters }) {
  const { data } = useApi("/dashboard/reports");
  const { can } = useAuth();
  if (!data?.items?.length || !can("dashboard", "export")) return null;
  return (
    <SpotlightCard as="section" className="card p-5" aria-label="Management reports">
      <h2 className="card-title">Management reports</h2>
      <p className="card-sub">Standard reports for the filters above, ready for Excel</p>
      <ul className="mt-3 divide-y divide-white/[0.05] text-sm">
        {data.items.map((r) => (
          <li key={r.key} className="flex flex-wrap items-center gap-2 py-2">
            <FileSpreadsheet size={16} className="shrink-0 text-jb" aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="block">{r.label}</span>
              <span className="block text-xs text-white/45">{r.description}</span>
            </span>
            <ExportButtons path={`/dashboard/reports/${r.key}`} params={filterParams(filters)} formatKey="format" formats={r.formats}
              label={`Download ${r.label}`} opts={{ success: true, error: "The report could not be downloaded." }}
              fileName={(f) => `${r.key}-${companyToday()}.${f}`} />
          </li>
        ))}
      </ul>
    </SpotlightCard>
  );
}

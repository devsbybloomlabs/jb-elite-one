import { useState } from "react";
import { FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import SpotlightCard from "@/components/ui/motion/SpotlightCard";
import { filterParams } from "./util";

/** CEO-08: standard management reports for the current filters, as Excel or CSV. A Spotlight Card (P21 H2, Full only). */
export default function Reports({ filters }) {
  const { data } = useApi("/dashboard/reports");
  const { can } = useAuth();
  const [busy, setBusy] = useState(null);
  if (!data?.items?.length || !can("dashboard", "export")) return null;
  const download = async (key, format) => {
    setBusy(`${key}:${format}`);
    try {
      const r = await api.get(`/dashboard/reports/${key}`, { params: { ...filterParams(filters), format }, responseType: "blob" });
      // the server names the file, but CORS hides Content-Disposition from the browser, so fall back to key + date
      const name = /filename="([^"]+)"/.exec(r.headers["content-disposition"] || "")?.[1] || `${key}-${new Date().toISOString().slice(0, 10)}.${format}`;
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = name;
      a.click();
      URL.revokeObjectURL(url);
      toast.success(`Downloaded ${name}`);
    } catch (e) {
      toast.error(errorText(e, "The report could not be downloaded."));
    } finally {
      setBusy(null);
    }
  };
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
            {r.formats.map((f) => (
              <button key={f} type="button" disabled={busy === `${r.key}:${f}`} onClick={() => download(r.key, f)}
                aria-label={`Download ${r.label} as ${f === "xlsx" ? "Excel" : "CSV"}`}
                className="rounded-full bg-white/5 px-3 py-1 text-xs font-semibold text-white/75 hover:bg-white/10 disabled:opacity-50">
                {f === "xlsx" ? "Excel" : "CSV"}
              </button>
            ))}
          </li>
        ))}
      </ul>
    </SpotlightCard>
  );
}

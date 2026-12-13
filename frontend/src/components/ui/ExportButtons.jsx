/** The one pair of export buttons (P27, UI3-2): CSV then Excel, either for a list dataset or for any report path. */
import { Download } from "lucide-react";
import { downloadBlob, downloadExport } from "@/lib/api";

const FORMATS = [["csv", "CSV"], ["xlsx", "Excel"]];
const CLASS = "inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 [@media(pointer:coarse)]:min-h-11 text-xs font-semibold text-white/60 transition hover:bg-white/5 hover:text-white disabled:opacity-50";

/**
 * `dataset` uses `/export/<dataset>?format=`; `path` + `params` uses a report endpoint whose format query name is
 * `formatKey` (default `fmt`). `fileName(format)` is the name used when the server sends none; `opts` goes to downloadBlob.
 */
export default function ExportButtons({ dataset, path, params, formatKey = "fmt", fileName, opts, disabled, formats = ["csv", "xlsx"], className = "", label }) {
  const go = (f) => (dataset ? downloadExport(dataset, f)
    : downloadBlob(path, { ...params, [formatKey]: f }, fileName ? fileName(f) : `report.${f}`, opts));
  return (
    <div className={`flex items-center gap-1 ${className}`} role="group" aria-label={label || "Export"}>
      {FORMATS.filter(([f]) => formats.includes(f)).map(([f, text]) => (
        <button key={f} type="button" disabled={disabled} onClick={() => go(f)} className={CLASS}
          aria-label={label ? `${label} as ${text}` : undefined}>
          <Download size={13} aria-hidden /> {text}
        </button>
      ))}
    </div>
  );
}

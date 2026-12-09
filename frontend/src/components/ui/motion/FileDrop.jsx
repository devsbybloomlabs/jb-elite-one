/**
 * File Upload (after Aceternity's), kept to a plain <input type="file"> inside a <label>, so a click (or the camera on a
 * phone, with `capture`) opens the picker, keyboard focus works, and tests can still setInputFiles on it.
 * Adds: drop a file on it (the zone lights up in JB blue and the icon lifts), and the chosen file's name slides in.
 *
 *   <FileDrop label="Export file (CSV)" accept=".csv" file={file} onFile={setFile} hint="Drop the export here, or choose it" />
 *
 * `useFileDrop(onFile)` gives the same drop handling to any container (the receipt card's buttons use it).
 * Reduced motion: no lift or slide, the highlight still shows.
 */
import { useId, useState } from "react";
import { FileCheck2, Upload } from "lucide-react";
import { cn } from "@/lib/utils";

export function useFileDrop(onFile, { disabled } = {}) {
  const [over, setOver] = useState(false);
  const props = disabled ? {} : {
    onDragOver: (e) => { if ([...(e.dataTransfer?.types || [])].includes("Files")) { e.preventDefault(); setOver(true); } },
    onDragLeave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(false); },
    onDrop: (e) => {
      e.preventDefault();
      setOver(false);
      const f = e.dataTransfer?.files?.[0];
      if (f) onFile(f);
    },
    "data-over": over || undefined,
  };
  return [props, over];
}

export default function FileDrop({ label, hint = "Drop a file here, or choose one", accept, capture, file, onFile, disabled, busy, busyText, className, inputProps = {} }) {
  const id = useId();
  const [drop] = useFileDrop((f) => onFile?.(f), { disabled });
  const name = file?.name;
  return (
    <label htmlFor={inputProps.id || id} {...drop}
      className={cn("group block min-w-0 cursor-pointer rounded-2xl border border-dashed border-white/15 bg-ink-900 px-4 py-3 transition-colors hover:border-jb/60 focus-within:border-jb data-[over]:border-jb data-[over]:bg-jb/10",
        disabled && "pointer-events-none opacity-50", className)}>
      {label && <span className="block text-xs font-medium text-white/60">{label}</span>}
      <input id={id} type="file" accept={accept} capture={capture} disabled={disabled} aria-label={typeof label === "string" ? label : undefined}
        className="sr-only" onChange={(e) => { onFile?.(e.target.files?.[0] || null); if (inputProps.resetAfter) e.target.value = ""; }}
        {...Object.fromEntries(Object.entries(inputProps).filter(([k]) => k !== "resetAfter"))} />
      <span className={cn("flex min-h-11 items-center gap-3", label && "mt-1.5")}>
        <span aria-hidden className="jb-drop-icon grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-jb/15 text-jb-soft">
          {name ? <FileCheck2 size={18} /> : <Upload size={18} />}
        </span>
        <span key={busy ? "busy" : name || "empty"} className={cn("jb-drop-name min-w-0 truncate text-sm", name ? "font-semibold text-white" : "text-white/55")}>
          {busy ? busyText || "Working…" : name || hint}
        </span>
      </span>
    </label>
  );
}

/**
 * Searchable picker over a server list: a button that opens a search box and matching rows.
 * load(q) returns a promise of rows; getKey/getLabel/getSub read a row. value is the picked key;
 * selectedLabel is shown on the button when the picked row isn't loaded (e.g. a saved value).
 */
import { useEffect, useState } from "react";
import { Check, ChevronsUpDown } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import {
  Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList,
} from "@/components/ui/shadcn/command";
import { cn } from "@/lib/utils";

export default function SearchPicker({
  label, value, onChange, load, getKey = (r) => r.id, getLabel = (r) => r.name, getSub,
  selectedLabel, placeholder = "Search", emptyText = "Nothing matches.", disabled,
}) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  const [picked, setPicked] = useState(null);
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    const t = setTimeout(() => {
      Promise.resolve(load(q)).then((rows) => live && setItems(rows || [])).catch(() => live && setItems([]));
    }, 200);
    return () => { live = false; clearTimeout(t); };
  }, [q, open]); // eslint-disable-line react-hooks/exhaustive-deps
  const shown = value ? (picked && getKey(picked) === value ? getLabel(picked) : selectedLabel || value) : "";
  return (
    <div>
      <p className="mb-1.5 text-xs font-medium text-white/60">{label}</p>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button type="button" aria-label={label} disabled={disabled}
            className="flex w-full items-center justify-between gap-2 rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-left text-sm disabled:opacity-60">
            <span className={cn("truncate", shown ? "text-white" : "text-white/50")}>{shown || placeholder}</span>
            <ChevronsUpDown size={14} className="shrink-0 text-white/40" />
          </button>
        </PopoverTrigger>
        <PopoverContent className="w-[min(92vw,420px)] border-white/10 bg-ink-800 p-0" align="start">
          <Command shouldFilter={false} className="bg-transparent">
            <CommandInput placeholder={placeholder} value={q} onValueChange={setQ} />
            <CommandList>
              <CommandEmpty>{emptyText}</CommandEmpty>
              <CommandGroup>
                {items.map((r) => (
                  <CommandItem key={getKey(r)} value={String(getKey(r))} className="flex items-center gap-2 py-2"
                    onSelect={() => { setPicked(r); onChange(r); setOpen(false); }}>
                    <Check size={14} className={value === getKey(r) ? "opacity-100" : "opacity-0"} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm text-white">{getLabel(r)}</p>
                      {getSub && getSub(r) && <p className="truncate text-xs text-white/45">{getSub(r)}</p>}
                    </div>
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </div>
  );
}

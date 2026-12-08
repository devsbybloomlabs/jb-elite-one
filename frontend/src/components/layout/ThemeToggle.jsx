/** Header switch for light and dark mode (P11.1). A click flips light/dark; the menu also offers "Same as device". */
import { Monitor, Moon, Sun } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import { useTheme } from "@/lib/theme";

const OPTIONS = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "Same as device", icon: Monitor },
];

export default function ThemeToggle() {
  const { pref, theme, setPref } = useTheme();
  const Icon = theme === "light" ? Sun : Moon;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" aria-label={`Theme: ${OPTIONS.find((o) => o.value === pref)?.label}. Change theme`}
                className="rounded-full p-2 text-white/70 transition hover:bg-white/10 hover:text-white">
          <Icon size={18} />
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-52 border-white/10 bg-ink-800 p-1 text-white">
        <div role="radiogroup" aria-label="Theme">
          {OPTIONS.map(({ value, label, icon: I }) => (
            <button key={value} type="button" role="radio" aria-checked={pref === value} onClick={() => setPref(value)}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[14px] transition ${pref === value ? "bg-white/[0.08] font-semibold text-white" : "text-white/75 hover:bg-white/[0.05] hover:text-white"}`}>
              <I size={16} aria-hidden /> {label}
            </button>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}

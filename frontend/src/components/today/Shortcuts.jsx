/**
 * The role's common tasks as large shortcuts (P21). A shortcut is a link, or an action the app knows: `clock` (the one
 * clock, lib/clock.jsx) and `search` (the Search sheet). The API only returns shortcuts the person may use.
 */
import { Link } from "react-router-dom";
import { BarChart3, Clock, FilePlus2, Kanban, ListPlus, ListTodo, Map as MapIcon, MapPin, Package, Receipt, Search, ShoppingCart, Sparkles, Stamp, Truck, UserSearch, Wrench, Building2 } from "lucide-react";
import { useClock, useClockPromptRef } from "@/lib/clock";
import { openSearch } from "@/components/layout/CommandPalette";

const ICON = { clock: Clock, search: Search, new_task: ListPlus, new_quote: FilePlus2, check_in: MapPin, find_customer: UserSearch,
  approvals: Stamp, pipeline: Kanban, scoreboard: BarChart3, dispatch: MapIcon, tickets: Wrench, purchase_orders: ShoppingCart,
  suppliers: Building2, orders: Package, shipments: Truck, invoices: Receipt, receipts: ListTodo };

export default function Shortcuts({ items }) {
  const clock = useClock();
  const clockPrompt = useClockPromptRef();  // PLAT-3: while "Clock in" shows here, the top-bar button steps aside
  if (!items?.length) return null;
  const cls = "flex min-h-14 items-center gap-3 rounded-2xl bg-ink-800 px-4 py-3 text-left text-[15px] font-semibold text-white transition hover:bg-ink-700 active:scale-[0.98] disabled:opacity-60";
  const run = (s) => {
    if (s.do === "clock") clock.begin(clock.state?.time_in && !clock.state?.time_out ? "out" : "in");
    else if (s.do === "search") openSearch(s.q || "");
  };
  return (
    <section aria-label="Shortcuts">
      <ul className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4">
        {items.map((s) => {
          const Icon = ICON[s.key] || Sparkles;
          let label = s.label;
          if (s.do === "clock" && clock.state?.time_in && !clock.state?.time_out) label = "Clock out";
          const inner = <><Icon size={20} className="shrink-0 text-jb-soft" aria-hidden /><span className="line-clamp-2 min-w-0">{label}</span></>;
          return (
            <li key={s.key}>
              {s.link
                ? <Link to={s.link} className={cls} data-testid={`shortcut-${s.key}`}>{inner}</Link>
                : <button type="button" onClick={() => run(s)} disabled={s.do === "clock" && clock.busy} className={`${cls} w-full`} data-testid={`shortcut-${s.key}`}
                    ref={s.do === "clock" && clock.state?.has_employee && !clock.state?.time_in ? clockPrompt : undefined}>{inner}</button>}
            </li>
          );
        })}
      </ul>
    </section>
  );
}

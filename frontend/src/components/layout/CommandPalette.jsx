import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, CalendarPlus, FilePlus2, IdCard, LifeBuoy, ListPlus, Receipt, UserCog, Users } from "lucide-react";
import { MODULE_META, modulePath } from "@/components/layout/nav";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { brandWithPlain } from "@/lib/brand";
import {
  CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList,
} from "@/components/ui/shadcn/command";

const PAGES = [
  { label: "My Space (My HR)", to: "/me", icon: IdCard },
  { label: "Help Desk (Help center)", to: "/help", icon: LifeBuoy },
  { label: "Notifications", to: "/notifications", icon: Bell },
  { label: "Account and security", to: "/account", icon: UserCog },
];

// Things people do every day, and the pages inside a module, so one search reaches them without opening the module first.
// `need` is [module, action?]: shown only when the person may use it.
const ACTIONS = [
  { label: "New quotation", to: "/sales/quotations/new", icon: FilePlus2, need: ["sales", "create"] },
  { label: "New task", to: "/comms/tasks?new=1", icon: ListPlus, need: ["comms", "create"] },
  { label: "Plan a visit", to: "/field?new=1", icon: CalendarPlus, need: ["field", "create"] },
  { label: "New expense claim", to: "/expenses/new", icon: Receipt, need: ["expenses"] },
];
const SUBPAGES = [
  { label: "Pipeline (Deal Room)", to: "/sales", need: ["sales"] },
  { label: "Quotations (Deal Room)", to: "/sales/quotations", need: ["sales"] },
  { label: "Customers (Deal Room)", to: "/sales/customers", need: ["sales"] },
  { label: "Equipment due (Deal Room)", to: "/sales/equipment", need: ["sales"] },
  { label: "Visits (Fieldwork)", to: "/field", need: ["field"] },
  { label: "Heat map (Fieldwork)", to: "/field/map", need: ["field"] },
  { label: "Inbox (The Desk)", to: "/comms", need: ["comms"] },
  { label: "Tasks (The Desk)", to: "/comms/tasks", need: ["comms"] },
  { label: "Service tickets (Service Bay)", to: "/service/tickets", need: ["service"] },
  { label: "My jobs (Service Bay)", to: "/service/my", need: ["service"] },
  { label: "Work orders (Service Bay)", to: "/service/work-orders", need: ["service"] },
  { label: "AI review queue", to: "/ai/reviews", need: ["ai"] },
  { label: "Users (Control Room)", to: "/admin/users", need: ["admin"] },
  { label: "Roles (Control Room)", to: "/admin/roles", need: ["admin"] },
  { label: "Rules (Control Room)", to: "/admin/rules", need: ["admin"] },
  { label: "Integrations (Control Room)", to: "/admin/integrations", need: ["admin"] },
];

// Cmd/Ctrl+K: jump to any module, page or customer. Opens instantly (keyboard-initiated, so no motion).
export default function CommandPalette({ open, onOpenChange, lastPaths = {} }) {
  const { modules, can } = useAuth();
  const nav = useNavigate();
  const [query, setQuery] = useState("");
  const [customers, setCustomers] = useState([]);

  useEffect(() => { if (!open) { setQuery(""); setCustomers([]); } }, [open]);

  // Customers are searched on the server: the dev DB holds far more than one page of them.
  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 2 || !can("sales")) { setCustomers([]); return undefined; }
    let live = true;
    const t = setTimeout(() => {
      api.get("/customers", { params: { q, limit: 6 } })
        .then((r) => live && setCustomers(r.data.items || []))
        .catch(() => live && setCustomers([]));
    }, 200);
    return () => { live = false; clearTimeout(t); };
  }, [query, open, can]);

  const go = (to) => { onOpenChange(false); nav(to); };
  const mods = useMemo(() => modules || [], [modules]);
  const allowed = (x) => can(...x.need);
  const actions = useMemo(() => ACTIONS.filter(allowed), [can]); // eslint-disable-line react-hooks/exhaustive-deps
  const subpages = useMemo(() => SUBPAGES.filter(allowed), [can]); // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange} contentClassName="max-w-xl border-white/10 bg-[#111] text-white data-[state=closed]:!animate-none data-[state=open]:!animate-none">
      <CommandInput value={query} onValueChange={setQuery} placeholder="Jump to a module, page or customer" />
      <CommandList>
        <CommandEmpty>No match.</CommandEmpty>
        {actions.length > 0 && (
          <CommandGroup heading="Do something">
            {actions.map((a) => (
              <CommandItem key={a.to} value={`action ${a.label}`} onSelect={() => go(a.to)}>
                <a.icon className="mr-2" />
                {a.label}
              </CommandItem>
            ))}
          </CommandGroup>
        )}
        <CommandGroup heading="Modules">
          {mods.map((m) => {
            const Icon = MODULE_META[m.key]?.icon;
            return (
              <CommandItem key={m.key} value={`module ${brandWithPlain(m.key, m.label)}`} onSelect={() => go(lastPaths[m.key] || modulePath(m.key))}>
                {Icon && <Icon className="mr-2" />}
                {brandWithPlain(m.key, m.label)}
              </CommandItem>
            );
          })}
        </CommandGroup>
        <CommandGroup heading="Pages">
          {subpages.map((p) => (
            <CommandItem key={p.to} value={`page ${p.label}`} onSelect={() => go(p.to)}>
              <span className="mr-2 inline-block w-4" aria-hidden />
              {p.label}
            </CommandItem>
          ))}
          {PAGES.map((p) => (
            <CommandItem key={p.to} value={`page ${p.label}`} onSelect={() => go(p.to)}>
              <p.icon className="mr-2" />
              {p.label}
            </CommandItem>
          ))}
        </CommandGroup>
        {customers.length > 0 && (
          <CommandGroup heading="Customers">
            {customers.map((c) => (
              <CommandItem key={c.code} value={`customer ${c.name} ${c.code} ${query}`} onSelect={() => go(`/sales/customers/${c.code}`)}>
                <Users className="mr-2" />
                <span className="flex-1 truncate">{c.name}</span>
                <span className="ml-2 text-xs text-white/40">{c.code}</span>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
      </CommandList>
    </CommandDialog>
  );
}

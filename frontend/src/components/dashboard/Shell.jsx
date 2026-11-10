import { Bell, FileText, LayoutGrid, Mail, MessageSquare, Search, Settings, TrendingUp, Users } from "lucide-react";

const NAV = [
  { label: "Dashboard", icon: LayoutGrid, active: true },
  { label: "Bloom Connect", icon: MessageSquare, connect: true },
  { label: "Revenue", icon: TrendingUp },
  { label: "Members", icon: Users },
  { label: "Reports", icon: FileText, badge: 2 },
  { label: "Settings", icon: Settings },
];

export function Sidebar({ onOpenConnect }) {
  return (
    <aside className="hidden w-[232px] shrink-0 flex-col bg-black px-5 py-6 lg:flex">
      <div className="mb-10 flex items-center gap-3">
        <img src="/jb-logo.png" alt="JB Elite" className="h-9 w-9 rounded-full" />
        <span className="text-[15px] font-extrabold tracking-wide">JB ELITE</span>
      </div>
      <nav className="flex flex-col gap-1.5" aria-label="Main">
        {NAV.map(({ label, icon: Icon, active, badge, connect }) => (
          <a
            key={label}
            href={connect ? "#connect=/chats" : "#top"}
            onClick={connect ? (e) => { e.preventDefault(); onOpenConnect("/chats"); } : undefined}
            aria-current={active ? "page" : undefined}
            className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
              active ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/5 hover:text-white"
            }`}
          >
            <Icon size={17} />
            {label}
            {badge && (
              <span className="ml-auto grid h-5 min-w-5 place-items-center rounded-full bg-jb px-1.5 text-[11px] font-bold text-black">
                {badge}
              </span>
            )}
          </a>
        ))}
      </nav>
      <div className="mt-auto rounded-2xl bg-gradient-to-b from-white/10 to-jb/30 p-4">
        <p className="text-xs font-extrabold leading-snug tracking-wide">ELITE PERFORMANCE,<br />EVERY DAY</p>
        <p className="mt-1 text-xs text-white/55">Demo data. Not live figures.</p>
      </div>
    </aside>
  );
}

export function Topbar({ ceo, onOpenConnect }) {
  return (
    <header className="flex items-center gap-4 px-1 pb-5">
      <img src="/jb-logo.png" alt="JB Elite" className="h-8 w-8 rounded-full lg:hidden" />
      <label className="flex max-w-sm flex-1 items-center gap-2 text-white/40 focus-within:text-white">
        <Search size={16} />
        <input
          placeholder="Search transactions"
          className="w-full bg-transparent text-sm outline-none placeholder:text-white/35"
        />
      </label>
      <button aria-label="Notifications" className="rounded-full p-2 text-white/70 transition hover:bg-white/10 active:scale-95">
        <Bell size={18} />
      </button>
      <button aria-label="Messages" onClick={() => onOpenConnect("/chats")} className="rounded-full p-2 text-white/70 transition hover:bg-white/10 active:scale-95">
        <Mail size={18} />
      </button>
      <div className="flex items-center gap-3">
        <div className="hidden text-right sm:block">
          <p className="text-sm font-semibold leading-none">{ceo?.name}</p>
          <p className="mt-1 text-[11px] text-white/40">{ceo?.role}</p>
        </div>
        <div className="grid h-9 w-9 place-items-center rounded-full bg-jb text-sm font-extrabold text-black">
          {ceo?.name?.[0] ?? "J"}
        </div>
      </div>
    </header>
  );
}

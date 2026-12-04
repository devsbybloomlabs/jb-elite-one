import { useCallback, useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { CircleQuestionMark, IdCard, LifeBuoy, LogOut, Menu, MessageSquare, UserCog } from "lucide-react";
import ConnectModal from "@/components/connect/ConnectModal";
import NotificationBell from "@/components/layout/NotificationBell";
import { MODULE_META, modulePath } from "@/components/layout/nav";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { roleLabel } from "@/lib/format";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";

function SideNav({ modules, onNavigate, onOpenConnect, showConnect, poweredBy }) {
  return (
    <>
      <div className="mb-8 flex items-center gap-3">
        <img src="/jb-logo.png" alt="JB Elite" className="h-9 w-9 rounded-full" />
        <span className="text-[15px] font-extrabold tracking-wide">JB ELITE ONE</span>
      </div>
      <nav className="flex flex-col gap-1" aria-label="Modules">
        {modules.map(({ key, label }) => {
          const Icon = MODULE_META[key]?.icon;
          return (
            <NavLink key={key} to={modulePath(key)} onClick={onNavigate}
                     className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                       isActive ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/5 hover:text-white"}`}>
              {Icon && <Icon size={17} />}
              {label}
            </NavLink>
          );
        })}
      </nav>
      <nav className="flex flex-col" aria-label="Personal">
        <NavLink to="/me" onClick={onNavigate}
                 className={({ isActive }) => `mt-2 flex items-center gap-3 rounded-xl border-t border-white/[0.06] px-3 py-2 pt-3 text-sm font-medium transition-colors ${
                   isActive ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/5 hover:text-white"}`}>
          <IdCard size={17} />
          My HR
        </NavLink>
        <NavLink to="/help" onClick={onNavigate}
                 className={({ isActive }) => `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
                   isActive ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/5 hover:text-white"}`}>
          <LifeBuoy size={17} />
          Help
        </NavLink>
      </nav>
      {showConnect && (
        <button onClick={() => { onNavigate?.(); onOpenConnect("/chats"); }}
                className="mt-6 flex items-center gap-3 rounded-xl border border-white/10 px-3 py-2.5 text-left text-sm text-white/70 transition hover:bg-white/5 hover:text-white">
          <MessageSquare size={17} />
          <span>
            Bloom Connect
            <span className="block text-[11px] text-white/60">{poweredBy}</span>
          </span>
        </button>
      )}
    </>
  );
}

export default function AppShell() {
  const { user, modules, logout, can } = useAuth();
  const [drawer, setDrawer] = useState(false);

  // Connect modal state lives in the URL hash (#connect=/contacts) so it survives refresh.
  const readHash = () => window.location.hash.match(/^#connect=(\/[a-z]*)/)?.[1] ?? null;
  const [connectPath, setConnectPath] = useState(readHash);
  const openConnect = useCallback((p) => { window.location.hash = `connect=${p}`; }, []);
  const closeConnect = useCallback(() => {
    window.history.pushState(null, "", window.location.pathname + window.location.search);
    setConnectPath(null);
  }, []);
  useEffect(() => {
    const onHash = () => setConnectPath(readHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const showConnect = can("marketing") || can("sales");
  // PLT-11: the powered-by line comes from the branding rule (super admin can change it)
  const [poweredBy, setPoweredBy] = useState("Powered by Bloom DevLabs");
  useEffect(() => {
    api.get("/meta/branding").then((r) => r.data?.powered_by && setPoweredBy(r.data.powered_by)).catch(() => {});
  }, []);

  return (
    <div className="board-glow flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-[232px] shrink-0 flex-col overflow-y-auto bg-black px-5 py-6 lg:flex">
        <SideNav modules={modules} onOpenConnect={openConnect} showConnect={showConnect} poweredBy={poweredBy} />
      </aside>

      <Sheet open={drawer} onOpenChange={setDrawer}>
        <SheetContent side="left" className="flex w-64 flex-col overflow-y-auto border-white/[0.06] bg-black px-5 py-6 text-white">
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <SheetDescription className="sr-only">Modules you can open</SheetDescription>
          <SideNav modules={modules} onNavigate={() => setDrawer(false)} onOpenConnect={openConnect} showConnect={showConnect} poweredBy={poweredBy} />
        </SheetContent>
      </Sheet>

      <main className="min-w-0 flex-1 p-4 sm:p-6">
        <header className="mb-5 flex items-center gap-3">
          <button aria-label="Open menu" onClick={() => setDrawer(true)} className="rounded-full p-2 text-white/70 hover:bg-white/10 lg:hidden">
            <Menu size={20} />
          </button>
          <div className="flex-1" />
          <NavLink to="/help" aria-label="Help center" className="rounded-full p-2 text-white/70 transition hover:bg-white/10">
            <CircleQuestionMark size={18} />
          </NavLink>
          <NotificationBell />
          <NavLink to="/account" aria-label="Account and security" className="rounded-full p-2 text-white/70 transition hover:bg-white/10">
            <UserCog size={18} />
          </NavLink>
          <div className="hidden text-right sm:block">
            <p className="text-sm font-semibold leading-none">{user?.name}</p>
            <p className="mt-1 text-[11px] text-white/40">{user?.role_ids?.map(roleLabel).join(", ")}</p>
          </div>
          <div className="grid h-9 w-9 place-items-center rounded-full bg-jb text-sm font-extrabold text-black">{user?.name?.[0] ?? "J"}</div>
          <button aria-label="Sign out" onClick={logout} className="rounded-full p-2 text-white/50 transition hover:bg-white/10 hover:text-white">
            <LogOut size={17} />
          </button>
        </header>
        <Outlet context={{ openConnect }} />
      </main>
      {connectPath && <ConnectModal path={connectPath} onClose={closeConnect} />}
    </div>
  );
}

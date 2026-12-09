/**
 * The account card (P15, BugSmash #10). Everything personal lives here instead of in the sidebar and the top bar:
 * Account settings, My Space, Help Desk, the tour, Report a bug, light or dark, install, sign out.
 * On a computer it opens from the name and photo in the top bar; on a phone the one avatar button opens it as a
 * bottom sheet that also carries the shortcuts the top bar no longer has room for (JB AI, notifications).
 */
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Bell, Bug, ChevronRight, ChevronsUpDown, Compass, Download, IdCard, LifeBuoy, LogOut, Monitor, Moon, Sparkles, Sun } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";
import Avatar from "@/components/layout/Avatar";
import { openAce } from "@/components/layout/AceLauncher";
import { useAuth } from "@/lib/auth";
import { brandName } from "@/lib/brand";
import { roleLabel } from "@/lib/format";
import { promptInstall, reopenInstall, useInstall } from "@/lib/install";
import { useTheme } from "@/lib/theme";
import { useTour } from "@/lib/tour";
import { useUnread } from "@/lib/unread";

const THEMES = [
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
  { value: "system", label: "Auto", icon: Monitor },
];

const rowCls = "group flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left text-[15px] font-medium text-white/90 transition-colors hover:bg-white/[0.06] active:scale-[0.985] active:bg-white/[0.09]";

function Chip({ icon: Icon }) {
  return <span aria-hidden className="grid h-8 w-8 shrink-0 place-items-center rounded-[10px] bg-jb/15 text-jb-soft"><Icon size={17} strokeWidth={2.1} /></span>;
}

function Group({ children, label }) {
  return (
    <div role="group" aria-label={label} className="flex flex-col gap-px rounded-2xl bg-white/[0.045] p-1">{children}</div>
  );
}

function Row({ icon, children, to, onClick, trailing, danger, ...rest }) {
  const body = (
    <>
      <Chip icon={icon} />
      <span className={`min-w-0 flex-1 truncate ${danger ? "text-red-300" : ""}`}>{children}</span>
      {trailing}
      {!danger && !trailing && <ChevronRight size={15} className="shrink-0 text-white/25 transition-transform group-hover:translate-x-0.5" aria-hidden />}
    </>
  );
  if (to) return <Link to={to} onClick={onClick} className={rowCls} {...rest}>{body}</Link>;
  return <button type="button" onClick={onClick} className={rowCls} {...rest}>{body}</button>;
}

const Count = ({ n }) => (n > 0
  ? <span className="grid min-w-[20px] place-items-center rounded-full bg-jb px-1.5 text-[11px] font-bold leading-5 text-black">{n > 99 ? "99+" : n}</span>
  : null);

function AccountBody({ mobile, onDone, onReportBug }) {
  const { user, logout, can } = useAuth();
  const { pref, setPref } = useTheme();
  const { start } = useTour();
  const unread = useUnread();
  const install = useInstall();
  const nav = useNavigate();
  const done = (fn) => () => { onDone(); fn?.(); };

  return (
    <div className="flex flex-col gap-3">
      <Link to="/account" onClick={onDone} data-testid="account-settings-link"
            className="group flex items-center gap-3.5 rounded-2xl bg-white/[0.045] p-3 transition-colors hover:bg-white/[0.07] active:scale-[0.985]">
        <Avatar user={user} size={52} />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-[17px] font-bold leading-tight">{user?.name}</span>
          <span className="mt-0.5 block truncate text-[13px] text-white/50">{user?.role_ids?.map(roleLabel).join(", ")}</span>
          <span className="mt-1 block text-[13px] font-semibold text-jb-soft">Account settings</span>
        </span>
        <ChevronRight size={18} className="shrink-0 text-white/25 transition-transform group-hover:translate-x-0.5" aria-hidden />
      </Link>

      {mobile && (
        <Group label="Shortcuts">
          {can("ai") && <Row icon={Sparkles} onClick={done(openAce)}>{brandName("ai")}</Row>}
          <Row icon={Bell} to="/notifications" onClick={onDone} trailing={<Count n={unread} />}>Notifications</Row>
        </Group>
      )}

      <Group label="Personal">
        <Row icon={IdCard} to="/me" onClick={onDone}>{brandName("me")}</Row>
        <Row icon={LifeBuoy} to="/help" onClick={onDone}>{brandName("help")}</Row>
        <Row icon={Compass} onClick={done(start)}>Take the tour</Row>
        {onReportBug && <Row icon={Bug} onClick={done(onReportBug)}>Report a bug</Row>}
        {install.available && !install.installed && (
          <Row icon={Download} onClick={done(() => (install.canPrompt ? promptInstall() : reopenInstall()))}>Install the app</Row>
        )}
      </Group>

      <div role="radiogroup" aria-label="Appearance" className="grid grid-cols-3 gap-1 rounded-2xl bg-white/[0.045] p-1">
        {THEMES.map(({ value, label, icon: I }) => (
          <button key={value} type="button" role="radio" aria-checked={pref === value} onClick={() => setPref(value)}
                  className={`flex items-center justify-center gap-1.5 rounded-xl py-2 text-[13px] font-semibold transition-colors active:scale-[0.97] ${
                    pref === value ? "bg-white/[0.14] text-white" : "text-white/55 hover:text-white"}`}>
            <I size={15} aria-hidden /> {label}
          </button>
        ))}
      </div>

      <Group label="Sign out">
        <Row icon={LogOut} danger onClick={done(() => { logout(); nav("/", { replace: true }); })}>Sign out</Row>
      </Group>
    </div>
  );
}

/** Desktop: the name and photo in the top bar open the card. */
export function AccountMenu({ onReportBug }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" data-tour="account" aria-label="Your account" aria-haspopup="dialog"
                className="flex items-center gap-2.5 rounded-full py-1 pl-3 pr-1 transition-colors hover:bg-white/[0.08] active:scale-[0.98] data-[state=open]:bg-white/[0.08]">
          <span className="hidden text-right sm:block">
            <span className="block text-sm font-semibold leading-none">{user?.name}</span>
            <span className="mt-1 block text-[11px] text-white/40">{user?.role_ids?.map(roleLabel).join(", ")}</span>
          </span>
          <Avatar user={user} size={36} />
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" sideOffset={10} className="w-[340px] rounded-3xl border-white/[0.06] bg-ink-800 p-2.5 text-white">
        <AccountBody onDone={() => setOpen(false)} onReportBug={onReportBug} />
      </PopoverContent>
    </Popover>
  );
}

export const openAccount = () => window.dispatchEvent(new Event("jb:open-account"));

/** The profile row at the bottom of the sidebar (and the phone menu drawer): photo, name and role. On a computer it opens
 *  the account card beside it; in the phone drawer it closes the drawer and opens the account sheet. */
export function ProfileRow({ mobile, rail, onNavigate, onReportBug }) {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  const roles = user?.role_ids?.map(roleLabel).join(", ");
  const row = "group flex w-full min-w-0 items-center gap-3 rounded-2xl bg-white/[0.04] p-2 text-left transition-colors hover:bg-white/[0.07] active:scale-[0.98] data-[state=open]:bg-white/[0.07]";
  const body = (
    <>
      <Avatar user={user} size={rail ? 36 : 38} />
      {!rail && (
        <>
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-semibold leading-tight">{user?.name}</span>
            <span className="mt-0.5 block truncate text-[11px] text-white/45">{roles}</span>
          </span>
          <ChevronsUpDown size={15} className="shrink-0 text-white/30" aria-hidden />
        </>
      )}
    </>
  );
  if (mobile) {
    return (
      <button type="button" data-testid="sidebar-profile" onClick={() => { onNavigate?.(); openAccount(); }} className={row}>{body}</button>
    );
  }
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" data-testid="sidebar-profile" aria-label={`${user?.name || "Your"} account`} aria-haspopup="dialog" title={rail ? user?.name : undefined}
                className={rail ? "rounded-full transition active:scale-90" : row}>{body}</button>
      </PopoverTrigger>
      <PopoverContent side="right" align="end" sideOffset={14} className="w-[340px] rounded-3xl border-white/[0.06] bg-ink-800 p-2.5 text-white">
        <AccountBody onDone={() => setOpen(false)} onReportBug={onReportBug} />
      </PopoverContent>
    </Popover>
  );
}

/** Phone: one avatar button (with a dot when something is unread) opens the card as a bottom sheet. */
export function AccountSheet({ onReportBug }) {
  const { user } = useAuth();
  const unread = useUnread();
  const [open, setOpen] = useState(false);
  useEffect(() => {
    const on = () => setOpen(true);
    window.addEventListener("jb:open-account", on);
    return () => window.removeEventListener("jb:open-account", on);
  }, []);
  return (
    <>
      <button type="button" data-tour="account" onClick={() => setOpen(true)} aria-haspopup="dialog"
              aria-label={`Your account and shortcuts${unread ? `, ${unread} unread notifications` : ""}`}
              className="relative grid h-11 w-11 shrink-0 place-items-center rounded-full transition-transform active:scale-90">
        <Avatar user={user} size={34} />
        {unread > 0 && <span aria-hidden className="absolute right-0 top-0 h-3 w-3 rounded-full border-2 border-[rgb(var(--ink-900))] bg-jb" />}
      </button>
      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="bottom" handle className="max-h-[90dvh] overflow-y-auto rounded-t-[28px] border-white/[0.06] bg-ink-800 px-3 pb-[max(1rem,env(safe-area-inset-bottom))] pt-1.5 text-white">
          <SheetTitle className="sr-only">Your account</SheetTitle>
          <SheetDescription className="sr-only">Account settings, shortcuts, appearance and sign out</SheetDescription>
          <AccountBody mobile onDone={() => setOpen(false)} onReportBug={onReportBug} />
        </SheetContent>
      </Sheet>
    </>
  );
}

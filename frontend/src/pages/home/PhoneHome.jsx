/**
 * Home on the phone (P15C, Squadzip reference in the JB brand): a composer row with your photo and a rounded
 * "What's happening?" field, four shortcuts, three summary tiles, then dense posts. Your photo opens the profile and
 * clock panel; the field opens the full-screen composer; "Templates" lists the report forms. Below `lg` only.
 */
import { forwardRef, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Avatar } from "@/components/feed/StoryCard";
import Feed from "@/components/feed/Feed";
import PhoneComposer from "@/components/feed/PhoneComposer";
import { ItineraryCtx } from "@/components/feed/ItineraryRows";
import MePanel from "@/components/attendance/MePanel";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";
import { useApi } from "@/lib/useApi";

const SCOPES = [{ value: "all", label: "All" }, { value: "people", label: "People" }, { value: "system", label: "System" },
  { value: "department", label: "My department" }, { value: "mine", label: "Mine" }];

function Tile({ n, of, label, to }) {
  const inner = (
    <>
      <span className="block text-[30px] font-bold leading-none tracking-tight tabular-nums text-white">{n}</span>
      <span className="mt-1.5 block text-[12px] leading-tight text-white/65">{of != null ? `of ${of} ` : ""}{label}</span>
    </>
  );
  const cls = "flex h-full min-h-[92px] flex-col items-center justify-center rounded-2xl bg-ink-800 px-2 py-3 text-center transition active:scale-[0.97]";
  return <li data-metric="" className="flex flex-col [&>*]:flex-1">{to ? <Link to={to} className={cls}>{inner}</Link> : <div className={cls}>{inner}</div>}</li>;
}

const PhoneHome = forwardRef(function PhoneHome({ user, data, reload, can, scope, setScope, params }, feedRef) {
  const [panel, setPanel] = useState(false);
  const [composer, setComposer] = useState(false);
  const [picker, setPicker] = useState(false);
  const [tpl, setTpl] = useState("");
  const { data: tplData } = useApi("/activity/templates");
  const templates = useMemo(() => tplData?.items || [], [tplData]);
  const t = data?.tiles;
  const openComposer = (key = "") => { setTpl(key); setComposer(true); };
  const itinerary = useMemo(() => (data ? { items: data.itinerary, done: data.itinerary_done, reload, canDone: can("comms", "edit") } : null), [data, reload, can]);

  const short = [
    can("comms") && { label: "Task", to: "/comms/tasks?new=1" },
    can("field") && { label: "Event", to: "/field?new=1" },
    can("expenses") && { label: "Expenses", to: "/expenses/new" },
    { label: "Templates", onClick: () => setPicker(true) },
  ].filter(Boolean);
  const link = "inline-flex min-h-11 items-center rounded-full px-3 text-[15px] font-semibold text-jb-soft transition active:bg-white/10";

  return (
    <ItineraryCtx.Provider value={itinerary}>
      <div className="-mt-1 pb-[calc(1rem+var(--bottom-bar-h,0px))]">
        <section aria-label="Write a post" data-tour="composer" className="-mx-4 bg-ink-800 px-4 pb-1.5 pt-3.5 sm:-mx-6 sm:px-6">
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => setPanel(true)} aria-label="Open your profile and clock" className="rounded-full transition active:scale-95">
              <Avatar name={user?.name} size={46} userId={user?.id} />
            </button>
            <button type="button" onClick={() => openComposer()} data-testid="phone-composer-open"
                    className="h-11 min-w-0 flex-1 truncate rounded-full bg-ink-700 px-4 text-left text-[16px] text-white/55 transition active:bg-ink-600">
              What's happening?
            </button>
          </div>
          <div className="mt-1 flex items-center justify-between px-0.5" role="group" aria-label="Shortcuts">
            {short.map((s) => (s.to
              ? <Link key={s.label} to={s.to} className={link}>{s.label}</Link>
              : <button key={s.label} type="button" onClick={s.onClick} className={link}>{s.label}</button>))}
          </div>
        </section>

        {t && (
          <ul className="mt-2 grid grid-cols-3 gap-2" aria-label="Summary">
            <Tile n={t.open_tasks} label={t.open_tasks === 1 ? "Unfinished task" : "Unfinished tasks"} to={can("comms") ? "/comms/tasks" : null} />
            {can("sales")
              ? <Tile n={t.stale_deals} of={t.deals} label={`deals not updated in ${t.stale_deal_days} days`} to="/sales" />
              : <Tile n={t.approvals} label={t.approvals === 1 ? "Approval waiting" : "Approvals waiting"} to="/approvals" />}
            <Tile n={t.expense_approvals} label="Expenses for approval" to={can("expenses") ? "/expenses/approvals" : "/approvals"} />
          </ul>
        )}

        <div role="group" aria-label="Show posts" className="-mx-4 mt-3 flex gap-1 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:-mx-6 sm:px-6 [&::-webkit-scrollbar]:hidden">
          {SCOPES.map((s) => (
            <button key={s.value} type="button" aria-pressed={scope === s.value} onClick={() => setScope(s.value)}
                    className={`shrink-0 rounded-full px-3.5 py-2 text-[14px] font-semibold transition active:scale-[0.97] ${scope === s.value ? "bg-jb text-black" : "bg-ink-800 text-white/70"}`}>
              {s.label}
            </button>
          ))}
        </div>

        <div className="mt-2">
          <Feed ref={feedRef} params={params} empty="Nothing posted yet. Visits, clock-ins and deal updates show up here." />
        </div>
      </div>

      <MePanel open={panel} onOpenChange={setPanel} home={data} reload={reload} canDone={can("comms", "edit")} />
      <PhoneComposer open={composer} onClose={() => setComposer(false)} user={user} templates={templates} initialTemplate={tpl}
                     onPosted={(p) => feedRef.current?.prepend(p)} />

      <Sheet open={picker} onOpenChange={setPicker}>
        <SheetContent side="bottom" aria-describedby={undefined} className="max-h-[80vh] overflow-y-auto rounded-t-[28px] border-0 bg-ink-800 px-4 pb-[calc(1.5rem+var(--bottom-bar-h,0px))] pt-6 text-white">
          <SheetTitle className="text-[19px] font-bold text-white">Report templates</SheetTitle>
          <SheetDescription className="text-[14px] text-white/60">A two-minute report for your team. Ticked options become ziptags.</SheetDescription>
          <ul className="mt-4 grid gap-2">
            {templates.map((x) => (
              <li key={x.key}>
                <button type="button" onClick={() => { setPicker(false); openComposer(x.key); }}
                        className="flex w-full items-center justify-between rounded-2xl bg-ink-700 px-4 py-3.5 text-left transition active:scale-[0.98]">
                  <span className="text-[16px] font-semibold text-white">{x.label}</span>
                  <span className="text-[13px] font-medium text-jb-soft">#{x.tag}</span>
                </button>
              </li>
            ))}
            {!templates.length && <li className="py-4 text-[14px] text-white/60">No templates yet.</li>}
          </ul>
        </SheetContent>
      </Sheet>
    </ItineraryCtx.Provider>
  );
});

export default PhoneHome;

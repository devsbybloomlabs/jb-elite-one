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
import { openMe } from "@/components/layout/MeSheet";
import ClockFeedCard from "@/components/attendance/ClockFeedCard";
import { useQuickActions, useShortcuts } from "@/pages/home/QuickActions";
import { useApi } from "@/lib/useApi";
import BookmarkedTags from "@/components/feed/BookmarkedTags";
import DayCards from "@/pages/home/DayCards";
import { useClock } from "@/lib/clock";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import FeedFinder, { FindToggle } from "@/components/feed/FeedFinder";

const SCOPES = [{ value: "all", label: "All" }, { value: "people", label: "People" }, { value: "system", label: "System" },
  { value: "department", label: "My department" }, { value: "mine", label: "Mine" }];

function Tile({ n, of, label, to }) {
  const inner = (
    <>
      <span className="block text-[26px] font-bold leading-none tracking-tight tabular-nums text-white">{n}{of != null && <span className="ml-1 text-[15px] font-semibold text-white/45">/ {of}</span>}</span>
      <span className="mt-2 block truncate text-[13px] leading-none text-white/65">{label}</span>
    </>
  );
  const cls = "flex h-full min-h-[84px] flex-col justify-center rounded-2xl bg-ink-800 px-3.5 py-3 text-left transition active:scale-[0.97]";
  return <li data-metric="" className="flex min-w-0 flex-col [&>*]:flex-1">{to ? <Link to={to} className={cls}>{inner}</Link> : <div className={cls}>{inner}</div>}</li>;
}

const PhoneHome = forwardRef(function PhoneHome({ user, data, reload, can, scope, setScope, params, finder }, feedRef) {
  const { state: clock } = useClock();
  const notIn = !!clock?.has_employee && clock.status !== "leave" && !clock.time_in && !clock.time_out;
  const [composer, setComposer] = useState(false);
  const [tpl, setTpl] = useState("");
  const { data: tplData } = useApi("/activity/templates");
  const templates = useMemo(() => tplData?.items || [], [tplData]);
  const t = data?.tiles;
  const openComposer = (key = "") => { setTpl(key); setComposer(true); };
  const qa = useQuickActions({ templates, recent: tplData?.recent || [], onTemplate: openComposer, onChanged: reload });
  const itinerary = useMemo(() => (data ? { items: data.itinerary, done: data.itinerary_done, reload, canDone: can("comms", "edit") } : null), [data, reload, can]);

  const short = useShortcuts(qa.open);
  const link = "inline-flex min-h-11 shrink-0 items-center whitespace-nowrap rounded-full px-2.5 text-[15px] font-semibold text-jb-soft transition active:bg-white/10";

  return (
    <ItineraryCtx.Provider value={itinerary}>
      <div className="-mt-1 pb-[calc(1.5rem+var(--bottom-bar-h,0px))]">
        {notIn && <ClockFeedCard className="mt-1" />}
        <DayCards className="mt-3 first:mt-1" hasReason={!!t && (t.approvals > 0 || t.open_tasks > 0)} />
        {!notIn && <ClockFeedCard className="mt-3" />}
        <section aria-label="Write a post" data-tour="composer" className="mt-3 rounded-[20px] bg-ink-800 px-3.5 pb-1.5 pt-3.5">
          <div className="flex items-center gap-3">
            <button type="button" onClick={openMe} aria-label="Open your profile and clock" className="rounded-full transition active:scale-95">
              <Avatar name={user?.name} size={46} userId={user?.id} />
            </button>
            <button type="button" onClick={() => openComposer()} data-testid="phone-composer-open"
                    className="h-11 min-w-0 flex-1 truncate rounded-full bg-ink-700 px-4 text-left text-[16px] text-white/55 transition active:bg-ink-600">
              What's happening?
            </button>
          </div>
          <div className="-mx-1 mt-1 flex items-center justify-between gap-1 overflow-x-auto px-0.5 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" role="group" aria-label="Shortcuts">
            {short.map((s) => <button key={s.label} type="button" onClick={s.run} className={link}>{s.label}</button>)}
          </div>
        </section>

        {t && (
          <ul className="mt-3 grid grid-cols-3 gap-2.5" aria-label="Summary">
            <Tile n={t.open_tasks} label="Open tasks" to={can("comms") ? "/comms/tasks" : null} />
            {can("sales") && t.deals > 0
              ? <Tile n={t.stale_deals} of={t.deals} label={`Stale ${t.stale_deal_days}d+`} to="/sales" />
              : <Tile n={t.approvals} label="To approve" to="/approvals" />}
            <Tile n={t.expense_approvals} label="Claims to approve" to={can("expenses") ? "/expenses/approvals" : "/approvals"} />
          </ul>
        )}

        <BookmarkedTags className="mt-3" />

        {/* P21 H2: a Rubber Segment of pressed buttons that scrolls sideways */}
        <div style={{ WebkitMaskImage: "linear-gradient(90deg, transparent 0, #000 16px, #000 calc(100% - 28px), transparent 100%)", maskImage: "linear-gradient(90deg, transparent 0, #000 16px, #000 calc(100% - 28px), transparent 100%)" }}
             className="-mx-4 mt-4 overflow-x-auto px-4 pb-1 [scrollbar-width:none] sm:-mx-6 sm:px-6 [&::-webkit-scrollbar]:hidden">
          <div className="flex w-max items-center gap-2">
            {finder && <FindToggle open={finder.findOpen} active={finder.finding} onClick={() => finder.setFindOpen((o) => !o)} />}
            <RubberSegment pressed fit aria-label="Show posts" items={SCOPES} value={scope} onChange={setScope} className="w-max" />
          </div>
        </div>
        {finder?.findOpen && <div className="mt-3"><FeedFinder value={finder.find} onChange={finder.setFind} onClose={() => finder.setFindOpen(false)} /></div>}

        <div className="mt-3">
          <Feed ref={feedRef} params={params} empty={finder?.finding ? "No posts match. Change or clear the filters above." : "Nothing posted yet. Visits, clock-ins and deal updates show up here."} />
        </div>
      </div>

      <PhoneComposer open={composer} onClose={() => setComposer(false)} user={user} templates={templates} initialTemplate={tpl}
                     onPosted={(p) => feedRef.current?.prepend(p)} />

      {qa.ui}
    </ItineraryCtx.Provider>
  );
});

export default PhoneHome;

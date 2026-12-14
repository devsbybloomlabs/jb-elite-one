/**
 * Home (P11, Squadzip reference): the first screen for every role. Clock-in with location, today's itinerary, the
 * tiles staff know from Squadzip (unfinished tasks, deals not updated, approvals), then the composer and the feed.
 */
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { presencePhotoUrl } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import Composer from "@/components/feed/Composer";
import Feed from "@/components/feed/Feed";
import PlaceButton from "@/components/PlaceButton";
import { fmtMinutes, useClock } from "@/lib/clock";
import WhosIn from "@/components/attendance/WhosIn";
import InfoTip from "@/components/ui/InfoTip";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import { recall, remember } from "@/lib/offline";
import { Box, rowMeta, tickable, useTaskTicks } from "@/components/feed/ItineraryRows";
import PhoneHome from "@/pages/home/PhoneHome";
import BookmarkedTags from "@/components/feed/BookmarkedTags";
import DayCards from "@/pages/home/DayCards";
import ClockFeedCard from "@/components/attendance/ClockFeedCard";
import FeedFinder, { EMPTY_FIND, FindToggle, findActive, findParams } from "@/components/feed/FeedFinder";
import { useQuickActions, useShortcuts } from "@/pages/home/QuickActions";
import { usePhone } from "@/components/feed/phone";
import { usePullToRefresh } from "@/lib/pullToRefresh";
import { useLive } from "@/lib/live";
import { fmtDayLong, fmtTime, fmtWeekday, greeting } from "@/lib/format";

const hhmm = fmtTime;
const dayName = fmtDayLong;


function Tiles({ tiles, can }) {
  const list = [
    { n: tiles.open_tasks, label: tiles.open_tasks === 1 ? "Unfinished task" : "Unfinished tasks", to: can("comms") ? "/comms" : null },
    // "0 of 0 deals" says nothing to someone who owns no deals (the CEO): the tile shows only when there are deals
    can("sales") && tiles.deals > 0 && {
      n: tiles.stale_deals, of: tiles.deals, label: `Deals not updated in ${tiles.stale_deal_days} days`, to: "/sales",
    },
    { n: tiles.approvals, label: tiles.approvals === 1 ? "Approval waiting on you" : "Approvals waiting on you", to: "/approvals" },
    tiles.expense_approvals > 0 && { n: tiles.expense_approvals, label: "Expense claims to approve", to: "/approvals" },
  ].filter(Boolean);
  return (
    <ul className="mt-8 grid grid-cols-2 gap-x-8 gap-y-6 md:grid-cols-4">
      {list.map((t) => {
        const Wrap = ({ children, className = "" }) => (t.to
          ? <Link to={t.to} className={`group block rounded-xl transition active:scale-[0.98] ${className}`}>{children}</Link>
          : <div className={className}>{children}</div>);
        return (
          <li key={t.label} data-metric="">
            <Wrap>
              <span className="block text-[44px] font-bold leading-none tracking-tight tabular-nums text-white transition group-hover:text-jb-soft">
                {t.n}{t.of != null && <span className="text-[22px] font-semibold text-white/45"> of {t.of}</span>}
              </span>
            </Wrap>
            <p className="mt-2 flex items-start gap-1.5 text-[14px] leading-snug text-white/65">
              <span>{t.to ? <Link to={t.to} className="hover:text-white">{t.label}</Link> : t.label}</span>
              <InfoTip label={t.label} className="mt-[3px] shrink-0" />
            </p>
          </li>
        );
      })}
    </ul>
  );
}

function ClockCard({ lastTimeOut }) {
  const { state: clock, minutesIn } = useClock();
  const { user } = useAuth();
  if (!clock?.has_employee) return null;
  const inNow = clock.time_in && !clock.time_out;
  const geo = clock.geo;
  return (
    <section aria-label="Attendance" className="min-w-0 rounded-[20px] bg-ink-800 p-5">
      <h2 className="flex items-center gap-1 text-[17px] font-semibold text-white">Attendance <InfoTip label="Attendance" text="Clock in when you start work and clock out when you finish. Late means after the shift start plus the grace minutes." /></h2>
      <p className="mt-3 text-[34px] font-bold leading-none tracking-tight tabular-nums text-white" data-testid="home-clock-main">
        {inNow ? `Clocked in ${fmtMinutes(minutesIn)}` : clock.time_in ? hhmm(clock.time_out) : "Not clocked in"}
      </p>
      <p className="mt-2 text-[14px] text-white/65">
        {clock.status === "leave" ? "You are on leave today"
          : clock.time_out ? `Clocked out. In at ${hhmm(clock.time_in)}, ${fmtMinutes(minutesIn)} today`
            : clock.time_in ? `Since ${hhmm(clock.time_in)}` : lastTimeOut ? `Last clock-out ${fmtWeekday(lastTimeOut)} ${hhmm(lastTimeOut)}` : "Your first clock-in"}
      </p>
      {geo && (
        <PlaceButton geo={geo} who={user?.name} when={hhmm(clock.time_in)} className="mt-1" title="Where you clocked in"
          photoUrl={clock.photo ? presencePhotoUrl(user?.id) : null} />
      )}
      <p className="mt-2 text-[13px] text-white/55">Your location is saved with each clock-in. You, HR and management can see it; your colleagues cannot.</p>
      {/* clocking in or out is one card (the feed card) plus the top bar: this panel only shows status */}
      <Link to="/account/work/attendance" className="mt-4 inline-block text-[14px] font-semibold text-jb-soft hover:underline">Attendance log</Link>
    </section>
  );
}

const ITINERARY_SHOWN = 8;

function Itinerary({ items: rawItems, done: rawDone, onDone, canDone, plan }) {
  const [all, setAll] = useState(false);
  const { ticked, complete } = useTaskTicks(onDone);
  const items = rawItems.map((i) => (ticked.has(i.id) && i.type !== "visit" ? { ...i, done: true, waiting: true } : i));
  const done = rawDone + items.filter((i) => i.waiting).length;
  // open items first, so a long day still shows what is left to do
  const ordered = [...items.filter((i) => !i.done), ...items.filter((i) => i.done)];
  const shown = all ? ordered : ordered.slice(0, ITINERARY_SHOWN);
  return (
    <section data-tour="today" aria-label="Today" className="rounded-[20px] bg-ink-800 p-5">
      <h2 className="flex items-center gap-1 text-[17px] font-semibold text-white">Today <InfoTip label="Today" /> <span className="font-normal text-white/55">{items.length ? `${done} of ${items.length} done` : ""}</span>
        <Link to="/itinerary" className="ml-auto text-[14px] font-semibold text-jb-soft hover:underline">Itinerary</Link></h2>
      {/* P23 SOP step 1: the plan is reviewed and submitted before clocking in */}
      {items.length > 0 && plan && !plan.submitted_at && (
        <p className="mt-2 text-[13.5px] text-amber-300" data-testid="plan-not-submitted">Not submitted yet. <Link to="/itinerary" className="font-semibold underline underline-offset-2">Review and submit</Link></p>
      )}
      {!items.length && <p className="mt-3 text-[14px] text-white/60">Nothing planned yet. <Link to="/itinerary" className="font-semibold text-jb-soft hover:underline">Plan your day</Link></p>}
      <ul className="mt-3 grid gap-1">
        {shown.map((it) => (
          <li key={`${it.type}-${it.id}`} className="flex items-start gap-3 rounded-xl px-1 py-2">
            {/* P21 H2: the same Status Mark tick as the phone itinerary (ring, arc, check that draws in) */}
            <span className="mt-0.5">
              {tickable(it, canDone)
                ? <Box done={false} status={it.status} onClick={() => complete(it)} label={`Mark "${it.title}" done`} />
                : <Box done={it.done} status={it.status} />}
            </span>
            <Link to={it.link} className="min-w-0 flex-1">
              <span className={`block text-[15px] leading-snug ${it.done ? "text-white/50 line-through" : "text-white"}`}>{it.title}</span>
              <span className="text-[13px] text-white/55">{rowMeta(it, hhmm)}{it.waiting && <span className="text-amber-300"> · Waiting to send</span>}</span>
            </Link>
          </li>
        ))}
      </ul>
      {ordered.length > ITINERARY_SHOWN && (
        <button type="button" onClick={() => setAll((a) => !a)} className="mt-2 text-[14px] font-semibold text-white/65 hover:text-white">
          {all ? "Show less" : `Show all ${ordered.length}`}
        </button>
      )}
    </section>
  );
}

const SCOPES = [{ value: "all", label: "All posts" }, { value: "people", label: "People's posts" }, { value: "system", label: "System updates" },
  { value: "department", label: "My department" }, { value: "mine", label: "Mine and tagging me" }];
const scopeParams = (scope) => (scope === "all" ? {} : ["people", "system"].includes(scope) ? { group: scope } : { scope });
// the scope buttons and Find in feed (P22) together; undefined when nothing narrows the feed
const feedParams = (scope, find) => {
  const p = { ...scopeParams(scope), ...findParams(find) };
  return Object.keys(p).length ? p : undefined;
};
const FEED_EMPTY = "Nothing posted yet. Visits, clock-ins and deal updates show up here.";
const FIND_EMPTY = "No posts match. Change or clear the filters above.";

/** The feed filter as a Rubber Segment (P21 H2): pressed buttons in one row, the thumb stretches to the choice; the row
 *  scrolls sideways when the column is narrow. */
function FeedFilter({ value, onChange }) {
  return (
    <div className="-mx-1 overflow-x-auto px-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
      <RubberSegment pressed fit size="sm" aria-label="Show posts" items={SCOPES} value={value} onChange={onChange} className="w-max" />
    </div>
  );
}

export default function Home() {
  const { user, can } = useAuth();
  const live = useApi("/activity/home");
  const reload = live.reload;
  const clockVersion = useClock().version;  // a clock-in from the top bar refreshes the tiles and feed too
  useEffect(() => { if (clockVersion) { reload(); feed.current?.reload?.(); } }, [clockVersion]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (live.data && user?.id) remember(user.id, "home", live.data); }, [live.data, user?.id]);
  const data = live.data || (live.error && user?.id ? recall(user.id, "home") : null);
  const feed = useRef(null);
  usePullToRefresh(() => Promise.all([reload(), feed.current?.reload?.()]));  // P18A: pull down on a phone
  useLive(["approval", "resync"], reload);  // the Approvals tile follows the desk at once
  const [scope, setScope] = useState(() => localStorage.getItem("jb_home_scope") || "all");
  useEffect(() => { localStorage.setItem("jb_home_scope", scope); }, [scope]);
  const [find, setFind] = useState(EMPTY_FIND);  // P22 Find in feed
  const [findOpen, setFindOpen] = useState(false);
  const finding = findActive(find);
  const finder = { find, setFind, findOpen, setFindOpen, finding };
  const first = (user?.name || "").split(" ")[0];
  const phone = usePhone();
  const { data: tplData } = useApi("/activity/templates");
  const [preset, setPreset] = useState(null);
  const qa = useQuickActions({ templates: tplData?.items || [], recent: tplData?.recent || [], onTemplate: (key) => { setPreset({ key, n: Date.now() }); document.getElementById("composer-body")?.focus(); }, onChanged: reload });
  const shortcuts = useShortcuts(qa.open);
  if (phone) {
    return <PhoneHome ref={feed} user={user} data={data} reload={reload} can={can} scope={scope} setScope={setScope} params={feedParams(scope, find)} finder={finder} />;
  }
  return (
    <div className="mx-auto max-w-[1180px] pb-16">
      <h1 className="text-[34px] font-bold leading-tight tracking-tight text-white sm:text-[40px]">{greeting()}, {first}</h1>
      <p className="mt-1 text-[15px] text-white/60">
        {data ? `${dayName(data.date)}. ` : ""}Start here each day: clock in, work through today's list, and post what you did.{" "}
        <Link to="/help/home-feed" className="text-jb-soft underline underline-offset-2">How Home works</Link>
      </p>
      {data && <Tiles tiles={data.tiles} can={can} />}

      <div className="mt-10 grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-8">
        {/* the side column stays in view while the feed scrolls; taller than the screen, it scrolls on its own so nothing
            below Who's in is out of reach. Today's list comes before Who's in (the longer, lower-priority card). */}
        <aside className="grid min-w-0 content-start gap-4 lg:sticky lg:top-6 lg:order-2 lg:max-h-[calc(100dvh-3rem)] lg:self-start lg:overflow-y-auto lg:overscroll-contain lg:[scrollbar-width:thin]">
          {data && <ClockCard lastTimeOut={data.clock.last_time_out} />}
          {data && <Itinerary items={data.itinerary} done={data.itinerary_done} onDone={reload} canDone={can("comms", "edit")} plan={data.plan} />}
          {data && <WhosIn refreshKey={`${data.clock.time_in}|${data.clock.time_out}`} />}
        </aside>
        <div className="grid min-w-0 content-start gap-4 lg:order-1">
          <DayCards hasReason={!!data && (data.tiles.approvals > 0 || data.tiles.open_tasks > 0)} />
          <ClockFeedCard />
          <Composer user={user} presetTemplate={preset} onPosted={(p) => feed.current?.prepend(p)} />
          <div role="group" aria-label="Shortcuts" className="-mt-2 flex flex-wrap gap-1">
            {shortcuts.map((x) => (
              <button key={x.label} type="button" onClick={x.run}
                      className="rounded-full px-3.5 py-1.5 text-[14px] font-semibold text-jb-soft transition hover:bg-white/[0.06] active:scale-[0.97]">{x.label}</button>
            ))}
          </div>
          <BookmarkedTags />
          <div className="flex min-w-0 items-center gap-2">
            <div className="min-w-0 flex-1"><FeedFilter value={scope} onChange={setScope} /></div>
            <FindToggle open={findOpen} active={finding} onClick={() => setFindOpen((o) => !o)} />
          </div>
          {findOpen && <FeedFinder value={find} onChange={setFind} onClose={() => setFindOpen(false)} />}
          <Feed ref={feed} params={feedParams(scope, find)} empty={finding ? FIND_EMPTY : FEED_EMPTY} />
        </div>
      </div>
      {qa.ui}
    </div>
  );
}

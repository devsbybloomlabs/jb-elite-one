/**
 * Home (P11, Squadzip reference): the first screen for every role. Clock-in with location, today's itinerary, the
 * tiles staff know from Squadzip (unfinished tasks, deals not updated, approvals), then the composer and the feed.
 */
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Check, Circle } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/lib/auth";
import { api, errorText, presencePhotoUrl } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import Composer from "@/components/feed/Composer";
import Feed from "@/components/feed/Feed";
import PlaceButton from "@/components/PlaceButton";
import { fmtMinutes, useClock } from "@/lib/clock";
import WhosIn from "@/components/attendance/WhosIn";
import InfoTip from "@/components/ui/InfoTip";
import { recall, remember } from "@/lib/offline";
import PhoneHome from "@/pages/home/PhoneHome";
import DayCards from "@/pages/home/DayCards";
import ClockFeedCard from "@/components/attendance/ClockFeedCard";
import { useQuickActions } from "@/pages/home/QuickActions";
import { usePhone } from "@/components/feed/phone";
import { usePullToRefresh } from "@/lib/pullToRefresh";
import { useLive } from "@/lib/live";

const hhmm = (iso) => (iso ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(iso)) : "");
const dayName = (iso) => new Intl.DateTimeFormat("en-PH", { weekday: "long", day: "numeric", month: "long" }).format(new Date(`${iso}T00:00:00`));

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

function Tiles({ tiles, can }) {
  const list = [
    { n: tiles.open_tasks, label: tiles.open_tasks === 1 ? "Unfinished task" : "Unfinished tasks", to: can("comms") ? "/comms" : null },
    can("sales") && {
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
  const { state: clock, busy, begin, minutesIn } = useClock();
  const { user } = useAuth();
  if (!clock?.has_employee) return null;
  const inNow = clock.time_in && !clock.time_out;
  const geo = clock.geo;
  return (
    <section aria-label="Attendance" className="rounded-[20px] bg-ink-800 p-5">
      <h2 className="flex items-center gap-1 text-[17px] font-semibold text-white">Attendance <InfoTip label="Attendance" text="Clock in when you start work and clock out when you finish. Late means after the shift start plus the grace minutes." /></h2>
      <p className="mt-3 text-[34px] font-bold leading-none tracking-tight tabular-nums text-white" data-testid="home-clock-main">
        {inNow ? `Clocked in ${fmtMinutes(minutesIn)}` : clock.time_in ? hhmm(clock.time_out) : "Not clocked in"}
      </p>
      <p className="mt-2 text-[14px] text-white/65">
        {clock.status === "leave" ? "You are on leave today"
          : clock.time_out ? `Clocked out. In at ${hhmm(clock.time_in)}, ${fmtMinutes(minutesIn)} today`
            : clock.time_in ? `Since ${hhmm(clock.time_in)}` : lastTimeOut ? `Last clock-out ${new Date(lastTimeOut).toLocaleDateString("en-PH", { weekday: "short" })} ${hhmm(lastTimeOut)}` : "Your first clock-in"}
      </p>
      {geo && (
        <PlaceButton geo={geo} who={user?.name} when={hhmm(clock.time_in)} className="mt-1" title="Where you clocked in"
          photoUrl={clock.photo ? presencePhotoUrl(user?.id) : null} />
      )}
      <p className="mt-2 text-[13px] text-white/55">Your location is saved with each clock-in. You, HR and management can see it; your colleagues cannot.</p>
      <div className="mt-4 flex items-center gap-4">
        {!clock.time_in && clock.status !== "leave" && (
          <button type="button" disabled={busy} onClick={() => begin("in")} data-testid="home-clock-in"
                  className="flex-1 rounded-full bg-jb px-5 py-2.5 text-[15px] font-semibold text-black transition active:scale-[0.97] disabled:opacity-50">
            {busy ? "Working" : clock.photo_required ? "Clock in with photo" : "Clock in"}
          </button>
        )}
        {inNow && (
          <button type="button" disabled={busy} onClick={() => begin("out")} data-testid="home-clock-out"
                  className="flex-1 rounded-full bg-white/[0.08] px-5 py-2.5 text-[15px] font-semibold text-white transition hover:bg-white/[0.12] active:scale-[0.97] disabled:opacity-50">
            {busy ? "Working" : "Clock out"}
          </button>
        )}
        <Link to="/account/work/attendance" className="text-[14px] text-white/65 hover:text-white">Attendance log</Link>
      </div>
    </section>
  );
}

const ITINERARY_SHOWN = 8;

function Itinerary({ items, done, onDone, canDone }) {
  const [all, setAll] = useState(false);
  // open items first, so a long day still shows what is left to do
  const ordered = [...items.filter((i) => !i.done), ...items.filter((i) => i.done)];
  const shown = all ? ordered : ordered.slice(0, ITINERARY_SHOWN);
  const complete = async (it) => {
    try { await api.post(`/comms/tasks/${it.id}/done`); onDone(); } catch (e) { toast.error(errorText(e)); }
  };
  return (
    <section data-tour="today" aria-label="Today" className="rounded-[20px] bg-ink-800 p-5">
      <h2 className="text-[17px] font-semibold text-white">Today <InfoTip label="Today" /> <span className="font-normal text-white/55">{items.length ? `${done} of ${items.length} done` : ""}</span></h2>
      {!items.length && <p className="mt-3 text-[14px] text-white/60">No visits or tasks due today.</p>}
      <ul className="mt-3 grid gap-1">
        {shown.map((it) => (
          <li key={`${it.type}-${it.id}`} className="flex items-start gap-3 rounded-xl px-1 py-2">
            {it.type === "task" && !it.done && canDone ? (
              <button type="button" onClick={() => complete(it)} aria-label={`Mark "${it.title}" done`}
                      className="mt-0.5 text-white/45 transition hover:text-jb-soft active:scale-90"><Circle size={18} /></button>
            ) : it.done ? (
              <span className="mt-0.5 grid h-[18px] w-[18px] place-items-center rounded-full bg-jb text-black" aria-label="Done"><Check size={12} strokeWidth={3} /></span>
            ) : <Circle size={18} className="mt-0.5 text-white/30" aria-hidden />}
            <Link to={it.link} className="min-w-0 flex-1">
              <span className={`block text-[15px] leading-snug ${it.done ? "text-white/50 line-through" : "text-white"}`}>{it.title}</span>
              <span className="text-[13px] text-white/55">{it.type === "visit" ? "Visit" : "Task"}{it.at ? ` · ${hhmm(it.at)}` : ""}</span>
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
const feedParams = (scope) => (scope === "all" ? undefined : ["people", "system"].includes(scope) ? { group: scope } : { scope });

function FeedFilter({ value, onChange }) {
  return (
    <div role="group" aria-label="Show posts" className="flex flex-wrap gap-1">
      {SCOPES.map((s) => (
        <button key={s.value} type="button" aria-pressed={value === s.value} onClick={() => onChange(s.value)}
                className={`rounded-full px-3.5 py-1.5 text-[14px] font-semibold transition active:scale-[0.97] ${value === s.value ? "bg-white/[0.1] text-white" : "text-white/60 hover:text-white"}`}>
          {s.label}
        </button>
      ))}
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
  const first = (user?.name || "").split(" ")[0];
  const phone = usePhone();
  const { data: tplData } = useApi("/activity/templates");
  const [preset, setPreset] = useState(null);
  const qa = useQuickActions({ templates: tplData?.items || [], onTemplate: (key) => { setPreset({ key, n: Date.now() }); document.getElementById("composer-body")?.focus(); }, onChanged: reload });
  if (phone) {
    return <PhoneHome ref={feed} user={user} data={data} reload={reload} can={can} scope={scope} setScope={setScope} params={feedParams(scope)} />;
  }
  return (
    <div className="mx-auto max-w-[1180px] pb-16">
      <h1 className="text-[34px] font-bold leading-tight tracking-tight text-white sm:text-[40px]">{greeting()}, {first}</h1>
      <p className="mt-1 text-[15px] text-white/60">
        {data ? `${dayName(data.date)}. ` : ""}Start here each day: clock in, work through today's list, and post what you did.{" "}
        <Link to="/help/home-feed" className="text-jb-soft hover:underline">How Home works</Link>
      </p>
      {data && <Tiles tiles={data.tiles} can={can} />}

      <div className="mt-10 grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-8">
        <aside className="grid content-start gap-4 lg:sticky lg:top-6 lg:order-2 lg:self-start">
          {data && <ClockCard lastTimeOut={data.clock.last_time_out} />}
          {data && <WhosIn refreshKey={`${data.clock.time_in}|${data.clock.time_out}`} />}
          {data && <Itinerary items={data.itinerary} done={data.itinerary_done} onDone={reload} canDone={can("comms", "edit")} />}
        </aside>
        <div className="grid min-w-0 content-start gap-4 lg:order-1">
          <DayCards hasReason={!!data && (data.tiles.approvals > 0 || data.tiles.open_tasks > 0)} />
          <ClockFeedCard />
          <Composer user={user} presetTemplate={preset} onPosted={(p) => feed.current?.prepend(p)} />
          <div role="group" aria-label="Shortcuts" className="-mt-2 flex flex-wrap gap-1">
            {[can("comms") && ["Task", "task"], can("field") && ["Event", "event"], can("expenses") && ["Expenses", "expense"], ["Templates", "templates"]].filter(Boolean).map(([label, kind]) => (
              <button key={kind} type="button" onClick={() => qa.open(kind)}
                      className="rounded-full px-3.5 py-1.5 text-[14px] font-semibold text-jb-soft transition hover:bg-white/[0.06] active:scale-[0.97]">{label}</button>
            ))}
          </div>
          <FeedFilter value={scope} onChange={setScope} />
          <Feed ref={feed} params={feedParams(scope)} empty="Nothing posted yet. Visits, clock-ins and deal updates show up here." />
        </div>
      </div>
      {qa.ui}
    </div>
  );
}

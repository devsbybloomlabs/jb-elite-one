/**
 * Day check (P23, SOP JBE-ADM-008): did each person's day follow the company process? One row per person for a day:
 * itinerary submitted (and whether before clocking in), clock in and out with place and photo, stories and reports,
 * task and deal updates, and what was still open at clock-out. People with gaps come first. A row opens that person's
 * day in order. HR sees everyone; a sales, field or service manager sees their own department.
 */
import { useMemo, useState } from "react";
import { Download, MapPin } from "lucide-react";
import { attendancePhotoUrl } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Input, PageHeader } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { fmtTime } from "@/lib/format";
import { TeamTabs } from "@/pages/home/Team";

const time = fmtTime;
const todayIso = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const OPEN_WORDS = { itinerary: "itinerary", tasks: "tasks", stories: "story", reports: "report", deals: "pipeline" };

function csv(rows, date) {
  const head = ["Name", "Department", "Itinerary submitted", "Items", "Clock in", "Clock-in place", "Clock out", "Clock-out place",
    "Stories", "Reports", "Tasks updated", "Deals updated", "Gaps"];
  const esc = (v) => { const s = String(v ?? ""); const t = /^[=+\-@]/.test(s) ? `'${s}` : s; return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
  const lines = rows.map((r) => [r.name, r.department, time(r.itinerary.submitted_at), r.itinerary.items, time(r.clock_in?.at), r.clock_in?.place,
    time(r.clock_out?.at), r.clock_out?.place, r.stories, r.reports, r.tasks_updated, r.deals_updated, r.on_leave ? "On leave" : r.gaps.join("; ")].map(esc).join(","));
  const blob = new Blob([[head.join(","), ...lines].join("\n")], { type: "text/csv" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `day-check-${date}.csv`;
  a.click();
  URL.revokeObjectURL(a.href);
}

function Timeline({ who, date, onClose }) {
  const { data, error } = useApi(who ? `/itinerary/day-check/${who.user_id}` : null, { date });
  return (
    <AdaptiveSheet open={!!who} onOpenChange={(o) => !o && onClose()} title={who?.name || "Day"} description={`${who?.department || ""} · ${date}`}>
      {error && <Alert>{error}</Alert>}
      {!data && !error && <p className="text-white/60">Loading the day</p>}
      {data && !data.events.length && <p className="text-[14px] text-white/60">Nothing recorded that day.</p>}
      <ol className="grid gap-2 pb-4">
        {(data?.events || []).map((e, i) => (
          <li key={i} className="flex gap-3 rounded-xl bg-inset p-3">
            <span className="w-16 shrink-0 text-[13px] tabular-nums text-white/55">{time(e.at)}</span>
            <div className="min-w-0 flex-1 text-[14px] text-white/90">
              <p>{e.text}</p>
              {(e.customer || e.place) && <p className="text-[13px] text-white/55">{[e.customer, e.place].filter(Boolean).join(" · ")}</p>}
              {e.photo && e.attendance_id && <img src={attendancePhotoUrl(e.attendance_id, e.which)} alt={`${who?.name} at clock-${e.which}`} className="mt-2 h-24 rounded-lg object-cover" />}
            </div>
          </li>
        ))}
      </ol>
    </AdaptiveSheet>
  );
}

export default function DayCheck() {
  const [date, setDate] = useState(todayIso());
  const [onlyGaps, setOnlyGaps] = useState(false);
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(null);
  const { data, error, loading } = useApi("/itinerary/day-check", { date });
  const rows = useMemo(() => (data?.rows || []).filter((r) => (!onlyGaps || r.gaps.length)
    && (!q.trim() || `${r.name} ${r.department}`.toLowerCase().includes(q.trim().toLowerCase()))), [data, onlyGaps, q]);
  return (
    <div className="mx-auto max-w-[1180px] pb-16">
      <PageHeader title="Day check" info="day check"
        sub="Who followed the day as the company process asks: plan, clock in with a photo, post and file reports, update tasks and deals, clock out."
        actions={data && <Button variant="ghost" onClick={() => csv(rows, date)}><Download size={15} aria-hidden /> Export</Button>} />
      <TeamTabs active="day" />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Input label="Day" type="date" value={date} max={todayIso()} onChange={(e) => e.target.value && setDate(e.target.value)} className="w-44" />
        <Input label="Find a person" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Name or department" className="w-60" />
        <label className="flex min-h-11 items-center gap-2 text-[14px] text-white/80">
          <input type="checkbox" checked={onlyGaps} onChange={(e) => setOnlyGaps(e.target.checked)} className="h-5 w-5 accent-jb" /> Only people with gaps
        </label>
      </div>
      {error && <Alert>{error}</Alert>}
      {data && (
        <p className="mb-3 text-[15px] text-white/75" data-testid="day-check-counts">
          <span className="font-semibold text-white">{data.counts.followed}</span> of {data.counts.people} followed the process
          {data.counts.with_gaps ? <>, <span className="font-semibold text-amber-300">{data.counts.with_gaps}</span> with gaps</> : null}
          {data.scope === "department" ? " (your department)" : ""}.{data.work_day === false ? " Not a work day: only people who worked are checked." : ""}
        </p>
      )}
      {loading && !data && <p className="text-white/60">Loading</p>}
      <ul className="grid gap-2">
        {rows.map((r) => (
          <li key={r.user_id}>
            <button type="button" onClick={() => setOpen(r)} className="grid w-full gap-2 rounded-2xl bg-ink-800 p-4 text-left transition hover:bg-ink-700 md:grid-cols-[200px_1fr_1fr_160px]" data-testid="day-check-row">
              <span>
                <span className="block text-[15px] font-semibold text-white">{r.name}</span>
                <span className="text-[13px] text-white/55">{r.department || "-"}</span>
              </span>
              <span className="text-[13.5px] text-white/75">
                <span className="block">Plan: {r.itinerary.submitted_at ? `submitted ${time(r.itinerary.submitted_at)}, ${r.itinerary.items} item${r.itinerary.items === 1 ? "" : "s"}` : "not submitted"}{r.itinerary.open ? `, ${r.itinerary.open} open` : ""}</span>
                <span className="block">In: {r.clock_in ? <>{time(r.clock_in.at)}{r.clock_in.place && <><MapPin size={12} className="mx-1 inline" aria-hidden />{r.clock_in.place}</>}{r.clock_in.photo ? " · photo" : ""}</> : r.on_leave ? "on leave" : "not clocked in"}</span>
                <span className="block">Out: {r.clock_out ? <>{time(r.clock_out.at)}{r.clock_out.place && <><MapPin size={12} className="mx-1 inline" aria-hidden />{r.clock_out.place}</>}{r.clock_out.photo ? " · photo" : ""}{r.clock_out.open.length ? ` · open: ${r.clock_out.open.map((k) => OPEN_WORDS[k] || k).join(", ")}` : ""}</> : "-"}</span>
              </span>
              <span className="text-[13.5px] text-white/75">
                {r.stories} {r.stories === 1 ? "story" : "stories"} · {r.reports} report{r.reports === 1 ? "" : "s"}<br />
                {r.tasks_updated} task update{r.tasks_updated === 1 ? "" : "s"} · {r.deals_updated} deal update{r.deals_updated === 1 ? "" : "s"}
              </span>
              <span className="text-[13px]">
                {r.on_leave ? <span className="text-white/55">On leave</span>
                  : r.day_off ? <span className="text-white/55">Day off</span>
                  : r.gaps.length ? r.gaps.map((g) => <span key={g} className="block text-amber-300">{g}</span>)
                    : <span className="font-semibold text-jb-soft">Followed the process</span>}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {data && !rows.length && <p className="text-[14px] text-white/60">{onlyGaps ? "Nobody has gaps for this day." : "No people to show."}</p>}
      <Timeline who={open} date={date} onClose={() => setOpen(null)} />
    </div>
  );
}

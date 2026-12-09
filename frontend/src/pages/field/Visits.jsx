import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CalendarPlus, MapPin, Navigation } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi, useDebounced, usePagedApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Empty, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { CustomerPicker, FormDialog, Status, useAction } from "@/components/biz";
import AtSite from "./AtSite";


const localInput = (d) => {
  const off = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - off).toISOString().slice(0, 16);
};

/** `onCreated(visit)` replaces the default toast and `onDone` (Home shows its own toast with a link to the visit). */
export function PlanVisit({ open, onOpenChange, onDone, onCreated, startNow }) {
  const { can } = useAuth();
  const manager = can("field", "approve");
  const { data: reps } = useApi(open && manager ? "/field/visits/reps" : null);
  const fresh = () => ({ customer_code: "", planned_at: localInput(new Date()), purpose: "", rep_id: "" });
  const [f, setF] = useState(fresh);
  useEffect(() => { if (open) setF(fresh()); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps -- a new visit starts blank, with the time now
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    if (!f.customer_code) { await run("v", () => Promise.reject(new Error("Choose a customer first."))); return; }
    const r = await run("save", () => api.post("/field/visits", {
      customer_code: f.customer_code, purpose: f.purpose || null, rep_id: f.rep_id || null,
      planned_at: startNow ? new Date().toISOString() : new Date(f.planned_at).toISOString(), walk_in: !!startNow,
    }), onCreated ? undefined : startNow ? "Visit started" : "Visit planned");
    if (r) { onOpenChange(false); (onCreated || onDone)(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} busy={busy === "save"} onSubmit={submit}
      title={startNow ? "Start a visit now" : "Plan a visit"} submitLabel={startNow ? "Start" : "Plan visit"}
      description={startNow ? "For a walk-in visit. You check in with a photo on the next screen." : "Schedule a customer visit."}>
      <CustomerPicker value={f.customer_code} onChange={(c) => setF((x) => ({ ...x, customer_code: c.code }))} placeholder="Search customer name or code" />
      {!startNow && <Input label="When" type="datetime-local" required value={f.planned_at} onChange={set("planned_at")} />}
      <Input label="Purpose" value={f.purpose} onChange={set("purpose")} placeholder="e.g. Change kit trial follow-up" />
      {manager && !startNow && (
        <Select label="Rep (optional)" value={f.rep_id} onChange={set("rep_id")} placeholder="Me"
          options={(reps?.items || []).map((u) => ({ value: u.id, label: u.name }))} />
      )}
    </FormDialog>
  );
}

function TodayCards({ items, onOpen }) {
  if (!items.length) return <Empty>No visits planned for today.</Empty>;
  // SALES-19: by planned time, and a planned visit whose time has passed says so
  const sorted = [...items].sort((a, b) => String(a.planned_at).localeCompare(String(b.planned_at)));
  const now = Date.now();
  return (
    <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {sorted.map((v) => (
        <li key={v.id}>
          <button type="button" onClick={() => onOpen(v)}
            className="card flex w-full flex-col gap-2 p-4 text-left transition hover:bg-white/[0.04]">
            <div className="flex items-start justify-between gap-2">
              <p className="font-semibold leading-snug">{v.customer_name}</p>
              <Status value={v.status} />
            </div>
            <p className="text-xs text-white/50">{fmtDateTime(v.planned_at)} · {v.rep.name}
              {v.status === "planned" && new Date(v.planned_at).getTime() < now && <span className="ml-1.5 font-semibold text-amber-300">Overdue</span>}</p>
            {v.purpose && <p className="text-sm text-white/70">{v.purpose}</p>}
            <div className="flex items-center gap-2 text-xs text-jb-soft">
              {v.status === "planned" ? <><MapPin size={14} /> Tap to check in</> : <AtSite checkin={v.checkin} />}
            </div>
          </button>
        </li>
      ))}
    </ul>
  );
}

const STATUSES = ["planned", "checked_in", "completed", "cancelled"];
const STATUS_WORDS = { planned: "Planned", checked_in: "Checked in", completed: "Completed", cancelled: "Cancelled" };

export default function Visits() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [dialog, setDialog] = useState(null);
  const [sp, setSp] = useSearchParams();
  // ?new=1 (phone Home "Event") opens the plan-a-visit dialog straight away
  useEffect(() => {
    if (sp.get("new") !== "1") return;
    if (can("field", "create")) setDialog("plan");
    setTimeout(() => setSp((cur) => { const n = new URLSearchParams(cur); n.delete("new"); return n; }, { replace: true }), 0);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const dq = useDebounced(q);
  const { data, error, loading, pager } = usePagedApi("/field/visits", { status: status || undefined, q: dq || undefined });
  const today = new Date().toDateString();
  const soon = (data?.items || []).filter((v) => v.status !== "cancelled" &&
    (new Date(v.planned_at).toDateString() === today || v.status === "checked_in"));
  const open = (v) => nav(`/field/visits/${v.id}`);
  return (
    <>
      <PageHeader title="Customer visits" sub="GPS check-in, meeting minutes and follow-ups."
        actions={can("field", "create") && <>
          <Button variant="ghost" onClick={() => setDialog("plan")}><CalendarPlus size={15} /> Plan visit</Button>
          <Button onClick={() => setDialog("now")}><Navigation size={15} /> Start visit now</Button>
        </>} />
      <Alert>{error}</Alert>
      <section aria-label="Today" className="mb-6">
        <h2 className="mb-3 text-sm font-semibold text-white/70">Today and in progress</h2>
        {data && <TodayCards items={soon} onOpen={open} />}
      </section>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <Input aria-label="Search visits" placeholder="Search customer, rep or number" className="w-full sm:w-72"
          value={q} onChange={(e) => setQ(e.target.value)} />
        <div className="flex flex-wrap gap-1" role="group" aria-label="Filter by status">
          {["", ...STATUSES].map((s) => (
            <Button key={s || "all"} variant={status === s ? "primary" : "ghost"} onClick={() => setStatus(s)}>
              {s ? STATUS_WORDS[s] : "All"}
            </Button>
          ))}
        </div>
      </div>
      <DataTable rows={data?.items} pager={pager} loading={loading} error={null} exportDataset="visits" onRowClick={open}
        empty="No visits yet."
        columns={[
          { key: "number", label: "No." },
          { key: "customer_name", label: "Customer" },
          { key: "rep", label: "Rep", render: (v) => v.rep.name },
          { key: "planned_at", label: "Planned", render: (v) => fmtDateTime(v.planned_at) },
          { key: "status", label: "Status", render: (v) => <Status value={v.status} /> },
          { key: "site", label: "Check-in", render: (v) => <AtSite checkin={v.checkin} /> },
          { key: "minutes_status", label: "Minutes", render: (v) => v.minutes_status !== "none" ? <Status value={v.minutes_status} /> : "-" },
        ]} />
      <PlanVisit open={!!dialog} startNow={dialog === "now"} onOpenChange={(o) => !o && setDialog(null)} onDone={open} />
    </>
  );
}

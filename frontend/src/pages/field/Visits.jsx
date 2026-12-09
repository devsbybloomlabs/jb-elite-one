import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { CalendarPlus, MapPin, Navigation } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi, useDebounced, usePagedApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Empty, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, useAction } from "@/components/biz";
import AtSite from "./AtSite";


const localInput = (d) => {
  const off = d.getTimezoneOffset() * 60000;
  return new Date(d.getTime() - off).toISOString().slice(0, 16);
};

function PlanVisit({ open, onOpenChange, onDone, startNow }) {
  const { can } = useAuth();
  const manager = can("field", "approve");
  const [q, setQ] = useState("");
  // searched server-side: a fixed first page hides customers further down the alphabet
  const dq = useDebounced(q);
  const { data: customers } = useApi(open ? "/customers" : null, { q: dq || undefined, limit: 100 });
  const { data: reps } = useApi(open && manager ? "/field/visits/reps" : null);
  const [f, setF] = useState({ customer_code: "", planned_at: localInput(new Date()), purpose: "", rep_id: "" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    if (!f.customer_code) { await run("v", () => Promise.reject(new Error("Choose a customer first."))); return; }
    const r = await run("save", () => api.post("/field/visits", {
      customer_code: f.customer_code, purpose: f.purpose || null, rep_id: f.rep_id || null,
      planned_at: startNow ? new Date().toISOString() : new Date(f.planned_at).toISOString(),
    }), startNow ? "Visit started" : "Visit planned");
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} busy={busy === "save"} onSubmit={submit}
      title={startNow ? "Start a visit now" : "Plan a visit"} submitLabel={startNow ? "Start" : "Plan visit"}
      description={startNow ? "For a walk-in visit. You check in with a photo on the next screen." : "Schedule a customer visit."}>
      <Input label="Search by name or code" value={q} onChange={(e) => { setQ(e.target.value); setF((x) => ({ ...x, customer_code: "" })); }} placeholder="e.g. Pacific or CUS-0001" />
      <Select label="Customer" value={f.customer_code} onChange={set("customer_code")} placeholder="Choose a customer"
        options={(customers?.items || []).map((c) => ({ value: c.code, label: `${c.name} (${c.code})` }))} />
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
  return (
    <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
      {items.map((v) => (
        <li key={v.id}>
          <button type="button" onClick={() => onOpen(v)}
            className="card flex w-full flex-col gap-2 p-4 text-left transition hover:bg-white/[0.04]">
            <div className="flex items-start justify-between gap-2">
              <p className="font-semibold leading-snug">{v.customer_name}</p>
              <Status value={v.status} />
            </div>
            <p className="text-xs text-white/50">{fmtDateTime(v.planned_at)} · {v.rep.name}</p>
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
    setSp((cur) => { const n = new URLSearchParams(cur); n.delete("new"); return n; }, { replace: true });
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
              {s ? s.replace("_", " ") : "All"}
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

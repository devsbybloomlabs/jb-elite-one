import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Stethoscope, Upload } from "lucide-react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { fmtCalendar, fmtDateTime } from "@/lib/format";
import { Alert, Badge, Button, Empty, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Card, KeyVals, useAction } from "@/components/biz";
import { fmtDay, listOf, num } from "./common";
import { Risk } from "./Machines";
import { CHART_RESIZE_MS } from "@/lib/motion";
import NativeSelect from "@/components/ui/NativeSelect";
import FileDrop from "@/components/ui/motion/FileDrop";
import { reducedMotion } from "@/lib/effects";
import { SkeletonRows } from "@/components/ui/Skeleton";
import ChartTip from "@/components/ui/ChartTip";
import { useChartColors } from "@/lib/theme";

const axis = (cc) => ({ stroke: cc.axis, fontSize: 11, tickLine: false, axisLine: false });
const DAYS = [{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }];

/** MAI-01 / INT-08: upload a machine export (USB stick or equipment interface). */
function UploadCard({ serial, detail, onDone }) {
  const { can } = useAuth();
  const [file, setFile] = useState(null);
  const [source, setSource] = useState("usb");
  const [run, busy] = useAction();
  const supported = detail.parser_supported;
  const submit = async (e) => {
    e.preventDefault();
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    fd.append("source", source);
    const r = await run("up", () => api.post(`/service/machines/${encodeURIComponent(serial)}/data`, fd),
      (res) => `Read ${res.data.rows} rows (${res.data.new_rows} new)`);
    if (r) { setFile(null); e.target.reset(); onDone(); }
  };
  return (
    <Card title="Machine data">
      {!supported && (
        <Alert kind="info">No data parser for {detail.machine.model}. Supported models: {detail.supported_models.join(", ")}.</Alert>
      )}
      {can("service", "create") && (
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <FileDrop label="Export file (CSV)" accept=".csv,.txt,.log,text/csv" file={file} onFile={setFile}
            hint="Drop the machine's export here, or choose it" className="basis-[220px] flex-1" />
          <Select label="Source" className="w-48" value={source} onChange={(e) => setSource(e.target.value)}
            options={[{ value: "usb", label: "USB stick" }, { value: "interface", label: "Equipment interface" }]} />
          <Button type="submit" busy={busy === "up"} disabled={!file}><Upload size={15} /> Upload data</Button>
        </form>
      )}
      <p className="mt-2 text-xs text-white/50">
        Parser: {detail.model_key || "unknown model"}. Column layouts are placeholders until JB Elite shares real exports.
      </p>
      {detail.uploads.length > 0 && (
        <ul className="mt-3 space-y-1 text-xs text-white/70" aria-label="Uploads">
          {detail.uploads.slice(0, 5).map((u) => (
            <li key={u.id}>{fmtDateTime(u.at)}: {u.file?.name} · {u.rows} rows ({u.new_rows} new) · {u.source === "usb" ? "USB" : "interface"} · {u.uploaded_by?.name}</li>
          ))}
        </ul>
      )}
    </Card>
  );
}

/** MAI-02: PPJ trend, jam rate, top alarms and recurring failures. */
function AnalysisCard({ serial }) {
  const cc = useChartColors();
  const AXIS = axis(cc);
  const [days, setDays] = useState("30");
  const { data: a, error } = useApi(`/service/machines/${encodeURIComponent(serial)}/analysis`, { days });
  return (
    <Card title="Fault analysis" actions={<Select aria-label="Window" className="w-40" value={days} onChange={(e) => setDays(e.target.value)} options={DAYS} />}>
      <Alert>{error}</Alert>
      {a && !a.has_data && <Empty>No machine data yet. Upload an export to see PPJ, jams and alarms.</Empty>}
      {a?.has_data && (
        <>
          <KeyVals items={[
            ["PPJ (parts per jam)", num(a.ppj, 0)],
            ["PPJ change", a.ppj_drop_pct == null ? "-" : `${a.ppj_drop_pct > 0 ? "down" : "up"} ${num(Math.abs(a.ppj_drop_pct))}%`],
            ["Jams per 10k units", num(a.jam_rate_per_10k, 2)],
            ["Units tested", a.units.toLocaleString()],
            ["Max temperature", a.temp_max == null ? "-" : `${a.temp_max} C`],
            ["Trend", a.deteriorating ? <Badge tone="red">Deteriorating</Badge> : <Badge tone="green">Stable</Badge>],
          ]} />
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <figure>
              <figcaption className="mb-1 text-xs text-white/60">PPJ per day (limit {a.thresholds.ppj_min})</figcaption>
              <div className="h-48">
                <div className="h-full w-full overflow-x-clip"><ResponsiveContainer width="100%" height="100%" debounce={CHART_RESIZE_MS}>
                  <LineChart data={a.daily}>
                    <CartesianGrid stroke={cc.grid} vertical={false} />
                    <XAxis dataKey="date" tickFormatter={(d) => d.slice(5)} {...AXIS} />
                    <YAxis width={44} {...AXIS} />
                    <Tooltip content={<ChartTip title={(p, l) => fmtCalendar(l)} />} cursor={{ stroke: cc.axis }} />
                    <ReferenceLine y={a.thresholds.ppj_min} stroke={cc.danger} strokeDasharray="4 4" />
                    <Line isAnimationActive={!reducedMotion()} type="monotone" dataKey="ppj" name="PPJ" stroke={cc.accent} strokeWidth={2} dot={false} />
                  </LineChart>
                </ResponsiveContainer></div>
              </div>
            </figure>
            <figure>
              <figcaption className="mb-1 text-xs text-white/60">Jams per 10k units per day</figcaption>
              <div className="h-48">
                <div className="h-full w-full overflow-x-clip"><ResponsiveContainer width="100%" height="100%" debounce={CHART_RESIZE_MS}>
                  <BarChart data={a.daily}>
                    <CartesianGrid stroke={cc.grid} vertical={false} />
                    <XAxis dataKey="date" tickFormatter={(d) => d.slice(5)} {...AXIS} />
                    <YAxis width={36} {...AXIS} />
                    <Tooltip content={<ChartTip title={(p, l) => fmtCalendar(l)} />} cursor={{ stroke: cc.axis }} />
                    <Bar isAnimationActive={!reducedMotion()} dataKey="jam_rate_per_10k" name="Jams per 10k" fill={cc.accent} fillOpacity={0.6} radius={[3, 3, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer></div>
              </div>
            </figure>
          </div>
          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <div>
              <h3 className="mb-2 text-sm font-semibold">Top alarms</h3>
              {a.top_alarms.length === 0 ? <p className="text-sm text-white/50">No alarms in this window.</p> : (
                <ul className="space-y-1 text-sm">
                  {a.top_alarms.map((x) => (
                    <li key={x.code} className="flex justify-between gap-2"><span><span className="font-mono text-xs">{x.code}</span> {x.meaning}</span><span className="tabular-nums text-white/70">{x.count}</span></li>
                  ))}
                </ul>
              )}
            </div>
            <div>
              <h3 className="mb-2 text-sm font-semibold">Recurring failures</h3>
              {a.recurring.length === 0 && a.repeat_tickets.length === 0 && <p className="text-sm text-white/50">None found.</p>}
              <ul className="space-y-2 text-sm">
                {a.recurring.map((x) => (
                  <li key={x.code}><Badge tone="amber">{x.code} x{x.count}</Badge> <span className="text-white/80">{x.meaning}: {x.cause}</span></li>
                ))}
                {a.repeat_tickets.length > 0 && (
                  <li>
                    <span className="text-white/80">{a.repeat_tickets.length} tickets on this machine in 90 days: </span>
                    {a.repeat_tickets.slice(0, 5).map((t, i) => (
                      <span key={t.id}>{i > 0 && ", "}<Link className="text-jb-soft hover:underline" to={`/service/tickets/${t.id}`}>{t.number}</Link></span>
                    ))}
                  </li>
                )}
              </ul>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}

/** MAI-03 / MAI-06: AI diagnosis with remote fix steps and whether a site visit is needed. */
function DiagnosisCard({ serial, last, onDone }) {
  const { can } = useAuth();
  const [ticketId, setTicketId] = useState("");
  const [result, setResult] = useState(null);
  const [run, busy] = useAction();
  const { data: tickets } = useApi("/service/tickets", { serial_no: serial, open: true, limit: 50 });
  const d = result || last;
  const go = async () => {
    const r = await run("dx", () => api.post(`/service/machines/${encodeURIComponent(serial)}/diagnosis`, { ticket_id: ticketId || null }),
      (res) => (res.data.ticket_id ? "Diagnosis ready and saved on the ticket" : "Diagnosis ready"));
    if (r) { setResult(r.data); onDone?.(); }
  };
  const open = listOf(tickets);
  return (
    <div role="region" aria-label="Remote diagnosis">
    <Card title="Remote diagnosis" className="h-full" actions={can("service", "edit") && (
      <div className="flex min-w-0 max-w-full flex-wrap items-end gap-2">
        <label className="min-w-0 max-w-full text-xs text-white/60">
          <span className="sr-only">Attach to ticket</span>
          <NativeSelect aria-label="Attach to ticket" wrapClassName="w-52 sm:w-64" value={ticketId} onChange={(e) => setTicketId(e.target.value)}>
            <option value="">No ticket</option>
            {open.map((t) => <option key={t.id} value={t.id}>{t.number}: {t.subject}</option>)}
          </NativeSelect>
        </label>
        <Button busy={busy === "dx"} onClick={go}><Stethoscope size={15} /> Run diagnosis</Button>
      </div>
    )}>
      {!d && <p className="text-sm text-white/55">Run a diagnosis to get likely root causes, signs of wear and fix steps an engineer can talk the customer through.</p>}
      {d && (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            {d.onsite_needed ? <Badge tone="amber">Site visit needed</Badge> : <Badge tone="green">Remote fix likely, no visit needed</Badge>}
            {d.outcome === "review" && <Badge tone="amber">Sent to a service manager for review</Badge>}
            <span className="text-xs text-white/55">{fmtDateTime(d.at)} by {d.by?.name}{d.confidence != null ? ` · confidence ${Math.round(d.confidence * 100)}%` : ""}</span>
          </div>
          <div>
            <h3 className="mb-1 font-semibold">Likely root causes</h3>
            {d.root_causes.length === 0 ? <p className="text-white/55">No fault pattern in the data.</p> : (
              <ol className="list-decimal space-y-1.5 pl-5">
                {d.root_causes.map((c, i) => (
                  <li key={i}><span className="text-white">{c.cause}</span> <span className="text-white/55">({Math.round((c.confidence || 0) * 100)}%)</span>
                    <span className="block text-xs text-white/60">{c.evidence}</span></li>
                ))}
              </ol>
            )}
          </div>
          {d.deterioration.length > 0 && (
            <div>
              <h3 className="mb-1 font-semibold">Signs of deterioration</h3>
              <ul className="list-disc space-y-1 pl-5 text-white/80">{d.deterioration.map((x, i) => <li key={i}>{x}</li>)}</ul>
            </div>
          )}
          {d.remote_fix_steps.length > 0 && (
            <div>
              <h3 className="mb-1 font-semibold">{d.onsite_needed ? "Remote steps to try before the visit" : "Remote fix steps"}</h3>
              <ol className="list-decimal space-y-1 pl-5 text-white/80">{d.remote_fix_steps.map((x, i) => <li key={i}>{x}</li>)}</ol>
            </div>
          )}
          {d.sources?.length > 0 && (
            <div>
              <h3 className="mb-1 font-semibold">Based on</h3>
              <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
                {d.sources.map((s) => <li key={`${s.type}-${s.id}`} className="min-w-0 max-w-full [overflow-wrap:anywhere]"><Link className="text-jb-soft hover:underline" to={s.link}>{s.label}</Link></li>)}
              </ul>
            </div>
          )}
        </div>
      )}
    </Card>
    </div>
  );
}

/** MAI-04: wear part lifecycle. */
function PredictionCard({ serial }) {
  const { data, error, loading } = useApi(`/service/machines/${encodeURIComponent(serial)}/prediction`);
  const tone = { high: "red", medium: "amber", low: "green" };
  return (
    <section aria-label="Parts lifecycle" className="mt-4">
      <h2 className="card-title mb-2">Parts lifecycle and failure prediction</h2>
      <DataTable rows={data?.parts} loading={loading} error={error} rowKey="sku" empty="No wear parts tracked."
        columns={[
          { key: "sku", label: "Part", className: "min-w-[150px]", render: (p) => (<><span className="font-mono text-xs text-white">{p.sku}</span><span className="block text-xs text-white/55">{p.description}</span></>) },
          { key: "last_replaced", label: "Last replaced", render: (p) => <span className="whitespace-nowrap">{fmtDay(p.last_replaced)}{p.basis === "install" ? " (install)" : ""}</span> },
          { key: "expected_life_days", label: "Expected life", render: (p) => (
            <span className="whitespace-nowrap">{p.expected_life_days} days<span className="block text-xs text-white/55">{p.method === "blended" ? `expected ${p.rule_life_days}, seen ${p.observed_life_days}` : `expected life (${p.replacements} replacement${p.replacements === 1 ? "" : "s"} seen)`}</span></span>
          ) },
          { key: "predicted_due", label: "Predicted due", render: (p) => <span className="whitespace-nowrap">{fmtDay(p.predicted_due)}<span className="block text-xs text-white/55">{p.days_left < 0 ? `${-p.days_left} days overdue` : `in ${p.days_left} days`}</span></span> },
          { key: "risk", label: "Risk", render: (p) => (<><Badge tone={tone[p.risk]}>{p.risk}</Badge>{p.signal && <span className="block text-xs text-amber-300">{p.signal}</span>}</>) },
        ]} />
    </section>
  );
}

const REC_GROUPS = [["spares", "Spare parts"], ["pm", "Preventive maintenance"], ["corrective", "Corrective actions"], ["contract", "Service contract"], ["upgrade", "Upgrade"]];

/** MAI-05: what to offer or do next. */
function RecommendationsCard({ serial }) {
  const { data, error } = useApi(`/service/machines/${encodeURIComponent(serial)}/recommendations`);
  return (
    <Card title="Recommendations">
      <Alert>{error}</Alert>
      {data && data.count === 0 && <p className="text-sm text-white/55">Nothing to recommend right now.</p>}
      {data && (
        <div className="grid gap-4 sm:grid-cols-2">
          {REC_GROUPS.filter(([k]) => data[k]?.length).map(([k, title]) => (
            <div key={k}>
              <h3 className="mb-1.5 text-sm font-semibold">{title}</h3>
              <ul className="space-y-2 text-sm">
                {data[k].map((r, i) => (
                  <li key={i}>
                    {r.link ? <Link className="text-jb-soft hover:underline" to={r.link}>{r.title}</Link> : r.title}
                    {r.onsite && <span className="ml-2 inline-block"><Badge tone="amber">on site</Badge></span>}
                    <span className="block text-xs text-white/60">{r.reason}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

export default function MachineDetail() {
  const { serial } = useParams();
  const { data, error, reload } = useApi(`/service/machines/${encodeURIComponent(serial)}`);
  const [version, setVersion] = useState(0);
  const refresh = () => { reload(); setVersion((v) => v + 1); };
  if (error) return <><Link to="/service/machines" className="mb-3 inline-flex items-center gap-1 text-sm text-jb-soft"><ArrowLeft size={14} /> Machines</Link><Alert>{error}</Alert></>;
  if (!data) return <SkeletonRows rows={5} label="Loading machine" />;
  const m = data.machine;
  return (
    <>
      <Link to="/service/machines" className="mb-3 inline-flex items-center gap-1 text-sm text-jb-soft hover:underline"><ArrowLeft size={14} /> Machines</Link>
      <PageHeader title={`${m.serial_no} · ${(m.model || "").replace("Test handler ", "")}`} sub={`${m.customer_name || m.customer_code}${m.site ? ` · ${m.site}` : ""}`}
        actions={<Link className="text-sm text-jb-soft hover:underline" to={`/service/tickets?serial=${encodeURIComponent(m.serial_no)}`}>Tickets for this machine</Link>} />
      <Card className="mb-4">
        <div className="mb-3 flex flex-wrap items-center gap-2">
          <Risk value={data.health.risk} />
          <span className="text-sm text-white/80">{data.health.reason}</span>
        </div>
        {data.health.reasons.length > 1 && <ul className="mb-3 list-disc pl-5 text-xs text-white/65">{data.health.reasons.slice(1).map((r) => <li key={r}>{r}</li>)}</ul>}
        <KeyVals items={[
          ["Installed", fmtDay(m.install_date)], ["Warranty ends", fmtDay(m.warranty_end)], ["Replacement date", fmtDay(m.replacement_date)],
          ["Contract", data.contract ? <span>{data.contract.number || "Active"} to {fmtDay(data.contract.end)}</span> : "None"],
          ["Next PM", data.pm?.next_due ? fmtDay(data.pm.next_due) : "Not scheduled"],
          ["Latest PPJ", num(data.latest?.ppj, 0)],
          ["Last reading", data.latest?.at ? fmtDateTime(data.latest.at) : "-"],
          ["Alarms in last reading", data.latest?.alarms?.length ? data.latest.alarms.join(", ") : "None"],
        ]} />
      </Card>
      <div className="grid gap-4 xl:grid-cols-2 [&>*]:min-w-0">
        <UploadCard serial={serial} detail={data} onDone={refresh} />
        <DiagnosisCard key={`dx-${version}`} serial={serial} last={data.last_diagnosis} onDone={reload} />
      </div>
      <div className="mt-4"><AnalysisCard key={`an-${version}`} serial={serial} /></div>
      <PredictionCard key={`pr-${version}`} serial={serial} />
      <div className="mt-4"><RecommendationsCard key={`rc-${version}`} serial={serial} /></div>
    </>
  );
}

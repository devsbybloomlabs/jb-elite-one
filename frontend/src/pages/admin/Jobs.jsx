import { useState } from "react";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, withoutFeatureIds } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { label } from "@/components/biz";

// "minute */5" -> "every 5 minutes"; "hour 1, minute 45" -> "daily at 1:45 AM"
const clock = (h, m) => {
  const hh = Number(h), mm = String(m ?? 0).padStart(2, "0");
  return `${((hh + 11) % 12) + 1}:${mm} ${hh < 12 ? "AM" : "PM"}`;
};
const cron = (t) => {
  const { hour, minute } = t;
  if (hour === undefined) {
    const m = String(minute ?? "*");
    if (m === "*") return "every minute";
    if (m.startsWith("*/")) return `every ${m.slice(2)} minutes`;
    return `hourly at :${m.padStart(2, "0")}`;
  }
  const hours = String(hour).split(",");
  return `daily at ${hours.map((h) => clock(h, minute)).join(" and ")}`;
};
// drop feature and phase codes ("(CMI-05, INT-09)", "(P7)"): they belong to the build, not to the people running it
const plain = (d) => withoutFeatureIds(d).replace(/\s*\(P\d+[A-Z]?\)\s*$/, "");

export default function Jobs() {
  const { data, loading, error, reload } = useApi("/admin/jobs");
  const [err, setErr] = useState("");
  const [running, setRunning] = useState(null);
  const run = async (name) => {
    setRunning(name);
    try { await api.post(`/admin/jobs/${name}/run`); reload(); } catch (e) { setErr(errorText(e)); } finally { setRunning(null); }
  };
  return (
    <div className="space-y-3">
      <Alert>{err}</Alert>
      <DataTable loading={loading} error={error} rows={data?.items} rowKey="name"
        columns={[
          { key: "description", label: "Job", render: (j) => <p className="font-medium text-white" title={j.name}>{plain(j.description)}</p> },
          { key: "trigger", label: "Schedule", render: (j) => <span className="text-xs">{cron(j.trigger)}</span> },
          { key: "last", label: "Last run", render: (j) => j.last_run ? <><Badge tone={j.last_run.status === "ok" ? "green" : "red"}>{j.last_run.status === "ok" ? "Done" : label(j.last_run.status)}</Badge> <span className="text-xs">{fmtDateTime(j.last_run.started_at)}</span></> : "Never" },
          { key: "run", label: "", render: (j) => <Button variant="ghost" busy={running === j.name} onClick={() => run(j.name)}>Run now</Button> },
        ]} />
    </div>
  );
}

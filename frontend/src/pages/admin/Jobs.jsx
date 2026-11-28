import { useState } from "react";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

const cron = (t) => Object.entries(t).map(([k, v]) => `${k} ${v}`).join(", ");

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
          { key: "description", label: "Job", render: (j) => <><p className="font-medium text-white">{j.description}</p><p className="font-mono text-xs text-white/40">{j.name}</p></> },
          { key: "trigger", label: "Schedule", render: (j) => <span className="text-xs">{cron(j.trigger)}</span> },
          { key: "last", label: "Last run", render: (j) => j.last_run ? <><Badge tone={j.last_run.status === "ok" ? "green" : "red"}>{j.last_run.status}</Badge> <span className="text-xs">{fmtDateTime(j.last_run.started_at)}</span></> : "never" },
          { key: "run", label: "", render: (j) => <Button variant="ghost" busy={running === j.name} onClick={() => run(j.name)}>Run now</Button> },
        ]} />
    </div>
  );
}

import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, useAction } from "@/components/biz";
import { CompanySelect } from "./common";

export default function Assets() {
  const { can } = useAuth();
  const [company, setCompany] = useState("");
  const [status, setStatus] = useState("all");
  const [reqStatus, setReqStatus] = useState("all");
  const assets = useApi("/hr/assets", { company_id: company || undefined, status });
  const reqs = useApi("/hr/admin-requests", { status: reqStatus });
  const emps = useApi("/hr/employees", { company_id: company || undefined });
  const [run, busy] = useAction();
  const [dlg, setDlg] = useState(null);
  const edit = can("hr", "edit");
  const save = async () => {
    const calls = {
      add: () => api.post("/hr/assets", { company_id: dlg.company_id, name: dlg.name, category: dlg.category, serial_no: dlg.serial_no || null }),
      assign: () => api.post(`/hr/assets/${dlg.a.id}/assign`, { employee_id: dlg.employee_id }),
      return: () => api.post(`/hr/assets/${dlg.a.id}/return`, { condition: dlg.condition || "good", note: dlg.note || null }),
      done: () => api.post(`/hr/admin-requests/${dlg.r.id}/done`, { note: dlg.note || null }),
    };
    if (await run("s", calls[dlg.kind], "Saved")) { setDlg(null); assets.reload(); reqs.reload(); }
  };
  return (
    <>
      <PageHeader title="Assets and admin requests" sub="Company equipment and who holds it; administrative requests filed from self-service."
        actions={can("hr", "create") && <Button onClick={() => setDlg({ kind: "add", company_id: company || "JBE-PH", category: "laptop" })}>Register asset</Button>} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CompanySelect all value={company} onChange={setCompany} />
        <Select label="Assets" className="w-44" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "all", label: "All" }, "available", "assigned", "repair", "retired"]} />
      </div>
      <DataTable rows={assets.data?.items} loading={assets.loading} error={assets.error} exportDataset="company_assets" empty="No assets."
        columns={[
          { key: "tag", label: "Tag", className: "whitespace-nowrap", render: (a) => <><span className="text-white">{a.tag}</span><span className="block text-xs text-white/45">{a.serial_no}</span></> },
          { key: "name", label: "Asset", render: (a) => <>{a.name}<span className="block text-xs text-white/45">{a.category}</span></> },
          { key: "who", label: "Assigned to", render: (a) => a.assigned_to?.name || "-" },
          { key: "status", label: "Status", render: (a) => <Badge tone={{ available: "green", assigned: "blue", repair: "amber", retired: "neutral" }[a.status]}>{a.status}</Badge> },
          { key: "act", label: "", className: "whitespace-nowrap text-right tabular-nums", render: (a) => edit && (
            a.status === "available" ? <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setDlg({ kind: "assign", a })}>Assign</Button>
              : a.status === "assigned" ? <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setDlg({ kind: "return", a, condition: "good" })}>Return</Button> : null) },
        ]} />
      <div className="mb-3 mt-8 flex flex-wrap items-end justify-between gap-3">
        <h2 className="card-title">Admin requests</h2>
        <Select label="Show" className="w-44" value={reqStatus} onChange={(e) => setReqStatus(e.target.value)}
          options={[{ value: "all", label: "All" }, "pending", "approved", "done", "rejected", "cancelled"]} />
      </div>
      <DataTable rows={reqs.data?.items} loading={reqs.loading} error={reqs.error} empty="No admin requests."
        columns={[
          { key: "who", label: "Employee", render: (r) => <><span className="text-white">{r.employee_name}</span><span className="block text-xs text-white/45">{r.number}</span></> },
          { key: "type", label: "Request", render: (r) => <>{r.type_label}<span className="block text-xs text-white/50">{r.details}</span></> },
          { key: "status", label: "Status", render: (r) => <Status value={r.status} /> },
          { key: "act", label: "", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (
            <span className="inline-flex gap-2">
              {r.approval_id && <Link className="text-xs text-jb-soft hover:underline" to={`/approvals/${r.approval_id}`}>Approval</Link>}
              {edit && r.status === "approved" && <Button variant="ghost" className="px-2 py-1 text-xs" onClick={() => setDlg({ kind: "done", r })}>Mark done</Button>}
            </span>) },
        ]} />
      {dlg && (
        <FormDialog open onOpenChange={() => setDlg(null)} busy={busy === "s"} onSubmit={save}
          title={{ add: "Register asset", assign: `Assign ${dlg.a?.tag}`, return: `Return ${dlg.a?.tag}`, done: "Mark request done" }[dlg.kind]}>
          {dlg.kind === "add" && (
            <div className="grid gap-3 sm:grid-cols-2">
              <CompanySelect value={dlg.company_id} onChange={(v) => setDlg({ ...dlg, company_id: v })} className="" />
              <Input label="Asset" required value={dlg.name || ""} onChange={(e) => setDlg({ ...dlg, name: e.target.value })} />
              <Select label="Category" value={dlg.category} onChange={(e) => setDlg({ ...dlg, category: e.target.value })} options={["laptop", "phone", "vehicle", "tool", "furniture", "other"]} />
              <Input label="Serial number" value={dlg.serial_no || ""} onChange={(e) => setDlg({ ...dlg, serial_no: e.target.value })} />
            </div>
          )}
          {dlg.kind === "assign" && <Select label="Employee" value={dlg.employee_id || ""} onChange={(e) => setDlg({ ...dlg, employee_id: e.target.value })}
            options={[{ value: "", label: "Choose" }, ...(emps.data?.items || []).filter((e) => e.company_id === dlg.a.company_id).map((e) => ({ value: e.id, label: e.name }))]} />}
          {dlg.kind === "return" && <Select label="Condition" value={dlg.condition} onChange={(e) => setDlg({ ...dlg, condition: e.target.value })}
            options={[{ value: "good", label: "Good (back to available)" }, { value: "damaged", label: "Damaged (to repair)" }, { value: "lost", label: "Lost (retired)" }]} />}
          {["return", "done"].includes(dlg.kind) && <Input label="Note" value={dlg.note || ""} onChange={(e) => setDlg({ ...dlg, note: e.target.value })} />}
        </FormDialog>
      )}
    </>
  );
}

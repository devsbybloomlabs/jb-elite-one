import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, roleLabel } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { Alert, Badge, Button, Input, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import Avatar from "@/components/layout/Avatar";
import { toast } from "sonner";
import { useConfirm } from "@/components/biz";
import { Checkbox } from "@/components/ui/shadcn/checkbox";

function Checks({ options, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((o) => {
        const on = value.includes(o.value);
        return (
          <button type="button" key={o.value} aria-pressed={on}
                  onClick={() => onChange(on ? value.filter((v) => v !== o.value) : [...value, o.value])}
                  className={`rounded-lg px-2.5 py-1 text-xs font-medium transition ${on ? "bg-jb text-black" : "bg-white/5 text-white/60 hover:bg-white/10"}`}>
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

const BLANK = { email: "", name: "", role_ids: ["staff"], company_ids: ["JBE-PH"], department: "", mfa_required: false };

function UserForm({ user, roles, companies, departments, onDone }) {
  const [f, setF] = useState(user ? { ...user, department: user.department || "" } : BLANK);
  const [err, setErr] = useState("");
  const [temp, setTemp] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (v) => setF((s) => ({ ...s, [k]: v?.target ? v.target.value : v }));
  const [confirmUi, ask] = useConfirm();
  const top = useRef(null);
  useEffect(() => { top.current?.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, []);  // a row far down the list opens its form above: bring it into view

  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    setErr("");
    const body = { name: f.name, role_ids: f.role_ids, company_ids: f.company_ids, department: f.department || null, mfa_required: f.mfa_required };
    try {
      if (user) { await api.patch(`/admin/users/${user.id}`, body); toast.success("User saved"); }
      else setTemp((await api.post("/admin/users", { ...body, email: f.email })).data.temporary_password);
      if (user) onDone();
    } catch (e2) {
      setErr(errorText(e2));
    } finally {
      setBusy(false);
    }
  };
  const action = async (path, label) => {
    try {
      const r = await api.post(`/admin/users/${user.id}/${path}`);
      if (r.data.temporary_password) setTemp(r.data.temporary_password);
      else setErr("");
      if (!r.data.temporary_password) { toast.success(label === "mfa" ? "MFA reset; they will set it up again" : "Done"); onDone(label); }
    } catch (e2) { setErr(errorText(e2)); }
  };
  const toggleActive = async () => {
    try { await api.patch(`/admin/users/${user.id}`, { active: !user.active }); onDone(); } catch (e2) { setErr(errorText(e2)); }
  };

  if (temp) {
    return (
      <div className="card space-y-3 p-5">
        <Alert kind="info">Share this temporary password with {f.email || f.name} through a private channel. It is shown once.</Alert>
        <code className="block rounded-lg bg-ink-900 px-3 py-2 text-sm">{temp}</code>
        <div className="flex gap-2">
          <Button variant="ghost" onClick={() => navigator.clipboard?.writeText(temp).then(() => toast.success("Password copied"), () => toast.error("Could not copy. Select it and copy by hand."))}>Copy password</Button>
          <Button onClick={() => onDone()}>Done</Button>
        </div>
      </div>
    );
  }
  return (
    <form ref={top} onSubmit={save} className="card space-y-4 p-5">
      {confirmUi}
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Email" type="email" required disabled={!!user} value={f.email} onChange={set("email")} />
        <Input label="Name" required value={f.name} onChange={set("name")} />
        <Select label="Department" value={f.department} onChange={set("department")}
                options={[{ value: "", label: "None (management)" }, ...departments]} />
        <label className="flex items-center gap-2 self-end pb-2 text-sm text-white/70">
          <Checkbox checked={f.mfa_required} onCheckedChange={(v) => set("mfa_required")(v === true)} />
          Require multi-factor sign-in
        </label>
      </div>
      <div><p className="mb-1.5 text-xs font-medium text-white/60">Roles</p>
        <Checks options={roles.map((r) => ({ value: r.id, label: r.name }))} value={f.role_ids} onChange={set("role_ids")} /></div>
      <div><p className="mb-1.5 text-xs font-medium text-white/60">Companies</p>
        <Checks options={[{ value: "*", label: "All companies" }, ...companies.map((c) => ({ value: c.id, label: c.name }))]}
                value={f.company_ids} onChange={set("company_ids")} /></div>
      <Alert>{err}</Alert>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy}>{user ? "Save changes" : "Create user"}</Button>
        <Button type="button" variant="ghost" onClick={() => onDone()}>Cancel</Button>
        {user && <>
          <span className="flex-1" />
          <Button type="button" variant="ghost" onClick={() => ask({ title: `Reset ${user.name}'s password?`, text: "Their current password stops working at once. You get a temporary one to share with them.", action: "Reset password", keep: "Keep it" }, () => action("reset-password"))}>Reset password</Button>
          <Button type="button" variant="ghost" onClick={() => ask({ title: `Reset ${user.name}'s MFA?`, text: "They sign in with their password only, then set up multi-factor sign-in again.", action: "Reset MFA", keep: "Keep it" }, () => action("reset-mfa", "mfa"))}>Reset MFA</Button>
          <Button type="button" variant={user.active ? "danger" : "ghost"} onClick={() => (user.active
            ? ask({ title: `Deactivate ${user.name}?`, text: "They are signed out and cannot sign in until you reactivate them. Their work and history stay.", action: "Deactivate", keep: "Keep active", hold: true }, toggleActive)
            : toggleActive())}>{user.active ? "Deactivate" : "Reactivate"}</Button>
        </>}
      </div>
    </form>
  );
}

export default function Users() {
  const [params] = useSearchParams();
  const [q, setQ] = useState(() => params.get("q") || "");  // Search links a person here by email
  const debounced = useDebounced(q);
  const users = useApi("/admin/users", { q: debounced || undefined });
  const roles = useApi("/admin/roles");
  const companies = useApi("/meta/companies");
  const depts = useApi("/meta/departments");
  const [editing, setEditing] = useState(null); // null | "new" | user

  const ready = roles.data && companies.data && depts.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <Input className="min-w-[220px] flex-1" aria-label="Search users" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} />
        <Button onClick={() => setEditing("new")}>Add user</Button>
      </div>
      {editing && ready && (
        <UserForm key={editing.id || "new"} user={editing === "new" ? null : editing} roles={roles.data.items}
                  companies={companies.data.items} departments={depts.data.items}
                  onDone={() => { setEditing(null); users.reload(); }} />
      )}
      <DataTable loading={users.loading} error={users.error} rows={users.data?.items} exportDataset="users" onRowClick={setEditing}
        columns={[
          { key: "name", label: "Name", render: (u) => <span className="flex items-center gap-3"><Avatar user={u} size={34} /><span className="min-w-0"><p className="font-medium text-white">{u.name}</p><p className="text-xs text-white/40">{u.email}</p></span></span> },
          { key: "roles", label: "Roles", render: (u) => u.role_ids.map(roleLabel).join(", ") },
          { key: "company_ids", label: "Companies", render: (u) => (u.company_ids.includes("*") ? "All" : u.company_ids.join(", ")) },
          { key: "department", label: "Department", render: (u) => u.department || "" },
          { key: "status", label: "Status", render: (u) => <div className="flex gap-1">
              <Badge tone={u.active ? "green" : "red"}>{u.active ? "active" : "inactive"}</Badge>
              {u.mfa_enabled && <Badge tone="blue">MFA</Badge>}</div> },
          { key: "last_login_at", label: "Last sign-in", render: (u) => fmtDateTime(u.last_login_at) },
        ]} />
    </div>
  );
}

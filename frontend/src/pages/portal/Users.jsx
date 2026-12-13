// CSX-02 the customer's own portal users: approve access requests, change roles, deactivate.
import { useState } from "react";
import { toast } from "sonner";
import { errorText, portalApi } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { Button, Select } from "@/components/ui";
import { usePortal, Header, Panel, Pill, usePortalApi } from "@/pages/portal/ui";
import { loadGate } from "@/components/ui/LoadOrError";

export default function Users() {
  const { me, reload: reloadMe } = usePortal();
  const { data, error, loading, reload } = usePortalApi("/users");
  const [roleFor, setRoleFor] = useState({});
  const [busy, setBusy] = useState(null);
  // `undo`: a call that puts it back, offered as an Undo button on the toast (deactivating or changing a role is reversible)
  const act = async (key, fn, msg, undo) => {
    setBusy(key);
    try {
      await fn();
      if (undo) {
        toast.success(msg, { duration: 8000, action: { label: "Undo", onClick: () => undo().then(() => { reload(); reloadMe(); }).catch((e) => toast.error(errorText(e))) } });
      } else toast.success(msg);
      await reload();
      reloadMe();
    } catch (e) {
      toast.error(errorText(e));
    } finally {
      setBusy(null);
    }
  };
  const gate = loadGate({ data, error, loading, reload }, { rows: 3, card: true });
  if (gate) return gate;
  const roles = data.roles;
  return (
    <>
      <Header title="Users" sub={`Who at ${me.customer.name} can use this portal. Approved domains: ${data.domains.join(", ") || "none"}`} />
      <div className="space-y-4">
        <Panel title={`Access requests (${data.requests.length})`}>
          {data.requests.length === 0 ? <p className="text-sm text-white/65">No requests waiting.</p> : (
            <ul className="divide-y divide-white/[0.06]">
              {data.requests.map((r) => (
                <li key={r.id} className="grid gap-3 py-3 sm:grid-cols-[1fr_200px_auto] sm:items-end">
                  <div className="min-w-0">
                    <p className="font-semibold text-white">{r.name}</p>
                    <p className="break-all text-xs text-white/65">{r.email}{r.title ? ` · ${r.title}` : ""} · {fmtDateTime(r.created_at)}</p>
                  </div>
                  <Select label={`Role for ${r.name}`} value={roleFor[r.id] || ""}
                          onChange={(e) => setRoleFor({ ...roleFor, [r.id]: e.target.value })} options={[{ value: "", label: "Pick a role" }, ...roles]} />
                  <div className="flex gap-2">
                    <Button busy={busy === `a${r.id}`} disabled={!roleFor[r.id] || !!busy}
                            onClick={() => act(`a${r.id}`, () => portalApi.post(`/requests/${r.id}/approve`, { portal_role: roleFor[r.id] }),
                              `Approved. ${r.name} gets an email to set a password.`)}>Approve</Button>
                    <Button variant="ghost" disabled={!!busy}
                            onClick={() => act(`r${r.id}`, () => portalApi.post(`/requests/${r.id}/reject`, {}), "Request declined")}>Decline</Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title={`Portal users (${data.users.length})`}>
          <ul className="divide-y divide-white/[0.06]">
            {data.users.map((u) => (
              <li key={u.id} className="grid gap-3 py-3 sm:grid-cols-[1fr_200px_auto] sm:items-end">
                <div className="min-w-0">
                  <p className="font-semibold text-white">{u.name || u.email} {u.id === me.user.id && <span className="text-xs text-white/60">(you)</span>}</p>
                  <p className="break-all text-xs text-white/65">{u.email}{u.title ? ` · ${u.title}` : ""}</p>
                  <div className="mt-1"><Pill value={u.deactivated ? "inactive" : u.invited ? "invited" : u.active ? "active" : "inactive"} /></div>
                </div>
                <Select label={`Role for ${u.name || u.email}`} value={u.portal_role} disabled={!!busy}
                        onChange={(e) => act(`p${u.id}`, () => portalApi.put(`/users/${u.id}`, { portal_role: e.target.value }), "Role updated", () => portalApi.put(`/users/${u.id}`, { portal_role: u.portal_role }))}
                        options={roles} />
                <div className="flex gap-2">
                  {u.invited ? (
                    <>
                      <Button variant="ghost" disabled={!!busy}
                              onClick={() => act(`i${u.id}`, () => portalApi.post(`/users/${u.id}/resend-invite`), "Invite sent again")}>{u.deactivated ? "Re-invite" : "Resend invite"}</Button>
                      {!u.deactivated && (
                        <Button variant="danger" disabled={!!busy}
                                onClick={() => act(`d${u.id}`, () => portalApi.put(`/users/${u.id}`, { active: false }), "Invite cancelled",
                                  () => portalApi.put(`/users/${u.id}`, { active: true }))}>Deactivate</Button>
                      )}
                    </>
                  ) : u.id !== me.user.id && (
                    <Button variant={u.active ? "danger" : "ghost"} disabled={!!busy}
                            onClick={() => act(`d${u.id}`, () => portalApi.put(`/users/${u.id}`, { active: !u.active }),
                              u.active ? `Access removed for ${u.name || u.email}` : "Access restored",
                              () => portalApi.put(`/users/${u.id}`, { active: !u.active }))}>{u.active ? "Deactivate" : "Reactivate"}</Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </>
  );
}

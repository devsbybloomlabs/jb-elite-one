// CSX-02 staff view of a customer's portal access: approved email domains, pending requests, portal users.
import { useState } from "react";
import { X } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, Select } from "@/components/ui";
import { Card, FormDialog, useAction, useConfirm } from "@/components/biz";
import { loadGate } from "@/components/ui/LoadOrError";

export default function PortalAccessCard({ customer }) {
  const { can } = useAuth();
  const edit = can("sales", "edit");
  const { data, error, loading, reload } = useApi(`/portal/admin/customers/${customer.code}`);
  const [run, busy] = useAction();
  const [domain, setDomain] = useState("");
  const [roleFor, setRoleFor] = useState({});
  const [invite, setInvite] = useState(null);
  const [confirmUi, ask] = useConfirm();

  const gate = loadGate({ data, error, loading, reload }, { rows: 2, card: true });
  if (gate) return gate;
  const saveDomains = async (domains) => {
    if (await run("dom", () => api.put(`/portal/admin/customers/${customer.code}/domains`, { domains }), "Approved domains saved")) {
      setDomain("");
      reload();
    }
  };
  const act = async (key, fn, msg) => { if (await run(key, fn, msg)) reload(); };
  const sendInvite = async () => {
    if (!invite.portal_role) return setInvite({ ...invite, err: "Pick a portal role." });
    if (await run("inv", () => api.post(`/portal/admin/customers/${customer.code}/invite`, { name: invite.name, email: invite.email, title: invite.title || null, portal_role: invite.portal_role }), `Invite sent to ${invite.email}`)) {
      setInvite(null);
      reload();
    }
  };

  return (
    <div className="space-y-4">
      <Card title="Approved email domains">
        <p className="mb-3 text-sm text-white/60">
          Anyone with an email at these domains can request portal access. Removing a domain signs its users out at once.
        </p>
        <ul aria-label="Approved domains" className="mb-3 flex flex-wrap gap-2">
          {data.domains.length === 0 && <li className="text-sm text-white/60">No domains yet. The portal is closed for this customer.</li>}
          {data.domains.map((d) => (
            <li key={d} className="inline-flex items-center gap-1.5 rounded-full bg-jb/15 px-3 py-1 text-sm text-jb-soft">
              {d}
              {edit && (
                <button type="button" aria-label={`Remove ${d}`} disabled={!!busy} className="rounded-full hover:text-white [@media(pointer:coarse)]:-my-3 [@media(pointer:coarse)]:-mr-2 [@media(pointer:coarse)]:p-3"
                        onClick={() => ask({ title: `Remove ${d}?`, text: "Its portal users are signed out at once and nobody at this domain can request access. This can't be undone; add the domain again to reopen requests.", action: "Remove domain", keep: "Keep it", hold: true },
                          () => saveDomains(data.domains.filter((x) => x !== d)))}><X size={14} aria-hidden="true" /></button>
              )}
            </li>
          ))}
        </ul>
        {edit && (
          <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (domain.trim()) saveDomains([...data.domains, domain.trim()]); }}>
            <Input label="Add domain" placeholder="customer.com" value={domain} onChange={(e) => setDomain(e.target.value)} className="w-64 max-w-full" />
            <Button type="submit" busy={busy === "dom"} disabled={!domain.trim()}>Add domain</Button>
          </form>
        )}
      </Card>

      <Card title={`Access requests (${data.requests.length})`}>
        {data.requests.length === 0 ? <p className="text-sm text-white/60">No requests waiting.</p> : (
          <ul className="divide-y divide-white/[0.06]">
            {data.requests.map((r) => (
              <li key={r.id} className="grid gap-3 py-3 md:grid-cols-[1fr_200px_auto] md:items-end">
                <div className="min-w-0">
                  <p className="font-semibold text-white">{r.name}</p>
                  <p className="break-all text-xs text-white/60">{r.email}{r.title ? ` · ${r.title}` : ""} · {fmtDateTime(r.created_at)}</p>
                </div>
                {edit && (
                  <>
                    <Select label={`Portal role for ${r.name}`} value={roleFor[r.id] || ""} 
                            onChange={(e) => setRoleFor({ ...roleFor, [r.id]: e.target.value })} options={[{ value: "", label: "Pick a role" }, ...data.roles]} />
                    <div className="flex gap-2">
                      <Button busy={busy === `a${r.id}`} disabled={!roleFor[r.id] || !!busy}
                              onClick={() => act(`a${r.id}`, () => api.post(`/portal/admin/requests/${r.id}/approve`, { portal_role: roleFor[r.id] }),
                                `Approved. Invite sent to ${r.email}`)}>Approve</Button>
                      <Button variant="ghost" disabled={!!busy}
                              onClick={() => ask({ title: `Decline ${r.name}?`, text: "Nothing is sent to them. They can ask for access again.", action: "Decline", keep: "Keep it pending" }, () => act(`r${r.id}`, () => api.post(`/portal/admin/requests/${r.id}/reject`, {}), "Request declined"))}>Decline</Button>
                    </div>
                  </>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title={`Portal users (${data.users.length})`}
        actions={edit && data.domains.length > 0 && (
          <Button variant="ghost" onClick={() => setInvite({ name: "", email: "", title: "", portal_role: "" })}>Invite user</Button>
        )}>
        {data.users.length === 0 ? <p className="text-sm text-white/60">Nobody from this customer uses the portal yet.</p> : (
          <ul className="divide-y divide-white/[0.06]">
            {data.users.map((u) => (
              <li key={u.id} className="grid gap-3 py-3 md:grid-cols-[1fr_200px_auto] md:items-end">
                <div className="min-w-0">
                  <p className="font-semibold text-white">{u.name || u.email}</p>
                  <p className="break-all text-xs text-white/60">{u.email}{u.last_login_at ? ` · last sign-in ${fmtDateTime(u.last_login_at)}` : ""}</p>
                  <div className="mt-1">
                    <Badge tone={u.deactivated ? "neutral" : u.invited ? "amber" : u.active ? "green" : "neutral"}>{u.deactivated ? "Inactive" : u.invited ? "Invited" : u.active ? "Active" : "Inactive"}</Badge>
                  </div>
                </div>
                {edit ? (
                  <Select label={`Portal role for ${u.name || u.email}`} value={u.portal_role} disabled={!!busy} options={data.roles}
                          onChange={(e) => act(`p${u.id}`, () => api.put(`/portal/admin/users/${u.id}`, { portal_role: e.target.value }), "Role updated")} />
                ) : <p className="text-sm text-white/80">{u.role_label}</p>}
                {edit && (
                  <div className="flex gap-2">
                    {u.invited ? (
                      <>
                        <Button variant="ghost" disabled={!!busy}
                                onClick={() => act(`i${u.id}`, () => api.post(`/portal/admin/users/${u.id}/resend-invite`), "Invite sent again")}>{u.deactivated ? "Re-invite" : "Resend invite"}</Button>
                        {!u.deactivated && (
                          <Button variant="danger" disabled={!!busy}
                                  onClick={() => act(`d${u.id}`, () => api.put(`/portal/admin/users/${u.id}`, { active: false }), "Invite cancelled")}>Deactivate</Button>
                        )}
                      </>
                    ) : (
                      <Button variant={u.active ? "danger" : "ghost"} disabled={!!busy}
                              onClick={() => act(`d${u.id}`, () => api.put(`/portal/admin/users/${u.id}`, { active: !u.active }),
                                u.active ? "Portal access removed" : "Portal access restored")}>{u.active ? "Deactivate" : "Reactivate"}</Button>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>
      {invite && (
        <FormDialog open onOpenChange={() => setInvite(null)} title={`Invite a portal user for ${data.name || customer.code}`}
          submitLabel="Send invite" busy={busy === "inv"} onSubmit={sendInvite}
          description={`They get a single-use link to set their password. The email must be at ${data.domains.join(" or ")}.`}>
          <Input label="Name" required value={invite.name} onChange={(e) => setInvite({ ...invite, name: e.target.value })} />
          <Input label="Work email" type="email" required value={invite.email} placeholder={`name@${data.domains[0]}`}
                 onChange={(e) => setInvite({ ...invite, email: e.target.value })} />
          <Input label="Job title" value={invite.title} onChange={(e) => setInvite({ ...invite, title: e.target.value })} />
          <Select label="Portal role" value={invite.portal_role} onChange={(e) => setInvite({ ...invite, portal_role: e.target.value, err: null })}
                  options={[{ value: "", label: "Pick a role" }, ...data.roles]} />
          <Alert>{invite.err}</Alert>
        </FormDialog>
      )}
      {confirmUi}
    </div>
  );
}

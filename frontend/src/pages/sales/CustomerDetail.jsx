import { useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Pencil, Plus, Star } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/shadcn/tabs";
import { Checkbox } from "@/components/ui/shadcn/checkbox";
import Avatar from "@/components/layout/Avatar";
import { Card, FormDialog, KeyVals, Status, fromMinor, toMinor, useAction } from "@/components/biz";
import PortalAccessCard from "@/pages/sales/PortalAccessCard";
import CustomerChats from "@/pages/sales/CustomerChats";
import Composer from "@/components/feed/Composer";
import Feed from "@/components/feed/Feed";
import { usePhone } from "@/components/feed/phone";
import { DealActions, StageBadge, isClosedStage } from "./deals";

const nullIfBlank = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, v === "" ? null : v]));

function CustomerEditDialog({ customer: c, open, onOpenChange, onDone }) {
  const init = () => ({ name: c.name || "", industry: c.industry || "", address: c.address || "",
    payment_terms_days: c.payment_terms_days ?? "", credit_limit: fromMinor(c.credit_limit), currency: c.currency || "PHP",
    account_owner_email: c.account_owner_email || "" });
  const [f, setF] = useState(init);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const body = { ...f, payment_terms_days: f.payment_terms_days === "" ? null : parseInt(f.payment_terms_days, 10),
      credit_limit: f.credit_limit === "" ? null : toMinor(f.credit_limit) };
    if (await run("s", () => api.patch(`/customers/${c.code}`, nullIfBlank(body)), "Customer updated")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={(o) => { if (o) setF(init()); onOpenChange(o); }} title="Edit customer" onSubmit={submit} busy={busy === "s"}>
      <Input label="Name" required minLength={2} value={f.name} onChange={set("name")} />
      <div className="grid grid-cols-2 gap-3">
        <Input label="Industry" value={f.industry} onChange={set("industry")} />
        <Select label="Quote currency" value={f.currency} onChange={set("currency")} options={["PHP", "USD", "THB", "SGD"]} />
        <Input label="Payment terms (days)" type="number" min="0" max="365" value={f.payment_terms_days} onChange={set("payment_terms_days")} />
        <Input label="Credit limit (PHP)" inputMode="decimal" value={f.credit_limit} onChange={set("credit_limit")} />
      </div>
      <Input label="Address" value={f.address} onChange={set("address")} />
      <Input label="Account owner email" type="email" value={f.account_owner_email} onChange={set("account_owner_email")} />
    </FormDialog>
  );
}

function ContactDialog({ code, contact, open, onOpenChange, onDone }) {
  const init = () => (contact
    ? { name: contact.name || "", email: contact.email || "", phone: contact.phone || "", title: contact.title || "",
      is_primary: !!contact.is_primary, decision_maker: !!contact.decision_maker }
    : { name: "", email: "", phone: "", title: "", is_primary: false, decision_maker: false });
  const [f, setF] = useState(init);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const r = await run("s", () => (contact ? api.patch(`/contacts/${contact.id}`, { ...f, phone: f.phone || null, title: f.title || null })
      : api.post(`/customers/${code}/contacts`, f)), contact ? "Contact updated" : "Contact added");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title={contact ? "Edit contact" : "Add contact"} onSubmit={submit} busy={busy === "s"}>
      <Input label="Name" required value={f.name} onChange={set("name")} />
      <div className="grid grid-cols-2 gap-3">
        <Input label="Email" type="email" required value={f.email} onChange={set("email")} />
        <Input label="Phone" value={f.phone} onChange={set("phone")} />
      </div>
      <Input label="Job title" value={f.title} onChange={set("title")} />
      <div className="flex gap-6 text-sm">
        <label className="flex items-center gap-2"><Checkbox checked={f.decision_maker} onCheckedChange={(v) => setF({ ...f, decision_maker: !!v })} /> Decision-maker</label>
        <label className="flex items-center gap-2"><Checkbox checked={f.is_primary} onCheckedChange={(v) => setF({ ...f, is_primary: !!v })} /> Primary contact</label>
      </div>
    </FormDialog>
  );
}

const day = (d) => (d ? new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeZone: "UTC" }).format(new Date(`${String(d).slice(0, 10)}T00:00:00Z`)) : "-");
const EQUIP_FIELDS = ["serial_no", "model", "manufacturer", "install_date", "installer", "site", "warranty_end", "replacement_date", "upgrade_note"];

function EquipmentDialog({ code, unit, open, onOpenChange, onDone }) {
  const [f, setF] = useState(() => Object.fromEntries(EQUIP_FIELDS.map((k) => [k, unit?.[k] || ""])));
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const body = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v || null]));
    if (unit) delete body.serial_no; // the serial identifies the unit; record a new unit instead
    const r = await run("s", () => (unit ? api.patch(`/equipment/${unit.id}`, body) : api.post(`/customers/${code}/equipment`, body)),
      unit ? "Equipment updated" : "Equipment recorded");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title={unit ? `Edit equipment ${unit.serial_no}` : "Record installed equipment"} onSubmit={submit} busy={busy === "s"}>
      <div className="grid grid-cols-2 gap-3">
        <Input label="Serial number" required disabled={!!unit} value={f.serial_no} onChange={set("serial_no")} />
        <Input label="Model" required value={f.model} onChange={set("model")} />
        <Input label="Manufacturer" value={f.manufacturer} onChange={set("manufacturer")} />
        <Input label="Site / line" value={f.site} onChange={set("site")} />
        <Input label="Installation date" type="date" value={f.install_date} onChange={set("install_date")} />
        <Input label="Installer" value={f.installer} onChange={set("installer")} />
        <Input label="Warranty ends" type="date" value={f.warranty_end} onChange={set("warranty_end")} />
        <Input label="Replace or upgrade by" type="date" value={f.replacement_date} onChange={set("replacement_date")} />
        <Input label="Upgrade plan" value={f.upgrade_note} onChange={set("upgrade_note")} />
      </div>
    </FormDialog>
  );
}

export default function CustomerDetail() {
  const { code } = useParams();
  const nav = useNavigate();
  const { can, user } = useAuth();
  const { data: c, error, reload } = useApi(`/customers/${code}`);
  const feed = useRef(null);
  const tabParam = useSearchParams()[0].get("tab");  // the Connect Stories link opens the Chats tab
  const [dlg, setDlg] = useState(null); // "contact" | "equipment" | "customer" | { contact } | { unit }
  const [run, busy] = useAction();
  const phone = usePhone();
  const [writing, setWriting] = useState(false);
  if (error) return <Alert>{error}</Alert>;
  if (!c) return null;
  // SALES-15: who to call, and what is open, without opening a tab
  const live = c.contacts.filter((x) => x.active !== false);
  const primary = live.find((x) => x.is_primary) || live.find((x) => x.decision_maker) || live[0];
  const openDeals = c.opportunities.filter((o) => !isClosedStage(o.stage)).length;
  const edit = can("sales", "edit");
  const close = (o) => !o && setDlg(null);
  const setActive = async (x, active) => {
    if (await run(`act-${x.id}`, () => api.patch(`/contacts/${x.id}`, { active }), active ? "Contact reactivated" : "Contact deactivated")) reload();
  };
  return (
    <>
      <PageHeader title={c.name} sub={`${c.code} · ${c.prospect ? "Prospect" : c.industry || "Customer"} · ${c.country}`}
        actions={<>
          {can("finance") && <Button variant="ghost" onClick={() => nav(`/finance/sales-invoices?q=${encodeURIComponent(c.name)}`)}>Invoices and balance</Button>}
          {edit && <Button variant="ghost" onClick={() => setDlg("customer")}><Pencil size={14} /> Edit customer</Button>}
          {can("sales", "create") && <Button onClick={() => nav(`/sales/quotations/new?customer=${c.code}`)}><Plus size={15} /> New quotation</Button>}
        </>} />
      <Card className="mb-4">
        <KeyVals items={[primary && ["Primary contact", <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
            <span>{primary.name}{primary.title ? `, ${primary.title}` : ""}</span>
            {primary.phone && <a className="text-jb-soft hover:underline" href={`tel:${primary.phone}`}>{primary.phone}</a>}
            {primary.email && <a className="text-jb-soft hover:underline" href={`mailto:${primary.email}`}>{primary.email}</a>}</span>],
          ["Open deals", openDeals], ["Company", c.company_id], ["Quote currency", c.currency], ["Payment terms", c.payment_terms_days ? `${c.payment_terms_days} days` : null],
          ["Credit limit", c.credit_limit ? fmtMoney(c.credit_limit, "PHP") : null], ["Account owner", c.account_owner ? <span className="inline-flex items-center gap-2"><Avatar user={c.account_owner} size={20} />{c.account_owner.name}</span> : c.account_owner_email], ["Address", c.address]]} />
      </Card>
      <Tabs defaultValue={tabParam === "chats" ? "chats" : "stories"}>
        <TabsList>
          <TabsTrigger value="stories">Stories</TabsTrigger>
          <TabsTrigger value="chats">Chats</TabsTrigger>
          <TabsTrigger value="contacts">Contacts ({c.contacts.length})</TabsTrigger>
          <TabsTrigger value="equipment">Installed equipment ({c.equipment.length})</TabsTrigger>
          <TabsTrigger value="deals">Deals ({c.opportunities.length})</TabsTrigger>
          <TabsTrigger value="quotes">Quotations ({c.quotations.length})</TabsTrigger>
          <TabsTrigger value="orders">Orders ({c.orders.length})</TabsTrigger>
          <TabsTrigger value="portal">Portal access</TabsTrigger>
        </TabsList>
        <TabsContent value="stories">
          {/* P11: the client's history as Squadzip shows it: visits, reports, deal moves and notes, newest first */}
          <div className="grid max-w-[760px] gap-4">
            {phone && !writing
              ? <Button variant="ghost" onClick={() => setWriting(true)}><Plus size={15} /> Write a story</Button>
              : <Composer user={user} customer={{ code: c.code, name: c.name }} onPosted={(p) => { feed.current?.prepend(p); setWriting(false); }} />}
            <Feed ref={feed} params={{ customer: c.code }} empty="No stories about this customer yet. Visits, reports and deal updates show up here." />
          </div>
        </TabsContent>
        <TabsContent value="chats"><CustomerChats code={c.code} /></TabsContent>
        <TabsContent value="contacts">
          {can("sales", "create") && <div className="mb-3"><Button variant="ghost" onClick={() => setDlg("contact")}><Plus size={14} /> Add contact</Button></div>}
          <DataTable rows={c.contacts} empty="No contacts yet." columns={[
            { key: "name", label: "Name", render: (x) => <span className={`flex items-center gap-1.5 ${x.active === false ? "text-white/40" : ""}`}>{x.is_primary && <Star size={12} className="text-jb" aria-label="Primary" />}{x.name}</span> },
            { key: "title", label: "Title" },
            { key: "dm", label: "Role", render: (x) => (x.active === false ? <Badge tone="neutral">Inactive</Badge> : x.decision_maker ? <Badge tone="blue">Decision-maker</Badge> : "") },
            { key: "email", label: "Email" }, { key: "phone", label: "Phone" },
            edit && { key: "actions", label: "", render: (x) => (
              <span className="flex justify-end gap-1">
                <Button variant="ghost" className="px-2.5 py-1 text-xs" aria-label={`Edit ${x.name}`} onClick={() => setDlg({ contact: x })}>Edit</Button>
                <Button variant="ghost" className="px-2.5 py-1 text-xs" busy={busy === `act-${x.id}`} onClick={() => setActive(x, x.active === false)}>
                  {x.active === false ? "Reactivate" : "Deactivate"}
                </Button>
              </span>
            ) },
          ].filter(Boolean)} />
        </TabsContent>
        <TabsContent value="equipment">
          {can("sales", "create") && <div className="mb-3"><Button variant="ghost" onClick={() => setDlg("equipment")}><Plus size={14} /> Record equipment</Button></div>}
          <DataTable rows={c.equipment} empty="No installed equipment recorded." columns={[
            { key: "serial_no", label: "Serial", className: "whitespace-nowrap font-mono text-xs" }, { key: "model", label: "Model" },
            { key: "site", label: "Site" }, { key: "install_date", label: "Installed", render: (e) => <span className="whitespace-nowrap">{day(e.install_date)}</span> }, { key: "installer", label: "Installer" },
            { key: "replacement_date", label: "Replace / upgrade by", render: (e) => <span className="whitespace-nowrap">{day(e.replacement_date)}</span> }, { key: "upgrade_note", label: "Plan" },
            edit && { key: "actions", label: "", render: (x) => (
              <Button variant="ghost" className="px-2.5 py-1 text-xs" aria-label={`Edit ${x.serial_no}`} onClick={() => setDlg({ unit: x })}>Edit</Button>
            ) },
          ].filter(Boolean)} />
        </TabsContent>
        <TabsContent value="deals">
          <DataTable rows={c.opportunities} empty="No deals yet." columns={[
            { key: "number", label: "No.", className: "whitespace-nowrap font-mono text-xs" }, { key: "title", label: "Title" },
            { key: "stage", label: "Stage", render: (o) => <StageBadge stage={o.stage} /> },
            { key: "value", label: "Value", className: "whitespace-nowrap text-right tabular-nums", render: (o) => fmtMoney(o.value_minor, o.currency) },
            { key: "actions", label: "", render: (o) => <DealActions deal={o} onChanged={reload} compact /> },
          ]} />
        </TabsContent>
        <TabsContent value="quotes">
          <DataTable rows={c.quotations} empty="No quotations yet." onRowClick={(q) => nav(`/sales/quotations/${q.id}`)} columns={[
            { key: "number", label: "No.", className: "whitespace-nowrap font-mono text-xs" }, { key: "status", label: "Status", render: (q) => <Status value={q.status} /> },
            { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (q) => fmtMoney(q.total_minor, q.currency) },
            { key: "created_at", label: "Created", render: (q) => <span className="whitespace-nowrap">{fmtDateTime(q.created_at)}</span> },
          ]} />
        </TabsContent>
        <TabsContent value="orders">
          <DataTable rows={c.orders} empty="No orders yet." onRowClick={can("logistics") ? (o) => nav(`/logistics/orders/${o.id}`) : undefined} columns={[
            { key: "number", label: "No.", className: "whitespace-nowrap font-mono text-xs" }, { key: "customer_po", label: "Customer PO" },
            { key: "status", label: "Status", render: (o) => <Status value={o.status} /> },
            { key: "committed_date", label: "Committed", render: (o) => <span className="whitespace-nowrap">{day(o.committed_date)}</span> },
            { key: "total", label: "Total", className: "whitespace-nowrap text-right tabular-nums", render: (o) => fmtMoney(o.total_minor, o.currency) },
          ]} />
        </TabsContent>
        <TabsContent value="portal">
          <PortalAccessCard customer={c} />
        </TabsContent>
      </Tabs>
      {dlg === "contact" && <ContactDialog code={code} open onOpenChange={close} onDone={reload} />}
      {dlg?.contact && <ContactDialog code={code} contact={dlg.contact} open onOpenChange={close} onDone={reload} />}
      {dlg === "equipment" && <EquipmentDialog code={code} open onOpenChange={close} onDone={reload} />}
      {dlg?.unit && <EquipmentDialog code={code} unit={dlg.unit} open onOpenChange={close} onDone={reload} />}
      {dlg === "customer" && <CustomerEditDialog customer={c} open onOpenChange={close} onDone={reload} />}
    </>
  );
}

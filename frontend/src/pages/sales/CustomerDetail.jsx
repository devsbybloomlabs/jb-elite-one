import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Plus, Star } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/shadcn/tabs";
import { Checkbox } from "@/components/ui/shadcn/checkbox";
import { Card, FormDialog, KeyVals, Status, useAction } from "@/components/biz";
import PortalAccessCard from "@/pages/sales/PortalAccessCard";

function ContactDialog({ code, open, onOpenChange, onDone }) {
  const [f, setF] = useState({ name: "", email: "", phone: "", title: "", is_primary: false, decision_maker: false });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    if (await run("s", () => api.post(`/customers/${code}/contacts`, f), "Contact added")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Add contact" onSubmit={submit} busy={busy === "s"}>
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

function EquipmentDialog({ code, open, onOpenChange, onDone }) {
  const [f, setF] = useState({ serial_no: "", model: "", manufacturer: "", install_date: "", installer: "", site: "", replacement_date: "", upgrade_note: "" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const body = Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v || null]));
    if (await run("s", () => api.post(`/customers/${code}/equipment`, body), "Equipment recorded")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Record installed equipment" onSubmit={submit} busy={busy === "s"}>
      <div className="grid grid-cols-2 gap-3">
        <Input label="Serial number" required value={f.serial_no} onChange={set("serial_no")} />
        <Input label="Model" required value={f.model} onChange={set("model")} />
        <Input label="Manufacturer" value={f.manufacturer} onChange={set("manufacturer")} />
        <Input label="Site / line" value={f.site} onChange={set("site")} />
        <Input label="Installation date" type="date" value={f.install_date} onChange={set("install_date")} />
        <Input label="Installer" value={f.installer} onChange={set("installer")} />
        <Input label="Replace or upgrade by" type="date" value={f.replacement_date} onChange={set("replacement_date")} />
        <Input label="Upgrade plan" value={f.upgrade_note} onChange={set("upgrade_note")} />
      </div>
    </FormDialog>
  );
}

export default function CustomerDetail() {
  const { code } = useParams();
  const nav = useNavigate();
  const { can } = useAuth();
  const { data: c, error, reload } = useApi(`/customers/${code}`);
  const [dlg, setDlg] = useState(null);
  if (error) return <Alert>{error}</Alert>;
  if (!c) return null;
  return (
    <>
      <PageHeader title={c.name} sub={`${c.code} · ${c.prospect ? "Prospect" : c.industry || "Customer"} · ${c.country}`}
        actions={can("sales", "create") && <Button onClick={() => nav(`/sales/quotations/new?customer=${c.code}`)}><Plus size={15} /> New quotation</Button>} />
      <Card className="mb-4">
        <KeyVals items={[["Company", c.company_id], ["Quote currency", c.currency], ["Payment terms", c.payment_terms_days ? `${c.payment_terms_days} days` : null],
          ["Credit limit", c.credit_limit ? fmtMoney(c.credit_limit, "PHP") : null], ["Account owner", c.account_owner_email], ["Address", c.address]]} />
      </Card>
      <Tabs defaultValue="contacts">
        <TabsList className="mb-3 flex h-auto w-full justify-start overflow-x-auto bg-white/5">
          <TabsTrigger value="contacts">Contacts ({c.contacts.length})</TabsTrigger>
          <TabsTrigger value="equipment">Installed equipment ({c.equipment.length})</TabsTrigger>
          <TabsTrigger value="deals">Deals ({c.opportunities.length})</TabsTrigger>
          <TabsTrigger value="quotes">Quotations ({c.quotations.length})</TabsTrigger>
          <TabsTrigger value="orders">Orders ({c.orders.length})</TabsTrigger>
          <TabsTrigger value="portal">Portal access</TabsTrigger>
        </TabsList>
        <TabsContent value="contacts">
          {can("sales", "create") && <div className="mb-3"><Button variant="ghost" onClick={() => setDlg("contact")}><Plus size={14} /> Add contact</Button></div>}
          <DataTable rows={c.contacts} empty="No contacts yet." columns={[
            { key: "name", label: "Name", render: (x) => <span className="flex items-center gap-1.5">{x.is_primary && <Star size={12} className="text-jb" aria-label="Primary" />}{x.name}</span> },
            { key: "title", label: "Title" },
            { key: "dm", label: "Role", render: (x) => (x.decision_maker ? <Badge tone="blue">Decision-maker</Badge> : "") },
            { key: "email", label: "Email" }, { key: "phone", label: "Phone" },
          ]} />
        </TabsContent>
        <TabsContent value="equipment">
          {can("sales", "create") && <div className="mb-3"><Button variant="ghost" onClick={() => setDlg("equipment")}><Plus size={14} /> Record equipment</Button></div>}
          <DataTable rows={c.equipment} empty="No installed equipment recorded." columns={[
            { key: "serial_no", label: "Serial", className: "font-mono text-xs" }, { key: "model", label: "Model" },
            { key: "site", label: "Site" }, { key: "install_date", label: "Installed" }, { key: "installer", label: "Installer" },
            { key: "replacement_date", label: "Replace / upgrade by" }, { key: "upgrade_note", label: "Plan" },
          ]} />
        </TabsContent>
        <TabsContent value="deals">
          <DataTable rows={c.opportunities} empty="No deals yet." columns={[
            { key: "number", label: "No.", className: "font-mono text-xs" }, { key: "title", label: "Title" },
            { key: "stage", label: "Stage", render: (o) => <Status value={o.stage} /> },
            { key: "value", label: "Value", className: "text-right", render: (o) => fmtMoney(o.value_minor, o.currency) },
          ]} />
        </TabsContent>
        <TabsContent value="quotes">
          <DataTable rows={c.quotations} empty="No quotations yet." onRowClick={(q) => nav(`/sales/quotations/${q.id}`)} columns={[
            { key: "number", label: "No.", className: "font-mono text-xs" }, { key: "status", label: "Status", render: (q) => <Status value={q.status} /> },
            { key: "total", label: "Total", className: "text-right", render: (q) => fmtMoney(q.total_minor, q.currency) },
            { key: "created_at", label: "Created", render: (q) => fmtDateTime(q.created_at) },
          ]} />
        </TabsContent>
        <TabsContent value="orders">
          <DataTable rows={c.orders} empty="No orders yet." onRowClick={can("logistics") ? (o) => nav(`/logistics/orders/${o.id}`) : undefined} columns={[
            { key: "number", label: "No.", className: "font-mono text-xs" }, { key: "customer_po", label: "Customer PO" },
            { key: "status", label: "Status", render: (o) => <Status value={o.status} /> },
            { key: "committed_date", label: "Committed" },
            { key: "total", label: "Total", className: "text-right", render: (o) => fmtMoney(o.total_minor, o.currency) },
          ]} />
        </TabsContent>
        <TabsContent value="portal">
          <PortalAccessCard customer={c} />
        </TabsContent>
      </Tabs>
      <ContactDialog code={code} open={dlg === "contact"} onOpenChange={(o) => setDlg(o ? "contact" : null)} onDone={reload} />
      <EquipmentDialog code={code} open={dlg === "equipment"} onOpenChange={(o) => setDlg(o ? "equipment" : null)} onDone={reload} />
    </>
  );
}

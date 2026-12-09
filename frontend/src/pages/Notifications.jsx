import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Badge, Button, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

const TONE = { admin: "blue", urgent: "red", standard: "neutral" };

export default function Notifications() {
  const [tier, setTier] = useState("");
  const { data, loading, error, reload } = useApi("/notifications", { tier: tier || undefined, limit: 200 });
  const nav = useNavigate();
  const open = async (n) => {
    if (!n.read) await api.post(`/notifications/${n.id}/read`).catch(() => {});
    if (n.link) nav(n.link); else reload();
  };
  return (
    <>
      <PageHeader title="Notifications" sub="Admin, urgent and standard alerts sent to you."
        actions={<>
          {["", "admin", "urgent", "standard"].map((t) => (
            <Button key={t || "all"} variant={tier === t ? "primary" : "ghost"} onClick={() => setTier(t)} className="capitalize">{t || "All"}</Button>
          ))}
          <Button variant="ghost" onClick={() => api.post("/notifications/read-all").then(reload, (e) => toast.error(errorText(e)))}>Mark all read</Button>
        </>} />
      <DataTable loading={loading} error={error} rows={data?.items} onRowClick={open} empty="No notifications."
        columns={[
          { key: "tier", label: "Tier", render: (n) => <Badge tone={TONE[n.tier]}>{n.tier}</Badge> },
          { key: "title", label: "Title", render: (n) => <span className={n.read ? "text-white/50" : "font-semibold text-white"}>{n.title}</span> },
          { key: "body", label: "Details", render: (n) => <span className="text-white/50">{n.body}</span> },
          { key: "created_at", label: "When", render: (n) => fmtDateTime(n.created_at) },
        ]} />
    </>
  );
}

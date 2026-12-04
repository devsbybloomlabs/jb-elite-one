// MKT-01 outbound outreach (BloomEngage, including LinkedIn auto-messaging) and MKT-03 opened inside JB Elite.
import { PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Status, label } from "@/components/biz";
import BloomEmbed from "@/components/bloom/BloomEmbed";
import { useApi } from "@/lib/useApi";

const n = (v) => (v ?? 0).toLocaleString("en-US");
const fmtDate = (iso) => (iso ? new Date(iso).toLocaleDateString("en-PH", { dateStyle: "medium" }) : "");

export const CHANNEL_LABEL = { linkedin: "LinkedIn", email: "Email", whatsapp: "WhatsApp", web_form: "Web form", viber: "Viber" };

export default function Campaigns({ poweredBy }) {
  const { data, loading, error } = useApi("/marketing/campaigns", { product: "bloomengage" });
  return (
    <>
      <PageHeader title="Campaigns" sub="BloomEngage outbound campaigns, including LinkedIn auto-messaging. Replies and leads sync into Sales." />
      <BloomEmbed product="engage" label="campaigns" poweredBy={poweredBy} className="mb-5" />
      <h2 className="mb-3 text-sm font-semibold text-white/70">Campaign results</h2>
      <DataTable rows={data?.items} loading={loading} error={error} empty="No campaigns yet."
        columns={[
          { key: "name", label: "Campaign", render: (c) => <span className="font-medium">{c.name}</span> },
          { key: "channel", label: "Channel", render: (c) => CHANNEL_LABEL[c.channel] || label(c.channel) },
          { key: "status", label: "Status", render: (c) => <Status value={c.status} /> },
          { key: "started_at", label: "Started", render: (c) => <span className="whitespace-nowrap text-xs text-white/60">{fmtDate(c.started_at)}</span> },
          { key: "sent", label: "Sent", className: "text-right tabular-nums", render: (c) => n(c.stats.sent) },
          { key: "delivered", label: "Delivered", className: "text-right tabular-nums", render: (c) => n(c.stats.delivered) },
          { key: "replies", label: "Replies", className: "text-right tabular-nums", render: (c) => n(c.stats.replies) },
          { key: "leads", label: "Leads", className: "text-right tabular-nums", render: (c) => n(c.stats.leads) },
          { key: "credits", label: "Credits used", className: "text-right tabular-nums", render: (c) => n(c.stats.credits_used) },
        ]} />
    </>
  );
}

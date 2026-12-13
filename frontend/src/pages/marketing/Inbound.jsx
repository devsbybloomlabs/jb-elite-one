// MKT-02 inbound engagement (Bloom Connect lead capture and WhatsApp automation) and MKT-03 opened inside JB Elite.
import { Link } from "react-router-dom";
import { PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Status, label } from "@/components/biz";
import { useApi } from "@/lib/useApi";
import { timeAgo } from "@/lib/format";
import { CHANNEL_LABEL } from "./Campaigns";

export default function Inbound() {
  const { data, loading, error } = useApi("/marketing/inbound", { source: "bloomconnect" });
  return (
    <>
      <PageHeader title="Inbound" sub="Bloom Connect captures leads and messages (WhatsApp, web forms). Known customers sync to Deal Room; messages also reach The Desk." />
      {/* FLOW3-R1: one Connect embed (Deal Room > Connect); Spotlight links to it instead of a second embed with its own fallback */}
      <Link to="/sales/connect/chats" className="mb-5 flex items-center justify-between rounded-2xl bg-white/[0.04] p-4 text-sm hover:bg-white/[0.07]" data-testid="inbound-open-connect">
        <span><b className="text-white">Open the Connect inbox</b><span className="block text-white/55">Chats and contacts live in the Deal Room.</span></span>
        <span className="text-jb-soft">Open</span>
      </Link>
      <h2 className="mb-3 text-sm font-semibold text-white/70">Recent inbound</h2>
      <DataTable rows={data?.items} loading={loading} error={error} empty="No inbound yet."
        columns={[
          { key: "created_at", label: "When", className: "min-w-[96px]", render: (r) => <span className="whitespace-nowrap text-xs text-white/60">{timeAgo(r.created_at)}</span> },
          { key: "name", label: "From", render: (r) => (
            <div className="min-w-0"><p className="truncate">{r.name || r.email || r.phone}</p>
              <p className="truncate text-xs text-white/40">{r.email || r.phone}</p></div>) },
          { key: "channel", label: "Channel", render: (r) => CHANNEL_LABEL[r.channel] || label(r.channel) },
          { key: "text", label: "Message", render: (r) => <p className="max-w-md truncate text-white/70">{r.text || r.message}</p> },
          { key: "status", label: "Synced to", render: (r) => (r.customer_code
            ? <Link className="text-jb-soft hover:underline" to={`/sales/customers/${r.customer_code}`}>{r.customer_name || r.customer_code}</Link>
            : <Link className="hover:underline" to="/marketing/leads" aria-label={`Leads queue: ${r.name}`}><Status value={r.status} /></Link>) },
        ]} />
    </>
  );
}

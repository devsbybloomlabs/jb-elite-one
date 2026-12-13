/**
 * "Save to SharePoint" (P26D): copies a document into the company's SharePoint site and shows where it went. Renders
 * nothing unless an admin switched SharePoint on (Control Room > Integrations). `kind` is "quotation" (rendered on the
 * server) or "file" (an uploaded file's id); `links` are the links already kept on the record.
 */
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { CloudUpload, ExternalLink } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { Button } from "@/components/ui";

// FLOW3-15: asked on every mount (no module-level cache), so switching SharePoint on shows the button without a full reload
const isEnabled = () => api.get("/m365/sharepoint/status").then((r) => !!r.data.enabled).catch(() => false);

export default function SaveToSharePoint({ kind, id, links = [], onSaved }) {
  const [on, setOn] = useState(false);
  const [busy, setBusy] = useState(false);
  useEffect(() => { let live = true; isEnabled().then((v) => live && setOn(v)); return () => { live = false; }; }, []);
  if (!on) return null;
  const last = links[links.length - 1];
  const save = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/m365/sharepoint/save", { kind, id });
      toast.success("Saved to SharePoint", { action: { label: "Open", onClick: () => window.open(data.url, "_blank", "noopener") } });
      onSaved?.(data);
    } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  return (
    <>
      <Button variant="ghost" busy={busy} onClick={save} title={last ? "Replace the SharePoint copy with the current version" : "Copy this document into your SharePoint site"} data-testid="save-sharepoint"><CloudUpload size={14} /> SharePoint</Button>
      {last?.url && <a href={last.url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-9 items-center gap-1 text-xs text-jb-soft hover:underline" data-testid="sharepoint-link"><ExternalLink size={12} /> Saved copy</a>}
    </>
  );
}

// P26C: "Add MCP server" form for the MCP category of Integrations.
import { useState } from "react";
import { toast } from "sonner";
import { Plus } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { Button, Input } from "@/components/ui";
import RubberSegment from "@/components/ui/motion/RubberSegment";

export default function AddMcpServer({ onAdded }) {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ name: "", url: "", token: "", auth: "bearer", mode: "live" });
  const [busy, setBusy] = useState(false);
  const key = f.name.toLowerCase().replace(/[^a-z0-9]/g, "").slice(0, 16);
  const submit = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/admin/mcp/servers", { ...f, key });
      toast.success("Server added. Press Test to list its tools.");
      setOpen(false); setF({ name: "", url: "", token: "", auth: "bearer", mode: "live" });
      onAdded?.(data.card);
    } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  if (!open) return <Button variant="ghost" onClick={() => setOpen(true)} data-testid="mcp-add-open"><Plus size={16} aria-hidden /> Add MCP server</Button>;
  return (
    <div className="space-y-3 rounded-2xl border border-white/[0.05] bg-ink-800 p-4 sm:p-5" data-testid="mcp-add-form">
      <h3 className="text-base font-semibold">Add an MCP server</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Name" placeholder="For example: Shopify" value={f.name} maxLength={60} onChange={(e) => setF({ ...f, name: e.target.value })}
               hint={key ? `Its tools appear as ${key}.<tool>` : "Letters and digits make the tool prefix"} />
        <Input label="Server address" placeholder="https://example.com/mcp" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} disabled={f.mode === "mock"} />
        <Input label="Key or token (optional)" type="password" autoComplete="new-password" value={f.token} onChange={(e) => setF({ ...f, token: e.target.value })} disabled={f.mode === "mock"} />
        <div>
          <p className="mb-1.5 text-sm font-medium text-white/80">Sent as</p>
          <RubberSegment aria-label="How the key is sent" name="mcp-auth" value={f.auth} onChange={(v) => setF({ ...f, auth: v })} className="w-full"
                         items={[{ value: "bearer", label: "Bearer token" }, { value: "x-api-key", label: "X-API-Key" }]} />
        </div>
      </div>
      <div>
        <p className="mb-1.5 text-sm font-medium text-white/80">Mode</p>
        <RubberSegment aria-label="Mode" name="mcp-mode" value={f.mode} onChange={(v) => setF({ ...f, mode: v })} items={[{ value: "live", label: "Live" }, { value: "mock", label: "Demo (fake tools)" }]} />
      </div>
      <div className="flex gap-2">
        <Button onClick={submit} busy={busy} disabled={key.length < 2 || f.name.trim().length < 2 || (f.mode === "live" && !/^https?:\/\//.test(f.url))}>Add server</Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
      </div>
    </div>
  );
}

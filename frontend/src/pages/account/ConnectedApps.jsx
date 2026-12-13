/**
 * Connected apps (P26C), inside Account > Settings: personal access tokens for the JB Elite One MCP server, with
 * copy-paste setup for Claude, Bloom Connect's bot and Copilot Studio. A token acts as you, with your roles; it can be
 * read only or read and write, limited to some modules, and always expires. The full value is shown once, when it is made.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { Check, Copy, Plug, Trash2 } from "lucide-react";
import { API, api, errorText } from "@/lib/api";
import { timeAgo, fmtDate } from "@/lib/format";
import { Alert, Button, Input } from "@/components/ui";
import { SkeletonRows } from "@/components/ui/Skeleton";
import RubberSegment from "@/components/ui/motion/RubberSegment";
import { useConfirm } from "@/components/biz";
import { confirmItsYou, isReauthError, stepUpHeaders } from "@/lib/stepup";

const SCOPES = [{ value: "read", label: "Read only" }, { value: "write", label: "Read and write" }];
const EXPIRY = [{ value: "30", label: "30 days" }, { value: "90", label: "90 days" }, { value: "365", label: "1 year" }];
const APPS = [{ value: "claude", label: "Claude" }, { value: "connect", label: "Bloom Connect bot" }, { value: "copilot", label: "Copilot Studio" }];

function CopyBox({ text, label, mono = true, multiline = false }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1800); } catch { toast.error("Could not copy. Select the text and copy it."); }
  };
  return (
    <div className="flex items-start gap-2 rounded-xl bg-ink-900 p-2.5">
      <pre aria-label={label} className={`min-w-0 flex-1 overflow-x-auto whitespace-pre-wrap break-all text-[13px] leading-relaxed text-white/85 ${mono ? "font-mono" : ""} ${multiline ? "" : "py-1"}`}>{text}</pre>
      <button type="button" onClick={copy} aria-label={`Copy ${label}`}
              className="hit-44 grid h-8 w-8 shrink-0 place-items-center rounded-lg text-white/55 transition hover:bg-white/10 hover:text-white active:scale-95">
        {done ? <Check size={16} className="text-emerald-300" /> : <Copy size={16} />}
      </button>
    </div>
  );
}

function Guide({ app, url, token }) {
  const t = token || "YOUR_TOKEN";
  const claude = `claude mcp add --transport http jb-elite-one ${url} --header "Authorization: Bearer ${t}"`;
  const desktop = JSON.stringify({ mcpServers: { "jb-elite-one": { command: "npx", args: ["-y", "mcp-remote", url, "--header", `Authorization: Bearer ${t}`] } } }, null, 2);
  if (app === "claude") {
    return (
      <div className="space-y-3">
        <p className="text-sm text-white/65">In Claude Code, run:</p>
        <CopyBox label="Claude Code command" text={claude} />
        <p className="text-sm text-white/65">For Claude Desktop, add this under <span className="font-mono">mcpServers</span> in its config file:</p>
        <CopyBox label="Claude Desktop config" text={desktop} multiline />
      </div>
    );
  }
  if (app === "connect") {
    return (
      <ol className="list-decimal space-y-2.5 pl-5 text-sm leading-relaxed text-white/75">
        <li>In Bloom Connect, open <b>AI Studio</b>, then <b>MCP Servers</b>, and press <b>Add Server</b>.</li>
        <li>Name: <span className="font-mono">JB Elite One</span>. Server URL:<div className="mt-1.5"><CopyBox label="Server URL" text={url} /></div></li>
        <li>Authentication: API key / header. Header name <span className="font-mono">Authorization</span>, value:<div className="mt-1.5"><CopyBox label="Header value" text={`Bearer ${t}`} /></div></li>
        <li>Press <b>Test Connection</b>, then <b>Save</b>, then switch it on in the agent's <b>AI Abilities</b> tab.</li>
        <li className="text-white/55">A bot can use 40 tools in all, so limit the token to the modules it needs (for example Deal Room and Care Line), and keep it read only unless the bot must change records.</li>
      </ol>
    );
  }
  return (
    <ol className="list-decimal space-y-2.5 pl-5 text-sm leading-relaxed text-white/75">
      <li>In Copilot Studio, open your agent, then <b>Tools</b>, <b>Add a tool</b>, <b>Model Context Protocol</b>, <b>New</b>.</li>
      <li>Server URL:<div className="mt-1.5"><CopyBox label="Server URL" text={url} /></div></li>
      <li>Authentication: API key. Header name <span className="font-mono">Authorization</span>, value:<div className="mt-1.5"><CopyBox label="Header value" text={`Bearer ${t}`} /></div></li>
      <li>Create the connection, then add the server to the agent. The same token works for a Teams agent.</li>
    </ol>
  );
}

const STATUS = { active: "text-emerald-300", expired: "text-amber-300", revoked: "text-white/40" };

export default function ConnectedApps() {
  const [items, setItems] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const [form, setForm] = useState(null); // null = closed
  const [busy, setBusy] = useState(false);
  const [fresh, setFresh] = useState(null); // the token just made, with its value
  const [app, setApp] = useState("claude");
  const [confirmUi, ask] = useConfirm();
  const url = useMemo(() => new URL(`${API}/mcp`, window.location.origin).href, []);
  const load = useCallback(() => api.get("/mcp-tokens").then((r) => { setItems(r.data.items); setLoadError(null); }).catch((e) => setLoadError(errorText(e, "Could not load your tokens."))), []);
  useEffect(() => { load(); }, [load]);

  const make = async () => {
    setBusy(true);
    try {
      // P27 (SEC3-3): a token works from anywhere, so making one needs "Confirm it's you" (password or passkey)
      let step = await confirmItsYou({ purpose: "mcp_token", offlineLabel: false, title: "Confirm it's you", reason: "Before making a token that can use JB Elite One as you, confirm it's you." });
      if (!step) return;
      const body = { name: form.name.trim(), scope: form.scope, expires_days: Number(form.expiry), messages: form.scope === "write" && !!form.messages };
      let res;
      try { res = await api.post("/mcp-tokens", body, { headers: stepUpHeaders(step) }); } catch (e) {
        if (!isReauthError(e)) throw e;
        step = await confirmItsYou({ purpose: "mcp_token", offlineLabel: false, title: "Confirm it's you", reason: "That check expired. Confirm it's you again." });
        if (!step) return;
        res = await api.post("/mcp-tokens", body, { headers: stepUpHeaders(step) });
      }
      setFresh(res.data); setForm(null); load();
    } catch (e) { toast.error(errorText(e)); } finally { setBusy(false); }
  };
  const revoke = (t) => ask({ title: `Revoke ${t.name}?`, text: "Anything using this token stops working at once.", action: "Revoke token", keep: "Keep it", hold: true }, async () => {
    try { await api.delete(`/mcp-tokens/${t.id}`); toast.success("Token revoked"); if (fresh?.id === t.id) setFresh(null); load(); } catch (e) { toast.error(errorText(e)); }
  });
  const live = (items || []).filter((t) => t.status === "active").length;

  return (
    <div className="space-y-5" data-testid="connected-apps">
      {confirmUi}
      <p className="text-sm leading-relaxed text-white/65">
        Let another app, such as Claude, a Bloom Connect bot or a Copilot Studio agent, use JB Elite One as you (this uses MCP, the standard way apps give AI tools to work with other apps). It sees only what your roles allow, every call is logged, and you can revoke a token any time.
      </p>
      <div>
        <p className="mb-1.5 text-xs font-semibold uppercase tracking-[0.12em] text-white/45">Server address</p>
        <CopyBox label="MCP server address" text={url} />
      </div>

      {fresh && (
        <div className="space-y-2 rounded-2xl bg-jb/10 p-3.5" data-testid="mcp-token-fresh">
          <p className="text-sm font-semibold">Copy your token now. It is shown only once.</p>
          <CopyBox label="token" text={fresh.token} />
          <Button variant="ghost" onClick={() => setFresh(null)}>I have copied it</Button>
        </div>
      )}

      <div className="space-y-1">
        {loadError && <Alert action={<Button variant="ghost" onClick={load}>Try again</Button>}>{loadError}</Alert>}
        {items === null && !loadError && <SkeletonRows rows={2} />}
        {(items || []).filter((t) => t.status !== "revoked").map((t) => (
          <div key={t.id} className="flex items-center gap-3 rounded-xl px-1 py-2" data-testid="mcp-token-row">
            <Plug size={18} aria-hidden className="shrink-0 text-white/40" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-[14px] font-semibold">{t.name}
                <span className="ml-2 rounded-full bg-white/10 px-2 py-0.5 text-[11px] font-bold text-white/70">{t.scope === "write" ? "Read and write" : "Read only"}</span>
              </p>
              <p className="text-xs text-white/45">
                <span className="font-mono">{t.prefix}…</span> · <span className={STATUS[t.status]}>{t.status === "active" ? `expires ${fmtDate(t.expires_at)}` : "expired"}</span>
                {" · "}{t.last_used_at ? `used ${timeAgo(t.last_used_at)}` : "not used yet"}
              </p>
            </div>
            <button type="button" onClick={() => revoke(t)} aria-label={`Revoke ${t.name}`} className="hit-44 grid h-9 w-9 shrink-0 place-items-center rounded-full text-red-300 transition hover:bg-red-500/10 active:scale-95"><Trash2 size={16} /></button>
          </div>
        ))}
        {items && !loadError && live === 0 && !form && <p className="px-1 py-2 text-sm text-white/55">No tokens yet.</p>}
      </div>

      {form ? (
        <div className="space-y-3 rounded-2xl bg-ink-900/60 p-3.5">
          <Input label="Name" placeholder="For example: Claude on my laptop" value={form.name} maxLength={60} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <div>
            <p className="mb-1.5 text-sm font-medium text-white/80">What it may do</p>
            <RubberSegment aria-label="Token access" name="mcp-scope" value={form.scope} onChange={(v) => setForm({ ...form, scope: v, expiry: v === "write" && form.expiry === "365" ? "90" : form.expiry })} items={SCOPES} className="w-full" />
            {form.scope === "write" && <p className="mt-1.5 text-xs text-amber-300">The app can create and change records as you. Most apps ask before they do. Read and write tokens last at most 90 days.</p>}
            {form.scope === "write" && (
              <label className="mt-2 flex items-start gap-2 text-sm text-white/75">
                <input type="checkbox" className="mt-0.5 accent-jb" checked={!!form.messages} onChange={(e) => setForm({ ...form, messages: e.target.checked })} data-testid="mcp-token-messages" />
                <span>May send messages to customers (WhatsApp, email replies, quotations). Leave this off unless the app needs it.</span>
              </label>
            )}
          </div>
          <div>
            <p className="mb-1.5 text-sm font-medium text-white/80">Expires after</p>
            <RubberSegment aria-label="Token expiry" name="mcp-expiry" value={form.expiry} onChange={(v) => setForm({ ...form, expiry: v })} items={form.scope === "write" ? EXPIRY.filter((x) => x.value !== "365") : EXPIRY} className="w-full" />
          </div>
          <div className="flex gap-2">
            <Button onClick={make} busy={busy} disabled={form.name.trim().length < 2} data-testid="mcp-token-make">Make token</Button>
            <Button variant="ghost" onClick={() => setForm(null)}>Cancel</Button>
          </div>
        </div>
      ) : <Button variant="ghost" onClick={() => setForm({ name: "", scope: "read", expiry: "90" })} data-testid="mcp-token-new"><Plug size={16} aria-hidden /> Make a token</Button>}

      <div className="space-y-3 border-t border-white/[0.06] pt-4">
        <p className="text-xs font-semibold uppercase tracking-[0.12em] text-white/45">Connect an app</p>
        <RubberSegment aria-label="App to connect" name="mcp-app" value={app} onChange={setApp} items={APPS} fit className="w-full" />
        <Guide app={app} url={url} token={fresh?.token} />
        {!fresh && <p className="text-xs text-white/45">Make a token above and it fills in here for you.</p>}
      </div>
    </div>
  );
}

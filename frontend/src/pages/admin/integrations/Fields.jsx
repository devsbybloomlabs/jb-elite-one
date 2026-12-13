import { useState } from "react";
import { toast } from "sonner";
import { Activity, CheckCircle2, CircleAlert, CircleDashed, Eye, EyeOff, KeyRound, Loader2, Save, Wand2, Webhook } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui";
import { useConfirm } from "@/components/biz";
import { Chip, bugsmashOn } from "./status";

const INPUT = "h-11 w-full rounded-xl border border-transparent bg-ink-900 px-3.5 text-sm text-white placeholder:text-white/35 transition focus-visible:border-jb focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb/30 disabled:opacity-60 [&:-webkit-autofill]:[-webkit-text-fill-color:rgb(var(--fg))] [&:-webkit-autofill]:shadow-[inset_0_0_0_1000px_rgb(var(--ink-900))]";

const randomSecret = () => {
  const bytes = new Uint8Array(24);
  crypto.getRandomValues(bytes);
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
};

/** "Saved here · 1824•••••7a49" or "From server env · …", the way Bloom One shows where a value lives. */
function Where({ f }) {
  if (!f.set) return null;
  const shown = f.secret ? ` · ${f.masked}` : "";
  return f.source === "saved"
    ? <span className="shrink-0 text-xs font-medium text-emerald-300">{`Saved here${shown}`}</span>
    : <span className="shrink-0 text-xs font-medium text-white/50">{`From server env${shown}`}</span>;
}

function Segmented({ f, value, onChange, disabled }) {
  return (
    <div role="radiogroup" aria-label={f.label} className="inline-flex rounded-xl bg-ink-900 p-1">
      {f.choices.map((c) => (
        <button key={c} type="button" role="radio" aria-checked={value === c} disabled={disabled} onClick={() => onChange(c)}
                className={cn("rounded-lg px-3.5 py-1.5 text-sm font-medium capitalize transition active:scale-[0.97]",
                  value === c ? "bg-ink-600 text-white" : "text-white/50 hover:text-white")}>
          {c}
        </button>
      ))}
    </div>
  );
}

function SecretInput({ f, value, onChange, id }) {
  const [show, setShow] = useState(false);
  const EyeIcon = show ? EyeOff : Eye;
  return (
    <div className="relative">
      <input id={id} type={show ? "text" : "password"} value={value} onChange={(e) => onChange(e.target.value)}
             placeholder={f.set ? "Saved. Paste a new value to replace it" : f.placeholder || "Paste here"}
             autoComplete="new-password" autoCapitalize="off" spellCheck={false} data-1p-ignore data-lpignore="true"
             className={cn(INPUT, "font-mono", f.generate ? "pr-[5.5rem]" : "pr-11")} />
      <div className="absolute inset-y-0 right-1.5 flex items-center gap-0.5">
        {f.generate && (
          <button type="button" aria-label={`Generate a random ${f.label}`} title="Generate a random value"
                  onClick={() => { onChange(randomSecret()); setShow(true); }}
                  className="grid h-8 w-8 place-items-center rounded-lg text-white/45 transition hover:bg-white/10 hover:text-white">
            <Wand2 size={16} />
          </button>
        )}
        <button type="button" aria-label={show ? `Hide ${f.label}` : `Show ${f.label}`} aria-pressed={show} onClick={() => setShow((v) => !v)}
                className="grid h-8 w-8 place-items-center rounded-lg text-white/45 transition hover:bg-white/10 hover:text-white">
          <EyeIcon size={16} />
        </button>
      </div>
    </div>
  );
}

function FieldRow({ f, it, draft, setDraft, onClear, clearing }) {
  const id = `${it.key}-${f.name}`;
  const [confirm, setConfirm] = useState(false);
  const value = draft[f.name];
  const set = (v) => setDraft((d) => ({ ...d, [f.name]: v }));

  if (f.readonly) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-xl bg-ink-900 px-3.5 py-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-white">{f.label}</p>
          <p className="mt-0.5 text-xs text-white/45">{f.help}</p>
        </div>
        <span className={cn("shrink-0 rounded-full px-2.5 py-0.5 text-xs font-semibold", f.set ? "bg-emerald-500/15 text-emerald-300" : "bg-white/10 text-white/60")}>
          {f.set ? "Set" : "Not set"}
        </span>
      </div>
    );
  }

  const current = f.kind === "choice" ? (value ?? (f.value || f.default || f.choices[0])) : (value ?? (f.secret ? "" : f.value ?? ""));
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-sm font-semibold text-white">
          {f.label}{f.optional && <span className="ml-1.5 text-xs font-normal text-white/40">Optional</span>}
        </label>
        <Where f={f} />
      </div>
      {f.kind === "choice" ? (
        <Segmented f={f} value={current} onChange={set} />
      ) : f.secret ? (
        <SecretInput f={f} id={id} value={current} onChange={set} />
      ) : (
        <input id={id} type={f.kind === "number" ? "text" : f.kind === "url" ? "url" : "text"} inputMode={f.kind === "number" ? "numeric" : undefined}
               value={current} onChange={(e) => set(e.target.value)} placeholder={f.placeholder || f.default}
               autoComplete="off" autoCapitalize="off" spellCheck={false} className={cn(INPUT, f.kind === "url" && "font-mono")} />
      )}
      {f.help && <p className="mt-1.5 text-xs leading-relaxed text-white/45">{f.help}</p>}
      {f.source === "saved" && (
        <div className="mt-1.5 text-xs">
          {!confirm ? (
            <button type="button" onClick={() => setConfirm(true)} disabled={clearing}
                    className="text-white/45 underline-offset-2 transition hover:text-white hover:underline">Clear saved value</button>
          ) : (
            <span className="inline-flex items-center gap-3 text-white/60">
              Remove it and fall back to the server setting?
              <button type="button" onClick={() => { setConfirm(false); onClear(f.name); }} className="font-semibold text-red-300 hover:underline">Clear</button>
              <button type="button" onClick={() => setConfirm(false)} className="text-white/45 hover:text-white">Keep</button>
            </span>
          )}
        </div>
      )}
    </div>
  );
}

/** Shows a test result under the buttons. */
function Result({ r }) {
  if (!r) return null;
  const tone = r.skipped ? "amber" : r.ok ? "green" : "red";
  const label = r.skipped ? "Not set up yet" : r.ok ? (r.mock ? "Passed (mock)" : "Passed") : "Failed";
  const box = { green: "bg-emerald-500/10", amber: "bg-amber-400/10", red: "bg-red-500/10" }[tone];
  return (
    <div role="status" data-testid="integration-result" className={cn("mt-4 rounded-xl px-3.5 py-3 animate-in fade-in slide-in-from-top-1 duration-200", box)}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Chip status={{ label, tone, Icon: r.skipped ? CircleDashed : r.ok ? CheckCircle2 : CircleAlert }} />
        <span className="text-xs text-white/45">{r.latency_ms} ms · {timeAgo(r.at)}</span>
      </div>
      <p className={cn("mt-2 text-sm leading-relaxed", r.ok ? "text-white/70" : "text-white/80")}>{r.detail}</p>
    </div>
  );
}

function FrontendEnv({ it }) {
  const env = process.env;
  return (
    <div className="space-y-2">
      {it.frontend_env.map((name) => {
        const v = env[name];
        return (
          <div key={name} className="flex items-center justify-between gap-3 rounded-xl bg-ink-900 px-3.5 py-3">
            <code className="truncate text-xs text-white/70">{name}</code>
            <span className={cn("shrink-0 text-xs font-semibold", v ? "text-emerald-300" : "text-white/45")}>{v || "not set"}</span>
          </div>
        );
      })}
      <p className="text-xs text-white/45">Read-only: these are baked into the web build.{bugsmashOn() ? " The widget is on for this build." : " The widget is off for this build."}</p>
    </div>
  );
}

/** The right-hand side of an open card: the fields, Save and Test, and the inline result. */
export default function Fields({ it, onStatus, testBusy, onTest, result, setResult }) {
  const [draft, setDraft] = useState({});
  const [saving, setSaving] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [saved, setSaved] = useState(false);

  const editable = it.fields.filter((f) => !f.readonly);
  const dirty = editable.some((f) => {
    const v = draft[f.name];
    if (v === undefined) return false;
    return f.secret ? v.trim() !== "" : v.trim() !== (f.value ?? "").trim();
  });

  const save = async () => {
    const values = {};
    editable.forEach((f) => {
      const v = draft[f.name];
      if (v === undefined) return;
      if (f.secret ? v.trim() !== "" : v.trim() !== (f.value ?? "").trim()) values[f.name] = v.trim();
    });
    setSaving(true);
    try {
      const { data } = await api.put(`/admin/integrations/${it.key}/settings`, { values });
      onStatus(data.status);
      setDraft({});
      setSaved(true);
      setResult(null);
      toast.success(`${it.name} saved`, { description: "It takes effect within a few seconds. Press Test to check it." });
    } catch (e) {
      toast.error("Could not save", { description: errorText(e) });
    } finally {
      setSaving(false);
    }
  };

  const clear = async (name) => {
    setClearing(true);
    try {
      const { data } = await api.put(`/admin/integrations/${it.key}/settings`, { values: {}, clear: [name] });
      onStatus(data.status);
      setDraft((d) => { const n = { ...d }; delete n[name]; return n; });
      setSaved(false);
      toast.success("Saved value cleared", { description: "The server setting is used again." });
    } catch (e) {
      toast.error("Could not clear", { description: errorText(e) });
    } finally {
      setClearing(false);
    }
  };

  const [generating, setGenerating] = useState(false);
  const [confirmUi, ask] = useConfirm();
  const generateKeys = () => (it.fields.some((f) => f.set)
    ? ask({ title: "Replace the saved keys?", text: "Everyone will be asked to allow notifications again.", action: "Replace keys", hold: true }, makeKeys)
    : makeKeys());
  const makeKeys = async () => {
    setGenerating(true);
    try {
      const { data } = await api.post("/admin/integrations/web_push/generate-keys");
      onStatus(data.status);
      setDraft({});
      setResult(null);
      toast.success("Web push keys saved", { description: "Press Test to check them." });
    } catch (e) {
      toast.error("Could not generate keys", { description: errorText(e) });
    } finally {
      setGenerating(false);
    }
  };

  // P26B: Bloom Connect creates its webhook subscription for us and keeps the signing secret
  const [registering, setRegistering] = useState(false);
  const registerHook = async () => {
    setRegistering(true);
    try {
      const { data } = await api.post("/connect/webhook/register");
      const st = await api.get(`/admin/integrations/${it.key}`);
      onStatus(st.data);
      setResult(null);
      if (data.mode === "mock") toast.info("Demo mode: nothing was registered in Connect", { description: data.note });  // FLOW3-12
      else toast.success("Webhook registered", { description: `Connect now sends events to ${data.url}. Press Test to check it.` });
    } catch (e) {
      toast.error("Could not register the webhook", { description: errorText(e) });
    } finally {
      setRegistering(false);
    }
  };

  const modeField = it.fields.find((f) => f.kind === "choice" && !f.readonly);
  const modeNow = modeField && (draft[modeField.name] ?? (modeField.value || modeField.default));
  const goLive = modeField?.choices[modeField.choices.length - 1];
  const hint = !dirty && modeField && modeNow === modeField.choices[0] && it.fields_total > 0 && it.fields_saved === it.fields_total && goLive !== modeNow
    ? `Everything is saved, but ${modeField.label} is still ${modeNow}. Switch it to ${goLive} and press Save to go live.` : null;

  return (
    <div>
      {confirmUi}
      {it.frontend_env?.length ? <FrontendEnv it={it} /> : (
        <div className="space-y-5">
          {it.fields.length === 0 && <p className="text-sm text-white/55">Nothing to enter here. You can still press Test.</p>}
          {it.fields.map((f) => (
            <FieldRow key={f.name} f={f} it={it} draft={draft} setDraft={(fn) => { setSaved(false); setDraft(fn); }} onClear={clear} clearing={clearing} />
          ))}
        </div>
      )}
      {hint && <p className="mt-4 rounded-xl bg-jb/10 px-3.5 py-2.5 text-sm text-jb-soft">{hint}</p>}
      <div className="mt-5 flex flex-wrap items-center gap-2">
        {editable.length > 0 && (
          <Button onClick={save} disabled={!dirty} busy={saving}>{!saving && <Save size={16} />}Save</Button>
        )}
        {it.key === "web_push" && (
          <Button variant="ghost" onClick={generateKeys} disabled={generating} data-testid="generate-vapid">
            {generating ? <Loader2 size={16} className="animate-spin" /> : <KeyRound size={16} />}{it.fields.some((f) => f.set) ? "Generate new keys" : "Generate keys"}
          </Button>
        )}
        {it.key === "bloom_connect_api" && (
          <Button variant="ghost" onClick={registerHook} disabled={registering} data-testid="register-connect-webhook">
            {registering ? <Loader2 size={16} className="animate-spin" /> : <Webhook size={16} />}Register webhook
          </Button>
        )}
        {!it.frontend_env?.length && (
          <Button variant="ghost" onClick={() => onTest(it)} disabled={testBusy}>
            {testBusy ? <Loader2 size={16} className="animate-spin" /> : <Activity size={16} />}Test
          </Button>
        )}
        {saved && !dirty && <span className="text-xs text-emerald-300">Saved. Press Test to check it.</span>}
      </div>
      <Result r={result} />
    </div>
  );
}

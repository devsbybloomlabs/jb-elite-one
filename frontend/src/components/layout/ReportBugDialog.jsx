import { useEffect, useMemo, useState } from "react";
import { Crosshair, X } from "lucide-react";
import { toast } from "sonner";
import { FileInput, FormDialog, TextArea } from "@/components/biz";
import { Alert, Button } from "@/components/ui";
import { api } from "@/lib/api";
import { REPORT_TYPES, pinWithText, reportText, resolveVersion, sendErrorMessage, sendReport, widgetReady } from "@/lib/bugsmash";
import { roleLabel } from "@/lib/format";

const MAX_BYTES = 10 * 1024 * 1024;

// App release from /api/health, fetched once per session for the context line.
let releasePromise = null;
const appRelease = () => {
  if (!releasePromise) releasePromise = api.get("/health").then((r) => r.data?.release || "").catch(() => "");
  return releasePromise;
};

function browserName() {
  const ua = navigator.userAgent;
  const m = ua.match(/(Edg|Firefox|Chrome|Safari)\/(\d+)/);
  const name = m ? { Edg: "Edge", Firefox: "Firefox", Chrome: "Chrome", Safari: "Safari" }[m[1]] : "Browser";
  return m ? `${name} ${m[2]}` : name;
}

// The open dialog's portal (overlay + content), so the page snapshot shows the page, not this form.
function dialogNodes() {
  return Array.from(document.querySelectorAll('[role="dialog"]'))
    .map((el) => { let n = el; while (n.parentElement && n.parentElement !== document.body) n = n.parentElement; return n; })
    .filter((n) => n.parentElement === document.body);
}

/** Three plain segments; native radios so arrow keys and screen readers work without extra code. */
function TypePicker({ value, onChange }) {
  return (
    <fieldset>
      <legend className="mb-1.5 text-xs font-semibold text-white/60">What kind of report?</legend>
      <div className="grid grid-cols-3 gap-1 rounded-xl bg-ink-900 p-1">
        {REPORT_TYPES.map((t) => (
          <label key={t.value}
                 className={`cursor-pointer rounded-lg px-2 py-2 text-center text-sm font-semibold transition-colors has-[:focus-visible]:ring-2 has-[:focus-visible]:ring-jb ${
                   value === t.value ? "bg-jb text-black" : "text-white/60 hover:bg-white/[0.06] hover:text-white"}`}>
            <input type="radio" name="report-type" value={t.value} checked={value === t.value}
                   onChange={() => onChange(t.value)} className="sr-only" />
            {t.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/**
 * Report a bug: a short form first. "Send report" posts it to BugSmash as a page-level comment;
 * "Point at it on the page" closes the form and starts BugSmash pin mode with the text pre-filled.
 */
export default function ReportBugDialog({ open, onOpenChange, user }) {
  const [type, setType] = useState("broken");
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [fileKey, setFileKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [state, setState] = useState({ paused: false, canPin: false, checked: false });

  // On open: is the round paused, and has the widget loaded (needed to pin)?
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    setError("");
    setState({ paused: false, canPin: widgetReady(), checked: false });
    resolveVersion()
      .then((v) => live && setState({ paused: v.paused, canPin: widgetReady(), checked: true }))
      .catch(() => live && setState({ paused: false, canPin: widgetReady(), checked: true }));
    return () => { live = false; };
  }, [open]);

  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);

  const pickFile = (f) => {
    if (f && (!f.type.startsWith("image/") || f.size > MAX_BYTES)) {
      setError("Screenshots must be an image under 10 MB.");
      setFileKey((k) => k + 1);
      return;
    }
    setError("");
    setFile(f);
  };
  const clearFile = () => { setFile(null); setFileKey((k) => k + 1); };
  const onPaste = (e) => {
    const img = [...(e.clipboardData?.files || [])].find((f) => f.type.startsWith("image/"));
    if (img) { e.preventDefault(); pickFile(img); }
  };

  const reset = () => { setType("broken"); setText(""); clearFile(); setError(""); };

  const submit = async () => {
    if (!text.trim() || busy) return;
    setBusy(true);
    setError("");
    try {
      const release = await appRelease();
      const roles = (user?.role_ids || []).map(roleLabel).join(", ");
      const context = [roles && `Role: ${roles}`, release && `Release: ${release}`, browserName()].filter(Boolean).join(" · ");
      await sendReport({ type, text, file, user, context, exclude: dialogNodes() });
      toast.success("Report sent. Thanks.");
      reset();
      onOpenChange(false);
    } catch (e) {
      console.error("Report a bug failed", e);
      setError(sendErrorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const pin = () => {
    const prefill = text.trim() ? reportText({ type, text }) : "";
    onOpenChange(false);
    // Let the dialog's close (focus return, overlay removal) finish before the widget takes the page.
    setTimeout(() => {
      const r = pinWithText(prefill);
      if (r === "opened") { toast("Click the spot that's wrong. Esc to cancel."); reset(); }
      else if (r === "paused") toast.info("Feedback is paused for this review round.");
      else toast.error("The pointer tool hasn't loaded yet. Send the report instead.");
    }, 150);
  };

  const pinButton = (
    <Button type="button" variant="ghost" onClick={pin} disabled={state.paused || !state.canPin}
            title={state.canPin ? "Close this and click the spot on the page" : state.checked ? "The pointer tool didn't load on this page" : "The pointer tool is still loading"}>
      <Crosshair size={16} /> Point at it on the page
    </Button>
  );

  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Report a bug"
                description="Tell us what went wrong. We'll attach a snapshot of this screen, its address, your name and your browser."
                onSubmit={submit} submitLabel="Send report" busy={busy}
                submitDisabled={!text.trim() || state.paused} secondaryAction={pinButton}>
      <div className="space-y-4" onPaste={onPaste}>
        {state.paused && <Alert kind="info">Feedback is paused for this review round.</Alert>}
        <TypePicker value={type} onChange={setType} />
        <TextArea label="What happened?" id="report-text" rows={4} required autoFocus value={text}
                  onChange={(e) => setText(e.target.value)} placeholder="What you did, and what happened instead" />
        {preview ? (
          <div className="flex items-center gap-3">
            <img src={preview} alt="Screenshot to attach" className="h-16 w-24 rounded-lg object-cover" />
            <span className="min-w-0 flex-1 truncate text-sm text-white/70">{file.name || "Pasted screenshot"}</span>
            <Button type="button" variant="ghost" onClick={clearFile} aria-label="Remove screenshot"><X size={15} /> Remove</Button>
          </div>
        ) : (
          <div>
            <FileInput key={fileKey} label="Screenshot (optional)" accept="image/*" onChange={pickFile} />
            <p className="mt-1 text-xs text-white/40">Or paste one here with {/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘V" : "Ctrl V"}.</p>
          </div>
        )}
        {state.checked && !state.canPin && !state.paused && (
          <Alert kind="info">Pointing at the page isn't available here right now (BugSmash's tool didn't load). You can still send the report.</Alert>
        )}
        {error && <Alert>{error}</Alert>}
      </div>
    </FormDialog>
  );
}

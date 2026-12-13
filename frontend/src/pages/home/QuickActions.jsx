/**
 * The Home shortcuts (P17B): Task, Event, Expenses and Templates open in place, as a bottom sheet on the phone and a
 * dialog on the desktop, with the same forms the pages use. Closing or saving leaves you on the feed; a toast names
 * what was created and links to it. Nothing navigates unless the person taps that link.
 */
import { useCallback, useMemo, useState } from "react";
import { useAuth } from "@/lib/auth";
import { useClock } from "@/lib/clock";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { NewTask } from "@/pages/comms/Tasks";
import { PlanVisit } from "@/pages/field/Visits";
import { ClaimForm } from "@/pages/expenses/NewClaim";

const FORM_ID = "home-claim-form";

/** The Home shortcuts in Squadzip's order and words: Templates, Task, Event, Expense Report, Attendance. */
export function useShortcuts(open) {
  const { can } = useAuth();
  const { state, begin } = useClock();
  const inNow = !!state?.time_in && !state?.time_out;
  const attendance = !!state?.has_employee && state.status !== "leave" && !state.time_out;
  return useMemo(() => [
    { label: "Templates", run: () => open("templates") },
    can("comms") && { label: "Task", run: () => open("task") },
    can("field") && { label: "Event", run: () => open("event") },
    can("expenses") && { label: "Expense Report", run: () => open("expense") },
    attendance && { label: "Attendance", run: () => begin(inNow ? "out" : "in") },
  ].filter(Boolean), [can, open, attendance, inNow, begin]);
}

export function useQuickActions({ templates = [], recent = [], onTemplate, onChanged }) {
  const nav = useNavigate();
  const [find, setFind] = useState("");
  const needle = find.trim().toLowerCase();
  const shown = useMemo(() => {
    const hit = (t) => !needle || `${t.label} ${t.tag}`.toLowerCase().includes(needle);
    const rec = recent.map((k) => templates.find((t) => t.key === k)).filter(Boolean);
    const seen = new Set(rec.map((t) => t.key));
    return { rec: needle ? [] : rec, rest: templates.filter((t) => !seen.has(t.key) || needle).filter(hit) };
  }, [templates, recent, needle]);
  const [kind, setKind] = useState(null);
  const [claimBusy, setClaimBusy] = useState(false);
  const close = useCallback((o) => { if (o === false || o === undefined) setKind(null); }, []);
  const made = (message, to, label = "View") => {
    toast.success(message, { action: { label, onClick: () => nav(to) } });
    onChanged?.();
  };

  const ui = (
    <>
      <NewTask open={kind === "task"} onOpenChange={close} onSaved={(t) => made("Task added", "/comms/tasks")} />
      <PlanVisit open={kind === "event"} onOpenChange={close} onCreated={(v) => made("Visit planned", v?.id ? `/field/visits/${v.id}` : "/field")} />
      <AdaptiveSheet open={kind === "expense"} onOpenChange={close} title="New expense claim"
        description="Take a photo of the receipt. The AI reads it, then you check the figures."
        footer={(
          <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row-reverse">
            <Button type="submit" form={FORM_ID} busy={claimBusy} className="h-12 w-full text-[16px] sm:h-auto sm:w-auto sm:text-sm">Submit for approval</Button>
            <Button type="submit" form={FORM_ID} variant="ghost" data-draft="1" disabled={claimBusy} className="w-full sm:w-auto">Save draft</Button>
          </div>
        )}>
        <ClaimForm stacked formId={FORM_ID} onBusy={setClaimBusy}
          onSaved={(c, submitted) => { setKind(null); if (!c) made("Saved on this device. The claim sends when you are back online.", "/expenses", "My claims"); else made(submitted ? "Claim sent for approval" : "Draft saved", `/expenses/claims/${c.id}`, "Open claim"); }} />
      </AdaptiveSheet>
      <AdaptiveSheet open={kind === "templates"} onOpenChange={close} title="Report templates"
        description="A two-minute report for your team. Ticked options become ziptags.">
        <input type="search" value={find} onChange={(e) => setFind(e.target.value)} aria-label="Search templates" placeholder="Search templates"
          className="mb-3 h-11 w-full rounded-full bg-ink-700 px-4 text-[15px] text-white placeholder:text-white/50 focus:outline-none focus:ring-2 focus:ring-jb" />
        {[["Recently used", shown.rec], [shown.rec.length ? "All templates" : "", shown.rest]].map(([title, list]) => list.length > 0 && (
          <section key={title || "all"} aria-label={title || "Templates"}>
            {title && <h3 className="mb-1.5 mt-1 text-[13px] font-semibold uppercase tracking-wide text-white/55">{title}</h3>}
            <ul className="mb-3 grid gap-2">
              {list.map((x) => (
                <li key={x.key}>
                  <button type="button" onClick={() => { setKind(null); setFind(""); onTemplate?.(x.key); }}
                    className="flex min-h-14 w-full items-center justify-between rounded-2xl bg-ink-700 px-4 py-3.5 text-left transition active:scale-[0.98]">
                    <span className="text-[16px] font-semibold text-white">{x.label}</span>
                    <span className="text-[13px] font-medium text-jb-soft">#{x.tag}</span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        ))}
        {!templates.length && <p className="py-4 text-[14px] text-white/60">No templates yet.</p>}
        {templates.length > 0 && !shown.rec.length && !shown.rest.length && <p className="py-3 text-[14px] text-white/60">No template matches "{find}".</p>}
        <Link to="/templates" onClick={() => setKind(null)} className="mb-2 inline-block min-h-11 py-2 text-[14px] font-semibold text-jb-soft hover:underline">All templates, with search and recently used</Link>
      </AdaptiveSheet>
    </>
  );
  return { open: setKind, ui };
}

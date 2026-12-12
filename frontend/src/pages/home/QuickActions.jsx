/**
 * The Home shortcuts (P17B): Task, Event, Expenses and Templates open in place, as a bottom sheet on the phone and a
 * dialog on the desktop, with the same forms the pages use. Closing or saving leaves you on the feed; a toast names
 * what was created and links to it. Nothing navigates unless the person taps that link.
 */
import { useCallback, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { Button } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { NewTask } from "@/pages/comms/Tasks";
import { PlanVisit } from "@/pages/field/Visits";
import { ClaimForm } from "@/pages/expenses/NewClaim";

const FORM_ID = "home-claim-form";

export function useQuickActions({ templates = [], onTemplate, onChanged }) {
  const nav = useNavigate();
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
        <ul className="grid gap-2 pb-2">
          {templates.map((x) => (
            <li key={x.key}>
              <button type="button" onClick={() => { setKind(null); onTemplate?.(x.key); }}
                className="flex min-h-14 w-full items-center justify-between rounded-2xl bg-ink-700 px-4 py-3.5 text-left transition active:scale-[0.98]">
                <span className="text-[16px] font-semibold text-white">{x.label}</span>
                <span className="text-[13px] font-medium text-jb-soft">#{x.tag}</span>
              </button>
            </li>
          ))}
          {!templates.length && <li className="py-4 text-[14px] text-white/60">No templates yet.</li>}
        </ul>
        <Link to="/templates" onClick={() => setKind(null)} className="mb-2 inline-block min-h-11 py-2 text-[14px] font-semibold text-jb-soft hover:underline">All templates, with search and recently used</Link>
      </AdaptiveSheet>
    </>
  );
  return { open: setKind, ui };
}

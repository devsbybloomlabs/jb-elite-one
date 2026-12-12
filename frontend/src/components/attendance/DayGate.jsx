/**
 * P23 SOP JBE-ADM-008: the two checks around the clock. Both are soft: they say what the SOP asks and let the person go on.
 *
 * - "plan": before clocking in with no submitted itinerary today (rule `sop_day.itinerary_first` = nudge): Plan my day
 *   opens /itinerary; Clock in anyway goes on (the attendance row keeps that the plan was not in).
 * - "eod": before clocking out (rule `sop_day.eod_check`): what is left today (itinerary, tasks due, stories, reports,
 *   deals), each with a link to finish it; Clock out goes on, and the gaps are kept on the attendance row.
 */
import { Link, useNavigate } from "react-router-dom";
import { CalendarCheck, Check, CircleAlert } from "lucide-react";
import { Button } from "@/components/ui";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { useApi } from "@/lib/useApi";

function EodList({ onLeave }) {
  const { data, error } = useApi("/itinerary/eod");
  if (error) return <p className="text-[14px] text-white/65">The end-of-day list could not load. You can still clock out.</p>;
  if (!data) return <p className="text-[14px] text-white/65">Checking your day</p>;
  return (
    <ul className="grid gap-2" data-testid="eod-list">
      {data.items.map((r) => (
        <li key={r.key} className="flex gap-3 rounded-xl bg-inset p-3" data-ok={r.ok}>
          <span className={`mt-0.5 grid h-6 w-6 shrink-0 place-items-center rounded-full ${r.ok ? "bg-jb/20 text-jb" : "bg-amber-400/15 text-amber-300"}`}>
            {r.ok ? <Check size={15} aria-hidden /> : <CircleAlert size={15} aria-hidden />}
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-[15px] font-semibold text-white">{r.label}</p>
            <p className="text-[13.5px] text-white/65">{r.detail}</p>
            {!r.ok && r.items?.length > 0 && (
              <ul className="mt-1 list-disc pl-5 text-[13px] text-white/60">
                {r.items.map((i) => <li key={i.id} className="truncate">{i.title}</li>)}
              </ul>
            )}
            {!r.ok && <Link to={r.link} onClick={onLeave} className="mt-1 inline-block min-h-9 py-1 text-[14px] font-semibold text-jb-soft hover:underline">{r.action}</Link>}
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function DayGate({ gate, onClose, onContinue }) {
  const navigate = useNavigate();
  const open = !!gate;
  const plan = gate?.type === "plan";
  return (
    <AdaptiveSheet open={open} onOpenChange={(o) => !o && onClose()}
      title={plan ? "Plan your day first" : "Before you clock out"}
      description={plan ? "Your itinerary for today is not submitted yet. The company process is to plan the day, then clock in."
        : "Check that today's work is updated. You can still clock out; anything left shows for your manager."}
      footer={(
        <div className="flex flex-col gap-2">
          {plan ? (
            <>
              <Button type="button" onClick={() => { onClose(); navigate("/itinerary"); }} className="h-12 w-full text-[16px]" data-testid="plan-first"><CalendarCheck size={17} aria-hidden /> Plan my day</Button>
              <Button type="button" variant="ghost" onClick={onContinue} className="w-full" data-testid="clock-anyway">Clock in anyway</Button>
            </>
          ) : (
            <>
              <Button type="button" onClick={onContinue} className="h-12 w-full text-[16px]" data-testid="eod-clock-out">Clock out</Button>
              <Button type="button" variant="ghost" onClick={onClose} className="w-full">Not yet</Button>
            </>
          )}
        </div>
      )}>
      <div className="pb-4">
        {plan ? (
          <p className="text-[14px] leading-relaxed text-white/75">
            {gate?.items ? `You have ${gate.items} item${gate.items === 1 ? "" : "s"} for today. Review and submit them on the itinerary page.`
              : "Add today's customer visits, meetings and other work with where and when, then submit."}
          </p>
        ) : <EodList onLeave={onClose} />}
      </div>
    </AdaptiveSheet>
  );
}

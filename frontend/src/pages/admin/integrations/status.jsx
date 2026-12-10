import { CheckCircle2, CircleAlert, CircleDashed, FlaskConical, Info, TriangleAlert } from "lucide-react";
import { cn } from "@/lib/utils";
import StatusMark from "@/components/ui/motion/StatusMark";

const TONE = {
  green: "bg-emerald-500/15 text-emerald-300",
  blue: "bg-jb/15 text-jb-soft",
  red: "bg-red-500/15 text-red-300",
  amber: "bg-amber-400/15 text-amber-300",
  neutral: "bg-white/10 text-white/65",
};

/** BugSmash is switched on in the web build, so the browser (not the server) knows whether it is on. */
export const bugsmashOn = () => process.env.REACT_APP_BUGSMASH_ENABLED === "true" && !!process.env.REACT_APP_BUGSMASH_PROJECT_ID;

/** The one status shown on a card: { key, label, tone, Icon, note }. */
export function statusOf(it) {
  if (it.frontend_env?.length) {
    return bugsmashOn()
      ? { key: "on", label: "Enabled", tone: "green", Icon: CheckCircle2, note: "switched on in this build" }
      : { key: "optional", label: "Optional", tone: "neutral", Icon: Info, note: "off in this build" };
  }
  const last = it.last_check;
  switch (it.health) {
    case "healthy": return { key: "ok", label: "Connected", tone: "green", Icon: CheckCircle2, note: "last test passed" };
    case "mock": return { key: "mock", label: "Mock", tone: "blue", Icon: FlaskConical, note: "built-in stand-in, no outside service" };
    case "failing": return { key: "fail", label: "Failing", tone: "red", Icon: CircleAlert, note: "last test failed" };
    case "degraded": return { key: "fail", label: "Check failed", tone: "amber", Icon: TriangleAlert, note: "last test failed" };
    case "unknown": return { key: "untested", label: "Not tested yet", tone: "amber", Icon: CircleDashed, note: "press Test to check it" };
    default:
      return it.optional
        ? { key: "optional", label: "Optional", tone: "neutral", Icon: Info, note: last ? null : "not needed to run the app" }
        : { key: "setup", label: "Not set up", tone: "neutral", Icon: CircleDashed, note: null };
  }
}

// P21 H2: health as a Status Mark (a drawn tick when connected, a cross when failing, a dashed ring when not tested or
// not set up); mock and optional keep their own icon, since they are neither good nor bad. The chip's words carry the
// meaning, so the mark itself is hidden from screen readers.
const MARK = { ok: "done", on: "done", fail: "failed", untested: "pending", setup: "pending" };

export function Chip({ status, className }) {
  const { label, tone, Icon, key } = status;
  return (
    <span data-health={key} className={cn("inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-full py-0.5 pl-1.5 pr-2.5 text-xs font-semibold", TONE[tone], className)}>
      {MARK[key]
        ? <StatusMark status={MARK[key]} size={14} strokeWidth={2.4} aria-hidden className="text-current" />
        : <Icon size={13} aria-hidden strokeWidth={2.25} />}
      {label}
    </span>
  );
}

export const NOTE_TONE = { green: "text-emerald-300", red: "text-red-300", amber: "text-amber-300", blue: "text-white/50", neutral: "text-white/45" };

/** Roll the cards up into the numbers in the summary bar. */
export function summarize(items) {
  const keys = items.map((i) => statusOf(i).key);
  const n = (k) => keys.filter((x) => x === k).length;
  return {
    connected: n("ok") + n("on"),
    mock: n("mock"),
    failing: n("fail"),
    toSetUp: items.filter((i) => ["setup", "untested"].includes(statusOf(i).key)).length,
  };
}

export const CATEGORY_ALL = "All";

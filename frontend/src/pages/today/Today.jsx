/**
 * /today (P21): the person's own first screen. Which sections show is decided by the server per role (sales reps
 * their day in the field, department heads their department, HR the people side); everyone else gets the plain
 * screen with their tasks and sign-offs. Home stays one tap away for the feed.
 */
import { Link } from "react-router-dom";
import { useAuth } from "@/lib/auth";
import { SummaryCard, TodayScreen } from "@/components/today";

const greeting = () => { const h = new Date().getHours(); return h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening"; };

export default function Today() {
  const { user, can } = useAuth();
  const roles = user?.role_ids || [];
  const lead = roles.includes("ceo") || roles.includes("super_admin") || can("approvals", "approve");
  const first = (user?.name || "").split(" ")[0];
  const header = (d) => (
    <div className="flex flex-wrap items-end justify-between gap-3">
      <h1 className="text-[30px] font-bold leading-tight tracking-tight text-white sm:text-[36px]">{d.title && d.title !== "Today" ? d.title : `${greeting()}${first ? `, ${first}` : ""}`}</h1>
      <div className="flex flex-wrap gap-4">
        {lead && <Link to="/today/studio" className="inline-flex min-h-11 items-center text-[14px] font-semibold text-jb-soft hover:underline" data-testid="open-studio">Lead studio</Link>}
        <Link to="/home" className="inline-flex min-h-11 items-center text-[14px] font-semibold text-jb-soft hover:underline">Open the feed</Link>
      </div>
    </div>
  );
  return (
    <div className="mx-auto max-w-6xl" data-testid="today-page">
      <TodayScreen header={header}>{lead && <SummaryCard />}</TodayScreen>
    </div>
  );
}

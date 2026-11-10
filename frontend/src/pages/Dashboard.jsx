import { useCallback, useEffect, useState } from "react";
import ConnectModal from "@/components/connect/ConnectModal";
import { fetchDashboard } from "@/lib/api";
import { Sidebar, Topbar } from "@/components/dashboard/Shell";
import KpiCard from "@/components/dashboard/KpiCard";
import IncomeRing from "@/components/dashboard/IncomeRing";
import WeeklyBars from "@/components/dashboard/WeeklyBars";
import Transactions from "@/components/dashboard/Transactions";
import TeamActivity from "@/components/dashboard/TeamActivity";
import { Goals, ReportsCard } from "@/components/dashboard/SideCards";

function Skeleton() {
  return (
    <div className="grid animate-pulse gap-4 lg:grid-cols-[2fr_1fr]" aria-busy="true">
      <div className="space-y-4">
        <div className="grid gap-4 md:grid-cols-2"><div className="h-56 rounded-card bg-ink-800" /><div className="h-56 rounded-card bg-ink-800" /></div>
        <div className="h-60 rounded-card bg-ink-800" />
        <div className="h-48 rounded-card bg-ink-800" />
      </div>
      <div className="space-y-4"><div className="h-80 rounded-card bg-ink-800" /><div className="h-40 rounded-card bg-ink-800" /><div className="h-56 rounded-card bg-ink-800" /></div>
    </div>
  );
}

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);

  // Connect modal state lives in the URL hash (#connect=/contacts) so it survives refresh.
  const readHash = () => {
    const m = window.location.hash.match(/^#connect=(\/[a-z]*)/);
    return m ? m[1] : null;
  };
  const [connectPath, setConnectPath] = useState(readHash);
  const openConnect = useCallback((p) => { window.location.hash = `connect=${p}`; }, []);
  const closeConnect = useCallback(() => {
    window.history.pushState(null, "", window.location.pathname + window.location.search);
    setConnectPath(null);
  }, []);

  useEffect(() => {
    const onHash = () => setConnectPath(readHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  useEffect(() => {
    fetchDashboard().then(setData).catch(() => setError(true));
  }, []);

  return (
    <div id="top" className="board-glow flex min-h-screen">
      <Sidebar onOpenConnect={openConnect} />
      <main className="min-w-0 flex-1 p-4 sm:p-6">
        <Topbar ceo={data?.ceo} onOpenConnect={openConnect} />
        {error && (
          <div role="alert" className="card p-6 text-sm text-white/70">
            Couldn't reach the dashboard API. Check that the backend is running on the configured URL.
          </div>
        )}
        {!data && !error && <Skeleton />}
        {data && (
          <div className="grid gap-4 lg:grid-cols-[2fr_1fr]">
            <div className="space-y-4">
              <div className="grid gap-4 md:grid-cols-2">
                <KpiCard kpis={data.kpis} />
                <IncomeRing data={data.income_sources} />
              </div>
              <Transactions rows={data.transactions} onRowClick={openConnect} />
              <TeamActivity rows={data.team_activity} onRowClick={openConnect} />
            </div>
            <div className="space-y-4">
              <WeeklyBars data={data.weekly_revenue} highlight={data.highlight_day} />
              <ReportsCard pending={data.reports_pending} />
              <Goals goals={data.goals} />
            </div>
          </div>
        )}
      </main>
      {connectPath && <ConnectModal path={connectPath} onNavigate={openConnect} onClose={closeConnect} />}
    </div>
  );
}

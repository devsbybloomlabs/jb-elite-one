/**
 * Command Deck (CEO dashboard). Simplified is the default: today's few numbers and what needs you (Simple.jsx). Full is
 * four slides, Sales, Money, Operations and People (P21 D, dashboard/Deck.jsx), under the filter bar; the question bar,
 * the daily digest and the management reports sit below the slides. Every figure opens the list filtered to exactly
 * what it counts (SVC-02); the blocks that repeated each other on the old Full view are gone (SVC-06).
 */
import { useState } from "react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useAuth } from "@/lib/auth";
import Simple from "./dashboard/Simple";
import AskPanel from "./dashboard/AskPanel";
import { EMPTY_FILTERS, FilterBar, FilterButton } from "./dashboard/deckParts";
import Deck from "./dashboard/Deck";
import Digest from "./dashboard/Digest";
import Reports from "./dashboard/Reports";
import InfoTip from "@/components/ui/InfoTip";
import RubberSegment from "@/components/ui/motion/RubberSegment";

/** The Simplified or Full choice: kept in this browser and on the user's saved preferences (P14B). */
function useCeoView() {
  const { user } = useAuth();
  const [view, setViewState] = useState(() => {
    try { return localStorage.getItem(`jb_ceo_view:${user?.id}`) || user?.prefs?.ceo_view || "simplified"; } catch { return user?.prefs?.ceo_view || "simplified"; }
  });
  const setView = (v) => {
    setViewState(v);
    try { localStorage.setItem(`jb_ceo_view:${user?.id}`, v); } catch { /* private mode */ }
    api.patch("/auth/me/prefs", { ceo_view: v }).catch(() => {});
  };
  return [view, setView];
}

/** Simplified or Full as a Rubber Segment (P21 H2): two pressed buttons (`aria-pressed`, test ids kept), arrows move. */
function ViewToggle({ view, setView }) {
  const opts = [{ value: "simplified", label: "Simplified", testid: "ceo-view-simplified" }, { value: "full", label: "Full", testid: "ceo-view-full" }];
  return <RubberSegment pressed fit size="sm" data-tour="ceo-view" aria-label="Dashboard view" items={opts} value={view} onChange={setView} />;
}

export default function Dashboard() {
  const [view, setView] = useCeoView();
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2.5">
        <div className="flex items-center gap-1.5"><h1 className="text-[22px] font-bold tracking-tight sm:text-2xl">Command Deck<span className="ml-2 hidden align-middle text-[11px] font-medium tracking-normal text-white/40 min-[420px]:inline">CEO dashboard</span></h1><InfoTip label="Command Deck" size={16} /></div>
        <ViewToggle view={view} setView={setView} />
      </div>
      {view === "simplified" ? <Simple onShowFull={() => setView("full")} /> : <FullView />}
    </div>
  );
}

function FullView() {
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  return (
    <>
      <FilterBar filters={filters} setFilters={setFilters} />
      <Deck filters={filters} filterButton={<FilterButton filters={filters} setFilters={setFilters} />} />
      <h2 className="pt-4 text-sm font-semibold text-white/80">More</h2>
      <p className="-mt-3 text-xs text-white/45">Live figures in PHP at the latest BSP rate · {fmtDateTime(new Date().toISOString())}</p>
      <AskPanel />
      <Digest />
      <Reports filters={filters} />
    </>
  );
}

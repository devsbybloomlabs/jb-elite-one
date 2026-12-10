import { Route, Routes } from "react-router-dom";
import { Moved, NotFound } from "@/components/layout/RouteNotice";
import { SectionTabs } from "@/components/biz";
import Forecast from "./Forecast";
import ForecastDeals from "./ForecastDeals";
import Shortfalls from "./Shortfalls";
import CrossSell from "./CrossSell";
import Competitors from "./Competitors";
import CompetitorDetail from "./CompetitorDetail";
import Comparison from "./Comparison";
import Markets from "./Markets";
import Targets from "./Targets";
import Briefs from "./Briefs";

/** P7 Intelligence: forecasting (Agent A) and competitor/market intelligence (Agent C). */
export default function Intel() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/intel", label: "Forecast", end: true },
        { to: "/intel/deals", label: "Closing probability" },
        { to: "/intel/shortfalls", label: "Shortfalls" },
        { to: "/intel/cross-sell", label: "Cross-sell" },
        { to: "/intel/competitors", label: "Competitors" },
        { to: "/intel/comparison", label: "Comparison" },
        { to: "/intel/markets", label: "Markets" },
        { to: "/intel/targets", label: "Target accounts" },
        { to: "/intel/briefs", label: "Briefs" },
      ]} />
      <Routes>
        <Route index element={<Forecast />} />
        <Route path="deals" element={<ForecastDeals />} />
        <Route path="shortfalls" element={<Shortfalls />} />
        <Route path="cross-sell" element={<CrossSell />} />
        <Route path="competitors" element={<Competitors />} />
        <Route path="competitors/:id" element={<CompetitorDetail />} />
        <Route path="comparison" element={<Comparison />} />
        <Route path="markets" element={<Markets />} />
        <Route path="targets" element={<Targets />} />
        <Route path="briefs" element={<Briefs />} />
        {/* old addresses with saved links */}
        <Route path="forecast" element={<Moved to="/intel" />} />
        <Route path="forecast/shortfalls" element={<Moved to="/intel/shortfalls" />} />
        <Route path="market" element={<Moved to="/intel/markets" />} />
        <Route path="scorecards" element={<Moved to="/intel" />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}

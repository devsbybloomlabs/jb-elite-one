import { Route, Routes, useLocation } from "react-router-dom";
import { NotFound } from "@/components/layout/RouteNotice";
import { SectionTabs } from "@/components/biz";
import { FilterProvider } from "./common";
import Dashboard from "./Dashboard";
import People, { PersonDetail } from "./People";
import Targets from "./Targets";
import Funnel from "./Funnel";
import Commissions, { RunDetail } from "./Commissions";
import Performance from "./Performance";
import Incentives from "./Incentives";

export default function Kpi() {
  const { pathname } = useLocation();
  const printing = pathname.startsWith("/kpi/incentives");
  return (
    <FilterProvider>
      <div className={printing ? "print:hidden" : undefined}>
        <SectionTabs tabs={[
          { to: "/kpi", label: "Dashboard", end: true },
          { to: "/kpi/people", label: "People" },
          { to: "/kpi/targets", label: "Targets" },
          { to: "/kpi/funnel", label: "Funnel" },
          { to: "/kpi/commissions", label: "Commissions" },
          { to: "/kpi/performance", label: "Performance" },
          { to: "/kpi/incentives", label: "Incentive report" },
        ]} />
      </div>
      <Routes>
        <Route index element={<Dashboard />} />
        <Route path="people" element={<People />} />
        <Route path="people/:id" element={<PersonDetail />} />
        <Route path="targets" element={<Targets />} />
        <Route path="funnel" element={<Funnel />} />
        <Route path="commissions" element={<Commissions />} />
        <Route path="commissions/:id" element={<RunDetail />} />
        <Route path="performance" element={<Performance />} />
        <Route path="incentives" element={<Incentives />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </FilterProvider>
  );
}

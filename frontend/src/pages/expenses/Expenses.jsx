import { Navigate, Route, Routes } from "react-router-dom";
import { Moved, NotFound } from "@/components/layout/RouteNotice";
import { SectionTabs } from "@/components/biz";
import { useRoles } from "./common";
import MyClaims from "./MyClaims";
import NewClaim from "./NewClaim";
import ClaimDetail from "./ClaimDetail";
import Approvals from "./Approvals";
import Advances, { AdvanceDetail } from "./Advances";
import Review from "./Review";
import Liquidation from "./Liquidation";

export default function Expenses() {
  const { seesAll } = useRoles();
  return (
    <>
      <SectionTabs tabs={[
        { to: "/expenses", label: "My claims", end: true, also: ["/expenses/new", "/expenses/claims"] },
        { to: "/expenses/approvals", label: "Approvals and team" },
        { to: "/expenses/advances", label: "Advances and petty cash" },
        ...(seesAll ? [{ to: "/expenses/review", label: "Review queue" }, { to: "/expenses/liquidation", label: "Liquidation" }] : []),
      ]} />
      <Routes>
        <Route index element={<MyClaims />} />
        <Route path="new" element={<NewClaim />} />
        <Route path="claims/:id" element={<ClaimDetail />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="advances" element={<Advances />} />
        <Route path="advances/:id" element={<AdvanceDetail />} />
        <Route path="review" element={seesAll ? <Review /> : <Navigate to="/expenses" replace />} />
        <Route path="liquidation" element={seesAll ? <Liquidation /> : <Navigate to="/expenses" replace />} />
        {/* old addresses with saved links */}
        <Route path="claims" element={<Moved to="/expenses" />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}

// MKT-01..06 marketing tab: Bloom Engage and Bloom Connect inside JB Elite (see docs/plan/p8a-build-brief.md, Agent M).
import { Route, Routes } from "react-router-dom";
import { NotFound } from "@/components/layout/RouteNotice";
import { SectionTabs } from "@/components/biz";
import { useApi } from "@/lib/useApi";
import Campaigns from "./Campaigns";
import Inbound from "./Inbound";
import Leads from "./Leads";
import Credits from "./Credits";

export default function Marketing() {
  // PLT-11: the powered-by line comes from the branding rule, like the sidebar's
  const branding = useApi("/meta/branding");
  // SALES-13: leads waiting for review show as a count on the tab
  const pending = useApi("/marketing/leads", { status: "pending", limit: 1 }).data?.counts?.pending || 0;
  const poweredBy = branding.data?.powered_by || "Powered by Bloom DevLabs";
  return (
    <>
      <SectionTabs tabs={[
        { to: "/marketing", label: "Campaigns", end: true },
        { to: "/marketing/inbound", label: "Inbound" },
        { to: "/marketing/leads", label: pending > 0 ? <>Leads <span className="ml-1 rounded-full bg-amber-400/20 px-1.5 text-[11px] font-semibold text-amber-300" aria-label={`${pending} to review`}>{pending}</span></> : "Leads" },
        { to: "/marketing/credits", label: "Credits & licence" },
      ]} />
      <Routes>
        <Route index element={<Campaigns poweredBy={poweredBy} />} />
        <Route path="inbound" element={<Inbound poweredBy={poweredBy} />} />
        <Route path="leads" element={<Leads />} />
        <Route path="credits" element={<Credits poweredBy={poweredBy} />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}

import { lazy, Suspense } from "react";
import { NotFound } from "@/components/layout/RouteNotice";
import { Route, Routes } from "react-router-dom";
import { SectionTabs } from "@/components/biz";
import Visits from "./Visits";
import Matching from "./Matching";
import Targets from "./Targets";
import RouteFallback from "@/components/ui/RouteFallback";

// the two pages with a map pull in Leaflet (~47 KB gzip), so the visits list loads without it
const VisitDetail = lazy(() => import("./VisitDetail"));
const FieldMap = lazy(() => import("./FieldMap"));

export default function Field() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/field", label: "Visits", end: true },
        { to: "/field/map", label: "Heat map" },
        { to: "/field/matching", label: "PO matching" },
        { to: "/field/targets", label: "Targets" },
      ]} />
      <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route index element={<Visits />} />
        <Route path="visits/:id" element={<VisitDetail />} />
        <Route path="map" element={<FieldMap />} />
        <Route path="matching" element={<Matching />} />
        <Route path="targets" element={<Targets />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
      </Suspense>
    </>
  );
}

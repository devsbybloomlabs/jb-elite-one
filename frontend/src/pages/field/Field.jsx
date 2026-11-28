import { Route, Routes } from "react-router-dom";
import { SectionTabs } from "@/components/biz";
import Visits from "./Visits";
import VisitDetail from "./VisitDetail";
import FieldMap from "./FieldMap";
import Matching from "./Matching";
import Targets from "./Targets";

export default function Field() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/field", label: "Visits", end: true },
        { to: "/field/map", label: "Heat map" },
        { to: "/field/matching", label: "PO matching" },
        { to: "/field/targets", label: "Targets" },
      ]} />
      <Routes>
        <Route index element={<Visits />} />
        <Route path="visits/:id" element={<VisitDetail />} />
        <Route path="map" element={<FieldMap />} />
        <Route path="matching" element={<Matching />} />
        <Route path="targets" element={<Targets />} />
      </Routes>
    </>
  );
}

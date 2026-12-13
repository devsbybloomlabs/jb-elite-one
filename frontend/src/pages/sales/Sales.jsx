import { Route, Routes } from "react-router-dom";
import { Moved, NotFound } from "@/components/layout/RouteNotice";
import { SectionTabs } from "@/components/biz";
import Pipeline from "./Pipeline";
import Customers from "./Customers";
import CustomerDetail from "./CustomerDetail";
import Quotations from "./Quotations";
import QuoteBuilder from "./QuoteBuilder";
import QuoteDetail from "./QuoteDetail";
import QuotePrint from "./QuotePrint";
import EquipmentDue from "./EquipmentDue";
import Connect from "./Connect";

export default function Sales() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/sales", label: "Pipeline", end: true },
        { to: "/sales/quotations", label: "Quotations" },
        { to: "/sales/customers", label: "Customers" },
        { to: "/sales/equipment", label: "Equipment due" },
        { to: "/sales/connect", label: "Connect" },
      ]} />
      <Routes>
        <Route index element={<Pipeline />} />
        <Route path="customers" element={<Customers />} />
        <Route path="customers/:code" element={<CustomerDetail />} />
        <Route path="quotations" element={<Quotations />} />
        <Route path="quotations/new" element={<QuoteBuilder />} />
        <Route path="quotations/:id/edit" element={<QuoteBuilder />} />
        <Route path="quotations/:id/print" element={<QuotePrint />} />
        <Route path="quotations/:id" element={<QuoteDetail />} />
        <Route path="equipment" element={<EquipmentDue />} />
        <Route path="connect" element={<Connect />} />
        <Route path="connect/:section" element={<Connect />} />
        <Route path="connect/:section/:id" element={<Connect />} />
        {/* old addresses with saved links */}
        <Route path="pipeline" element={<Moved to="/sales" />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}

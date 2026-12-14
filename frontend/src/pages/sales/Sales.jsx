import { Route, Routes, useParams } from "react-router-dom";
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

/** BloomConnect moved out of the Deal Room tabs to its own page; saved /sales/connect/... links keep their section and contact. */
function ConnectMoved() {
  const rest = useParams()["*"] || "";
  return <Moved to={`/connect${rest ? `/${rest}` : ""}`} />;
}

export default function Sales() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/sales", label: "Pipeline", end: true },
        { to: "/sales/quotations", label: "Quotations" },
        { to: "/sales/customers", label: "Customers" },
        { to: "/sales/equipment", label: "Equipment due" },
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
        {/* old addresses with saved links */}
        <Route path="pipeline" element={<Moved to="/sales" />} />
        <Route path="connect/*" element={<ConnectMoved />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}

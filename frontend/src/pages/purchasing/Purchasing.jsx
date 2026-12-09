import { Navigate, Route, Routes } from "react-router-dom";
import Scorecards from "./Scorecards";
import { SectionTabs } from "@/components/biz";
import { Requests, RequestDetail } from "./Requests";
import { Rfqs, RfqDetail } from "./Rfqs";
import { Orders, OrderDetail } from "./Orders";
import { Invoices, LeadTimes } from "./Reports";

export default function Purchasing() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/purchasing", label: "Requests", end: true, also: ["/purchasing/requests"] }, { to: "/purchasing/rfqs", label: "Supplier RFQs" },
        { to: "/purchasing/orders", label: "Purchase orders" }, { to: "/purchasing/invoices", label: "Invoices" },
        { to: "/purchasing/lead-times", label: "Lead times" }, { to: "/purchasing/scorecards", label: "Scorecards" },
      ]} />
      <Routes>
        <Route index element={<Requests />} />
        <Route path="requests/:id" element={<RequestDetail />} />
        <Route path="rfqs" element={<Rfqs />} />
        <Route path="rfqs/:id" element={<RfqDetail />} />
        <Route path="orders" element={<Orders />} />
        <Route path="orders/:id" element={<OrderDetail />} />
        <Route path="invoices" element={<Invoices />} />
        <Route path="lead-times" element={<LeadTimes />} />
        <Route path="scorecards" element={<Scorecards />} />
        <Route path="*" element={<Navigate to="/purchasing" replace />} />
      </Routes>
    </>
  );
}

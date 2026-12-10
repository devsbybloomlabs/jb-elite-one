import { Navigate, Route, Routes } from "react-router-dom";
import { Moved, NotFound } from "@/components/layout/RouteNotice";
import Scorecards from "./Scorecards";
import { SectionTabs } from "@/components/biz";
import { Requests, RequestDetail } from "./Requests";
import { Rfqs, RfqDetail } from "./Rfqs";
import { Orders, OrderDetail } from "./Orders";
import { Invoices } from "./Reports";
import { Suppliers, SupplierDetail } from "./Suppliers";

export default function Purchasing() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/purchasing", label: "Requests", end: true, also: ["/purchasing/requests"] }, { to: "/purchasing/rfqs", label: "Supplier RFQs" },
        { to: "/purchasing/orders", label: "Purchase orders" }, { to: "/purchasing/invoices", label: "Invoices" },
        { to: "/purchasing/suppliers", label: "Suppliers" }, { to: "/purchasing/scorecards", label: "Scorecards", also: ["/purchasing/lead-times"] },
      ]} />
      <Routes>
        <Route index element={<Requests />} />
        <Route path="requests/:id" element={<RequestDetail />} />
        <Route path="rfqs" element={<Rfqs />} />
        <Route path="rfqs/:id" element={<RfqDetail />} />
        <Route path="orders" element={<Orders />} />
        <Route path="orders/:id" element={<OrderDetail />} />
        <Route path="invoices" element={<Invoices />} />
        <Route path="suppliers" element={<Suppliers />} />
        <Route path="suppliers/:code" element={<SupplierDetail />} />
        <Route path="lead-times" element={<Navigate to="/purchasing/scorecards" replace />} />
        <Route path="scorecards" element={<Scorecards />} />
        {/* old addresses with saved links */}
        <Route path="requests" element={<Moved to="/purchasing" />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}

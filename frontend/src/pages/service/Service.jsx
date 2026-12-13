import { lazy, Suspense } from "react";
import { Moved, NotFound } from "@/components/layout/RouteNotice";
import { Navigate, Route, Routes } from "react-router-dom";
import { SectionTabs } from "@/components/biz";
import Tickets from "./Tickets";
import TicketDetail from "./TicketDetail";
import WorkOrders from "./WorkOrders";
import PmContracts from "./PmContracts";
import Metrics from "./Metrics";
import Assistant from "./Assistant";
import MyJobs from "./MyJobs";
import { useIsManager } from "./common";
import RouteFallback from "@/components/ui/RouteFallback";

// the pages with a map pull in Leaflet, so the ticket list loads without it
const DispatchMap = lazy(() => import("./DispatchMap"));
const WorkOrderDetail = lazy(() => import("./WorkOrderDetail"));
const Machines = lazy(() => import("./Machines"));
const MachineDetail = lazy(() => import("./MachineDetail"));

export default function Service() {
  const manager = useIsManager();
  const tabs = manager ? [
    { to: "/service", label: "Tickets", end: true, also: ["/service/tickets"] },
    { to: "/service/map", label: "Dispatch and map" },
    { to: "/service/work-orders", label: "Work orders" },
    { to: "/service/pm", label: "PM and contracts" },
    { to: "/service/metrics", label: "Metrics" },
    { to: "/service/machines", label: "Machines" },
    { to: "/service/assistant", label: "Assistant" },
  ] : [
    { to: "/service/my", label: "My jobs" },
    { to: "/service/tickets", label: "Tickets", end: true },
    { to: "/service/work-orders", label: "Work orders" },
    { to: "/service/assistant", label: "Assistant" },
  ];
  return (
    <>
      <SectionTabs tabs={tabs} />
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route index element={manager ? <Tickets /> : <Navigate to="/service/my" replace />} />
          <Route path="tickets" element={<Tickets />} />
          <Route path="tickets/:id" element={<TicketDetail />} />
          <Route path="my" element={<MyJobs />} />
          <Route path="map" element={manager ? <DispatchMap /> : <Navigate to="/service/my" replace />} />
          <Route path="work-orders" element={<WorkOrders />} />
          <Route path="work-orders/:id" element={<WorkOrderDetail />} />
          <Route path="pm" element={manager ? <PmContracts /> : <Navigate to="/service/my" replace />} />
          <Route path="metrics" element={manager ? <Metrics /> : <Navigate to="/service/my" replace />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="machines" element={<Machines />} />
          <Route path="machines/:serial" element={<MachineDetail />} />
          {/* old addresses with saved links */}
          <Route path="reports" element={<Moved to="/service/work-orders" />} />
          <Route path="contracts" element={<Moved to="/service/pm" />} />
          <Route path="schedule" element={<Moved to="/service/map" />} />
          <Route path="me" element={<Moved to="/service/my" />} />
          <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
        </Routes>
      </Suspense>
    </>
  );
}

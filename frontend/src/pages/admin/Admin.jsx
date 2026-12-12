import { useEffect } from "react";
import { NotFound } from "@/components/layout/RouteNotice";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { PageHeader } from "@/components/ui";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import Users from "./Users";
import Roles from "./Roles";
import Rules from "./Rules";
import Audit from "./Audit";
import FxRates from "./FxRates";
import Jobs from "./Jobs";
import Import from "./Import";
import Broadcast from "./Broadcast";
import AiUsage from "./AiUsage";
import Integrations from "./Integrations";
import CustomFields from "./CustomFields";
import TemplateBuilder from "./TemplateBuilder";

const TABS = [
  ["users", "Users"], ["roles", "Roles"], ["rules", "Rules and approvals"], ["templates", "Templates"], ["audit", "Audit trail"],
  ["import", "Data import"], ["custom-fields", "Custom fields"], ["fx", "Exchange rates"], ["jobs", "Jobs"], ["integrations", "Integrations"], ["ai", "AI usage"], ["broadcast", "Announce"],
];

export default function Admin() {
  const { pathname } = useLocation();
  const tab = TABS.find(([p]) => pathname.startsWith(`/admin/${p}`));
  // the shell sets the module name in its own effect; set the tab name right after it
  useEffect(() => {
    if (tab) queueMicrotask(() => { document.title = `${tab[1]} | Control Room | JB Elite One`; });
  }, [tab]);
  return (
    <>
      <PageHeader title="Control Room" plain="Super admin" sub="JB Elite manages users, permissions, workflows and approval rules here." />
      {/* eleven tabs: on a wide screen they wrap to a second line rather than run off the edge (PLAT-43); phones still swipe */}
      <TabRow aria-label="Admin sections" className="lg:flex-wrap">
        {TABS.map(([path, label]) => (
          <NavLink key={path} to={`/admin/${path}`} data-tour={path === "integrations" ? "admin-integrations" : undefined}
                   className={({ isActive }) => tabClass(isActive)}>
            {label}
          </NavLink>
        ))}
      </TabRow>
      <Routes>
        <Route index element={<Navigate to="users" replace />} />
        <Route path="users" element={<Users />} />
        <Route path="roles" element={<Roles />} />
        <Route path="rules/:key?" element={<Rules />} />
        <Route path="templates" element={<TemplateBuilder />} />
        <Route path="audit" element={<Audit />} />
        <Route path="import" element={<Import />} />
        <Route path="custom-fields" element={<CustomFields />} />
        <Route path="fx" element={<FxRates />} />
        <Route path="jobs" element={<Jobs />} />
        <Route path="integrations" element={<Integrations />} />
        <Route path="ai"element={<AiUsage />} />
        <Route path="broadcast" element={<Broadcast />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}

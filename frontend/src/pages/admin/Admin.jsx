import { useEffect } from "react";
import { NavLink, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { PageHeader } from "@/components/ui";
import { TAB_ROW, tabClass } from "@/lib/tabs";
import { cn } from "@/lib/utils";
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

const TABS = [
  ["users", "Users"], ["roles", "Roles"], ["rules", "Rules and approvals"], ["audit", "Audit trail"],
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
      <nav className={cn(TAB_ROW, "lg:flex-wrap lg:pr-1 lg:[mask-image:none] lg:[-webkit-mask-image:none]")} aria-label="Admin sections">
        {TABS.map(([path, label]) => (
          <NavLink key={path} to={`/admin/${path}`} data-tour={path === "integrations" ? "admin-integrations" : undefined}
                   className={({ isActive }) => tabClass(isActive)}>
            {label}
          </NavLink>
        ))}
      </nav>
      <Routes>
        <Route index element={<Navigate to="users" replace />} />
        <Route path="users" element={<Users />} />
        <Route path="roles" element={<Roles />} />
        <Route path="rules/:key?" element={<Rules />} />
        <Route path="audit" element={<Audit />} />
        <Route path="import" element={<Import />} />
        <Route path="custom-fields" element={<CustomFields />} />
        <Route path="fx" element={<FxRates />} />
        <Route path="jobs" element={<Jobs />} />
        <Route path="integrations" element={<Integrations />} />
        <Route path="ai"element={<AiUsage />} />
        <Route path="broadcast" element={<Broadcast />} />
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Routes>
    </>
  );
}

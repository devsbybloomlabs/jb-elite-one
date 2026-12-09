import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { PageHeader } from "@/components/ui";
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

const TABS = [
  ["users", "Users"], ["roles", "Roles"], ["rules", "Rules & approvals"], ["audit", "Audit trail"],
  ["import", "Data import"], ["fx", "Exchange rates"], ["jobs", "Jobs"], ["integrations", "Integrations"], ["ai", "AI usage"], ["broadcast", "Announce"],
];

export default function Admin() {
  return (
    <>
      <PageHeader title="Control Room" plain="Super admin" sub="JB Elite manages users, permissions, workflows and approval rules here." />
      <nav className="-mx-1 mb-5 flex gap-1 overflow-x-auto pb-1" aria-label="Admin sections">
        {TABS.map(([path, label]) => (
          <NavLink key={path} to={`/admin/${path}`} data-tour={path === "integrations" ? "admin-integrations" : undefined}
                   className={({ isActive }) => `whitespace-nowrap rounded-xl px-3 py-2 text-sm font-medium transition ${
                     isActive ? "bg-jb/15 text-jb-soft" : "text-white/55 hover:bg-white/5 hover:text-white"}`}>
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

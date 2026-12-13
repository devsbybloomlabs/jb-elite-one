/**
 * Account (P19A): one page behind "Account settings" in the Me sheet. Two groups side by side: My work (what used to be
 * My Space: attendance, leave, overtime, payslips, requests, KPIs, expenses and your HR record) and Settings (profile and
 * photo, sign-in and security, devices, notifications, appearance, privacy). /me and /me/* redirect here.
 */
import { lazy, Suspense } from "react";
import { NavLink, Navigate, Route, Routes } from "react-router-dom";
import { NotFound } from "@/components/layout/RouteNotice";
import RouteFallback from "@/components/ui/RouteFallback";

const MyWork = lazy(() => import("@/pages/account/MyWork"));
const Settings = lazy(() => import("@/pages/account/Settings"));

const GROUPS = [
  { to: "/account/work", label: "My work", id: "work" },
  { to: "/account/settings", label: "Settings", id: "settings" },
];

function Groups() {
  return (
    <nav aria-label="Account" className="mb-5 grid w-full max-w-sm grid-cols-2 gap-1 rounded-2xl bg-white/[0.06] p-1">
      {GROUPS.map((g) => (
        <NavLink key={g.to} to={g.to} data-testid={`account-group-${g.id}`}
                 className={({ isActive }) => `grid h-10 place-items-center rounded-xl text-[15px] font-semibold transition-[background-color,color,transform] active:scale-[0.98] ${
                   isActive ? "bg-white/[0.14] text-white" : "text-white/55 hover:text-white"}`}>
          {g.label}
        </NavLink>
      ))}
    </nav>
  );
}

export default function Account() {
  return (
    <div className="mx-auto w-full max-w-6xl">
      <h1 className="mb-4 text-[28px] font-bold leading-tight tracking-tight">Account</h1>
      <Groups />
      <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route index element={<Navigate to="work" replace />} />
          <Route path="work/*" element={<MyWork />} />
          <Route path="settings" element={<Settings />} />
          <Route path="*" element={<NotFound />} />{/* PLAT-6; a relative Navigate here looped (/account/x/work/work/...) */}
        </Routes>
      </Suspense>
    </div>
  );
}

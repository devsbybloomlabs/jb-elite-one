import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router-dom";
import { Moved, NotFound } from "@/components/layout/RouteNotice";
import SideList from "@/components/layout/SideList";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { canDayCheck } from "@/components/layout/routeIndex";
import PageLoad from "@/components/ui/motion/PageLoad";
import { SkeletonRows } from "@/components/ui/Skeleton";
import Overview from "./Overview";
import Employees, { OrgChart } from "./Employees";
import Attendance from "./Attendance";
import Leave from "./Leave";
import Payroll from "./Payroll";
import Skills from "./Skills";
import Recruitment from "./Recruitment";
import Assets from "./Assets";
import Parallel from "./Parallel";
import Geofences from "./Geofences";
import Statutory from "./Statutory";

const mgr = (name) => lazy(() => import("./Manager").then((m) => ({ default: m[name] })));
const Payslips = mgr("Payslips");
const PayslipForm = mgr("PayslipForm");
const PayslipItems = mgr("PayslipItems");
const ExpenseClaims = mgr("ExpenseClaims");
const PayrollReports = mgr("PayrollReports");
const PayrollReportsIndex = mgr("PayrollReportsIndex");

/** P26E: People Hub follows Manager.io's payroll tabs in Manager's order, then JB Elite's own pages. `key` matches
 * `/api/hr/manager/counts` for the number beside a tab. Overview stays the landing page. */
export const HR_NAV = [
  { group: "", items: [{ to: "/hr", label: "Overview", end: true }] },
  { group: "Payroll", items: [
    { to: "/hr/employees", label: "Employees", key: "employees", also: ["/hr/org"] },
    { to: "/hr/payslips", label: "Payslips", key: "payslips" },
    { to: "/hr/payslip-items/earnings", label: "Payslip earnings items", key: "earnings" },
    { to: "/hr/payslip-items/deduction", label: "Payslip deduction items", key: "deduction" },
    { to: "/hr/payslip-items/contribution", label: "Payslip contribution items", key: "contribution" },
    { to: "/hr/expense-claims", label: "Expense claims" },
    { to: "/hr/payroll-reports", label: "Payroll reports" },
  ] },
  { group: "Workplace", items: [
    { to: "/hr/payroll", label: "Payroll runs" },
    { to: "/hr/attendance", label: "Attendance" },
    { to: "/hr/leave", label: "Leave and overtime" },
    { to: "/day-check", label: "Day check" },
    { to: "/hr/geofences", label: "Geofences" },
    { to: "/hr/recruitment", label: "Recruitment" },
    { to: "/hr/skills", label: "Skills and training" },
    { to: "/hr/assets", label: "Assets and requests" },
    { to: "/hr/statutory", label: "Statutory reports" },
    { to: "/hr/parallel", label: "Parallel run" },
  ] },
];

/** Like Finance's nav: an entry shows only when this person can open it (statutory reports need export, Day check is for HR and heads). */
const shown = (item, { can, user }) => (item.to === "/day-check" ? canDayCheck(can, user) : item.to === "/hr/statutory" ? can("hr", "export") : true);

export default function Hr() {
  const counts = useApi("/hr/manager/counts");
  const { can, user } = useAuth();
  const groups = HR_NAV.map((g) => ({ ...g, items: g.items.filter((i) => shown(i, { can, user })) })).filter((g) => g.items.length);
  return (
    <div className="lg:grid lg:grid-cols-[220px_minmax(0,1fr)] lg:gap-8">
      <SideList label="People Hub" groups={groups} counts={counts.data?.items || {}} />
      <div className="min-w-0">
        <Suspense fallback={<div className="relative"><SkeletonRows rows={6} /><PageLoad overlay /></div>}>
          <Routes>
            <Route index element={<Overview />} />
            <Route path="employees" element={<Employees />} />
            <Route path="employees/:id" element={<Employees />} />
            <Route path="org" element={<OrgChart />} />
            <Route path="payslips" element={<Payslips />} />
            <Route path="payslips/:id" element={<PayslipForm />} />
            <Route path="payslip-items" element={<Moved to="/hr/payslip-items/earnings" />} />
            <Route path="payslip-items/:kind" element={<PayslipItems />} />
            <Route path="expense-claims" element={<ExpenseClaims />} />
            <Route path="payroll-reports" element={<PayrollReportsIndex />} />
            <Route path="payroll-reports/:kind" element={<PayrollReports />} />
            <Route path="attendance/*" element={<Attendance />} />
            <Route path="leave" element={<Leave />} />
            <Route path="payroll" element={<Payroll />} />
            <Route path="payroll/:id" element={<Payroll />} />
            <Route path="skills" element={<Skills />} />
            <Route path="recruitment" element={<Recruitment />} />
            <Route path="assets" element={<Assets />} />
            <Route path="parallel" element={<Parallel />} />
            <Route path="geofences" element={<Geofences />} />
            <Route path="statutory" element={<Statutory />} />
            <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
          </Routes>
        </Suspense>
      </div>
    </div>
  );
}

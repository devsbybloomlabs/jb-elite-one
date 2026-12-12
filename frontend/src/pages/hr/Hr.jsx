import { Route, Routes } from "react-router-dom";
import { NotFound } from "@/components/layout/RouteNotice";
import { SectionTabs } from "@/components/biz";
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

export default function Hr() {
  return (
    <>
      <SectionTabs tabs={[
        { to: "/hr", label: "Overview", end: true },
        { to: "/hr/employees", label: "Employees" },
        { to: "/hr/org", label: "Org chart" },
        { to: "/hr/attendance", label: "Attendance" },
        { to: "/day-check", label: "Day check" },
        { to: "/hr/geofences", label: "Geofences" },
        { to: "/hr/leave", label: "Leave and overtime" },
        { to: "/hr/payroll", label: "Payroll" },
        { to: "/hr/skills", label: "Skills and training" },
        { to: "/hr/recruitment", label: "Recruitment" },
        { to: "/hr/assets", label: "Assets and requests" },
        { to: "/hr/parallel", label: "Parallel run" },
        { to: "/hr/statutory", label: "Statutory reports" },
      ]} />
      <Routes>
        <Route index element={<Overview />} />
        <Route path="employees" element={<Employees />} />
        <Route path="employees/:id" element={<Employees />} />
        <Route path="org" element={<OrgChart />} />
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
    </>
  );
}

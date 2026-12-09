import { Navigate } from "react-router-dom";
import { useAuth } from "@/lib/auth";

/** SALES-07: Scoreboard is for people who look after others; anyone else who opens /kpi lands on their own KPIs
 * (/account/work/kpis) instead of being sent back Home without a word. Keeps the route guard's access check. */
export default function KpiEntry({ children }) {
  const { can, modules } = useAuth();
  const on = (modules || []).some((m) => m.key === "kpi");
  return can("kpi") && on ? children : <Navigate to="/account/work/kpis" replace />;
}

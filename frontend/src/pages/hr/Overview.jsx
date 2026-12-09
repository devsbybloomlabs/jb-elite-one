/**
 * People Hub Overview (P21 C): where HR lands. Headcount, who is in today, flagged clock-ins, leave and overtime
 * waiting (and on whom), payroll runs and held inputs, probations and contracts ending. Built from the same registry
 * sections as HR's /today (`GET /api/today/pages/hr_overview`), so every number links to the list it counts.
 */
import { PageHeader } from "@/components/ui";
import { TodayScreen } from "@/components/today";

export default function Overview() {
  return (
    <div data-testid="hr-overview">
      <TodayScreen path="/today/pages/hr_overview" live={["approval", "presence"]}
        header={() => <PageHeader title="Overview" info="People Hub overview" sub="Who is in today, what waits and on whom, payroll, and contracts ending." />} />
    </div>
  );
}

// MKT-05 starting credits and reloads, MKT-06 lifetime licence. Figures come from /marketing/credits; the amounts are
// the bloom_credits rule (PLACEHOLDER until confirmed, editable in Super Admin).
import { AlertTriangle, BadgeCheck } from "lucide-react";
import { Badge, PageHeader } from "@/components/ui";
import { Card, KeyVals, Money, Tile } from "@/components/biz";
import { PoweredBy } from "@/components/bloom/BloomEmbed";
import { useApi } from "@/lib/useApi";
import { fmtDate } from "@/lib/format";
import { SkeletonRows } from "@/components/ui/Skeleton";

const n = (v) => (v ?? 0).toLocaleString("en-US");
const projected = (d) => (d ? fmtDate(d) : "Not projected");
const PRODUCT = { bloomengage: "Bloom Engage", bloomconnect: "Bloom Connect" };

export default function Credits({ poweredBy }) {
  const { data: s, error } = useApi("/marketing/credits");
  return (
    <>
      <PageHeader title="Credits & licence" sub="Bloom Engage and Bloom Connect usage credits, reloads and the lifetime licence." />
      {error && <p role="alert" className="mb-4 text-sm text-red-300">{error}</p>}
      {!s && !error && <SkeletonRows rows={3} />}
      {s && (
        <>
          {s.warning && (
            <div role="alert" className="mb-4 flex items-start gap-2 rounded-xl border border-amber-400/30 bg-amber-400/10 px-4 py-3 text-sm text-amber-200">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Credit use has passed {s.warn_pct}% ({s.month_pct}% of this month's allowance, {s.total_pct}% of all credits). Plan a reload.</span>
            </div>
          )}
          <div className="mb-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Tile label="Credits left" value={n(s.balance)} sub={`of ${n(s.available_credits)} (${n(s.starting_credits)} starting${s.reloaded_credits ? `, ${n(s.reloaded_credits)} reloaded` : ""})`} />
            <Tile label="Used this month" value={n(s.used_this_month)} tone={s.month_pct >= s.warn_pct ? "warn" : undefined}
              sub={`${s.month_pct}% of the ${n(s.monthly_allowance)} monthly allowance`} />
            <Tile label="Projected run-out" value={projected(s.projected_run_out)} tone={s.on_track ? undefined : "warn"}
              sub={`${s.on_track ? "On track" : "Earlier than planned"}: starting credits cover ${s.months_covered} months, to ${projected(s.plan_end)}`} />
            <Tile label="Reload pack" value={`${n(s.reload_pack_credits)} credits`} sub={<>for <Money minor={s.reload_price_minor} currency={s.currency} />, paid by JB Elite</>} />
          </div>
          <div className="grid gap-5 lg:grid-cols-2">
            <Card title="Usage" actions={s.placeholder && <Badge tone="amber">PLACEHOLDER</Badge>}>
              <KeyVals narrow items={[
                ["Average a month", `${n(s.avg_monthly)} credits`],
                ["Used to date", `${n(s.used_credits)} credits`],
                ["Warning level", `${s.warn_pct}%`],
                ["Warning sent this month", s.warned_this_month ? "Yes" : "No"],
                ...Object.entries(s.by_product || {}).map(([k, v]) => [`${PRODUCT[k] || k} this month`, `${n(v)} credits`]),
              ]} />
              <p className="mt-4 text-xs text-white/40">Sales managers get one notice a month when use passes the warning level.</p>
            </Card>
            <Card title="Licence">
              <div className="flex items-start gap-3">
                <BadgeCheck className="mt-0.5 h-5 w-5 shrink-0 text-jb" aria-hidden="true" />
                <div>
                  <p className="font-semibold">{s.lifetime_license ? "Lifetime licence" : "Licence"}: Bloom Connect and Bloom Engage</p>
                  <p className="mt-1 text-sm text-white/65">{s.license_note}</p>
                  <p className="mt-2 text-sm text-white/65">Only usage credits are reloaded; there is no subscription to renew.</p>
                </div>
              </div>
              <PoweredBy text={poweredBy} className="mt-4" />
            </Card>
          </div>
        </>
      )}
    </>
  );
}

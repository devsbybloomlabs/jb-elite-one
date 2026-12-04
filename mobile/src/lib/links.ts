// Web links in notifications (e.g. /field/visits/vis_1) mapped to app routes. Unknown links stay in Alerts.
export function linkToRoute(link?: string | null): string | null {
  if (!link) return null;
  const m = (re: RegExp) => link.match(re);
  let r;
  if ((r = m(/^\/field\/visits\/([\w-]+)/))) return `/visits/${r[1]}`;
  if ((r = m(/^\/service\/work-orders\/([\w-]+)\/report/))) return `/jobs/report/${r[1]}`;
  if ((r = m(/^\/service\/work-orders\/([\w-]+)/))) return `/jobs/${r[1]}`;
  if (m(/^\/service\/schedule/)) return "/jobs";
  if (m(/^\/service\/(my-jobs|tickets)/)) return "/jobs";
  if ((r = m(/^\/approvals\/([\w-]+)/))) return `/approvals/${r[1]}`;
  if (m(/^\/approvals/)) return "/approvals";
  if ((r = m(/^\/expenses\/claims\/([\w-]+)/))) return `/expenses/${r[1]}`;
  if (m(/^\/expenses/)) return "/expenses";
  if (m(/^\/hr\/me/)) return "/settings";
  return null;
}

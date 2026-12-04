/// <reference types="jest" />
// MOB-04: notification links route into the app's job screens; unknown links stay in Alerts.
import { linkToRoute } from "../src/lib/links";

test.each([
  ["/service/work-orders/wo_123", "/jobs/wo_123"],
  ["/service/work-orders/wo_123/report", "/jobs/report/wo_123"],
  ["/service/schedule?week=2026-12-07", "/jobs"],
  ["/service/my-jobs", "/jobs"],
  ["/service/tickets/tkt_9", "/jobs"],
  ["/hr/me/requests", "/settings"],
  ["/approvals/apr_1", "/approvals/apr_1"],
  ["/field/visits/vis_1", "/visits/vis_1"],
])("%s routes to %s", (link, route) => {
  expect(linkToRoute(link)).toBe(route);
});

test("unknown or empty links return null", () => {
  expect(linkToRoute("/reports/unknown")).toBeNull();
  expect(linkToRoute(undefined)).toBeNull();
  expect(linkToRoute("")).toBeNull();
});

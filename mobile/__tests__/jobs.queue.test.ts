/// <reference types="jest" />
// MOB-05: queued job steps decide what the engineer sees while offline, in the order they will be sent.
import { effectiveStatus, groupFor, hasQueued, queuedSteps, stepOf } from "../src/features/jobs/queue";
import type { OutboxItem } from "../src/lib/outbox";

const item = (path: string, status: OutboxItem["status"] = "waiting", wo = "wo_1"): OutboxItem => ({
  id: path, label: path, group: groupFor(wo), method: "POST", path, status, attempts: 0, created_at: "",
});

test("each path maps to its step; photos are not mistaken for the report", () => {
  expect(stepOf({ path: "/service/work-orders/wo_1/en-route" })).toBe("en_route");
  expect(stepOf({ path: "/service/work-orders/wo_1/check-in" })).toBe("check_in");
  expect(stepOf({ path: "/service/work-orders/wo_1/report" })).toBe("report");
  expect(stepOf({ path: "/service/work-orders/wo_1/report/photos" })).toBe("photo");
  expect(stepOf({ path: "/hr/me/clock" })).toBeNull();
});

test("queued steps are scoped to one work order and skip sent items", () => {
  const items = [item("/service/work-orders/wo_1/en-route"), item("/service/work-orders/wo_2/en-route", "waiting", "wo_2"),
    item("/service/work-orders/wo_1/check-in", "sent")];
  expect(queuedSteps(items, "wo_1").map((q) => q.step)).toEqual(["en_route"]);
});

test("the newest queued step moves the displayed status forward", () => {
  expect(effectiveStatus("scheduled", [])).toBe("scheduled");
  expect(effectiveStatus("scheduled", [{ step: "en_route" }])).toBe("en_route");
  expect(effectiveStatus("en_route", [{ step: "en_route" }, { step: "check_in" }])).toBe("on_site");
  expect(effectiveStatus("on_site", [{ step: "check_in" }, { step: "report" }])).toBe("completed");
  expect(hasQueued([{ step: "check_in" }], "check_in")).toBe(true);
});

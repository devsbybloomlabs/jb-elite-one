/// <reference types="jest" />
// P23: itinerary helpers, queued changes laid over the server's list, and the clock nudges.
import { applyPendingDay, dayChips, entryBody, emptyDraft, openEod, shouldNudgePlan, submitQueued, validateDraft, type Day } from "../src/features/itinerary/plan";
import { applyPendingClock, applyPendingItinerary } from "../src/features/home/offline";

const day: Day = { date: "2026-12-14", today: "2026-12-14", editable: true, days_ahead: 6, submitted_at: null, done: 0, total: 2, items: [
  { id: "e1", source: "entry", kind: "meeting", kind_label: "Meeting", title: "Standup", start: "09:00", status: "planned", done: false },
  { id: "t1", source: "task", kind: "task", kind_label: "Task", title: "Call", start: null, status: "planned", done: false },
] };
const q = (o: any) => ({ id: "q1", label: "x", status: "waiting", ...o });

test("day chips run today to six days ahead", () => {
  const c = dayChips("2026-12-29");
  expect(c).toHaveLength(7);
  expect(c[0]).toEqual({ date: "2026-12-29", label: "Today" });
  expect(c[1].label).toBe("Tomorrow");
  expect(c[6].date).toBe("2027-01-04");
});

test("a visit needs a customer, others a title; times are checked", () => {
  expect(validateDraft(emptyDraft())).toMatch(/customer/);
  expect(validateDraft({ ...emptyDraft(), kind: "meeting" })).toMatch(/title/);
  expect(validateDraft({ ...emptyDraft(), kind: "meeting", title: "x", start: "9:5" })).toMatch(/24-hour/);
  expect(validateDraft({ ...emptyDraft(), kind: "meeting", title: "x", start: "10:00", end: "09:00" })).toMatch(/after/);
  expect(validateDraft({ ...emptyDraft(), customer_code: "C1", customer_name: "A", start: "09:00", end: "10:00" })).toBeNull();
});

test("entry body leaves out empty fields and the customer on non-visits", () => {
  expect(entryBody({ ...emptyDraft(), kind: "meeting", title: " Sync ", customer_code: "C1" }, "2026-12-14")).toEqual({ date: "2026-12-14", kind: "meeting", title: "Sync" });
  expect(entryBody({ ...emptyDraft(), customer_code: "C1", start: "09:00" }, "2026-12-14")).toEqual({ date: "2026-12-14", kind: "visit", customer_code: "C1", start: "09:00" });
});

test("queued add, tick and submit show at once; parked changes do not", () => {
  const r = applyPendingDay(day, [
    q({ id: "a", path: "/itinerary", json: { date: "2026-12-14", kind: "activity", title: "Report", start: "08:00" } }),
    q({ id: "b", path: "/itinerary/e1/status", json: { status: "done" } }),
    q({ id: "c", path: "/itinerary/days/2026-12-14/submit", json: {} }),
    q({ id: "d", path: "/itinerary", status: "parked", json: { date: "2026-12-14", kind: "activity", title: "Nope" } }),
    q({ id: "e", path: "/itinerary", json: { date: "2026-12-15", kind: "activity", title: "Other day" } }),
  ]);
  expect(r.items.map((i) => i.title)).toEqual(["Report", "Standup", "Call"]);
  expect(r.items[0].pending).toBe(true);
  expect(r.items[1].done).toBe(true);
  expect(r.done).toBe(1);
  expect(r.submitted).toBe(true);
  expect(r.waiting.has("e1")).toBe(true);
});

test("plan nudge only for mode nudge, not submitted, nothing queued", () => {
  expect(shouldNudgePlan("nudge", null, false)).toBe(true);
  expect(shouldNudgePlan("nudge", "2026-12-14T08:00:00Z", false)).toBe(false);
  expect(shouldNudgePlan("nudge", null, true)).toBe(false);
  expect(shouldNudgePlan("off", null, false)).toBe(false);
  expect(submitQueued([q({ path: "/itinerary/days/2026-12-14/submit" })], "2026-12-14")).toBe(true);
});

test("end-of-day list keeps only open lines, and nothing when disabled", () => {
  const items = [{ key: "a", label: "A", ok: true }, { key: "b", label: "B", ok: false }];
  expect(openEod({ date: "d", enabled: true, open: 1, items }).map((i) => i.key)).toEqual(["b"]);
  expect(openEod({ date: "d", enabled: false, open: 1, items })).toEqual([]);
  expect(openEod(null)).toEqual([]);
});

test("home itinerary: a queued tick on an entry shows; a queued clock form counts", () => {
  const it = applyPendingItinerary([{ type: "entry", id: "e1", title: "A", done: false }], [q({ path: "/itinerary/e1/status", json: { status: "done" } })]);
  expect(it.done).toBe(1);
  const un = applyPendingItinerary([{ type: "entry", id: "e1", title: "A", done: true }], [q({ path: "/itinerary/e1/status", json: { status: "planned" } })]);
  expect(un.done).toBe(0);
  const c = applyPendingClock({ has_employee: true } as any, [q({ path: "/hr/me/clock", form: { action: "in" }, captured_at: "2026-12-14T08:00:00+08:00" })]);
  expect(c.clock.time_in).toBe("2026-12-14T08:00:00+08:00");
});

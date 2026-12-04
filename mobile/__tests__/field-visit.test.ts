/// <reference types="jest" />
// MOB-03 / MOB-05 visit rules: optimistic overlay of queued writes, notes validation, site notes, sorting.
import { formatDistance, overlayVisit, siteNote, sortVisits, validateCancelReason, validateNotes, visitGroup, formatWhen, Visit } from "../src/features/field/visit";
import { noticeFor } from "../src/features/field/notices";

const planned: Visit = { id: "vis_1", customer_name: "Acme", status: "planned", notes: null };
const w = (path: string, status: "waiting" | "sending" | "parked" = "waiting", json?: unknown, error?: string) =>
  ({ id: path + status, label: path, path, status, json, error });

test("group name matches the outbox group the screens use", () => {
  expect(visitGroup("vis_9")).toBe("visit:vis_9");
});

test("a queued check-in shows the visit as checked in before the server answers", () => {
  expect(overlayVisit(planned, [w("/field/visits/vis_1/check-in")]).status).toBe("checked_in");
});

test("queued notes show after a check-in, and are ignored while the visit is still planned", () => {
  const afterCheckIn = overlayVisit(planned, [w("/field/visits/vis_1/check-in"), w("/field/visits/vis_1/notes", "waiting", { notes: "Met the buyer" })]);
  expect(afterCheckIn.notes).toBe("Met the buyer");
  const notYet = overlayVisit(planned, [w("/field/visits/vis_1/notes", "waiting", { notes: "Too early" })]);
  expect(notYet.notes).toBeNull();
  expect(notYet.status).toBe("planned");
});

test("a parked item stops the overlay, like the outbox stops that group", () => {
  const r = overlayVisit(planned, [w("/field/visits/vis_1/check-in", "parked", undefined, "Visit is completed"), w("/field/visits/vis_1/check-out")]);
  expect(r.status).toBe("planned");
});

test("check-out and cancel are reflected only from the matching state", () => {
  const checkedIn: Visit = { ...planned, status: "checked_in" };
  expect(overlayVisit(checkedIn, [w("/field/visits/vis_1/check-out")]).status).toBe("completed");
  expect(overlayVisit(planned, [w("/field/visits/vis_1/cancel")]).status).toBe("cancelled");
  expect(overlayVisit(checkedIn, [w("/field/visits/vis_1/cancel")]).status).toBe("checked_in");
});

test("a queued recording is flagged once the visit is checked in", () => {
  expect(overlayVisit({ ...planned, status: "checked_in" }, [w("/field/visits/vis_1/recording")]).recordingQueued).toBe(true);
  expect(overlayVisit(planned, [w("/field/visits/vis_1/recording")]).recordingQueued).toBe(false);
});

test("notes validation mirrors the server's 3..20000 characters", () => {
  expect(validateNotes("  ab ")).toMatch(/at least 3/);
  expect(validateNotes("abc")).toBeNull();
  expect(validateNotes("x".repeat(20001))).toMatch(/under 20,000/);
  expect(validateNotes("x".repeat(20000))).toBeNull();
});

test("a cancellation needs a reason", () => {
  expect(validateCancelReason("  no")).not.toBeNull();
  expect(validateCancelReason("Customer on leave")).toBeNull();
});

test("site note: inside, outside (flagged but allowed), or no map pin", () => {
  expect(siteNote({ in_radius: true, distance_m: 42 })).toEqual({ tone: "ok", text: "At the customer site, about 42 m away" });
  const out = siteNote({ in_radius: false, distance_m: 812, radius_m: 500 });
  expect(out?.tone).toBe("warn");
  expect(out?.text).toContain("Outside 500 m");
  expect(siteNote({ in_radius: null, distance_m: null })?.tone).toBe("info");
  expect(siteNote(null)).toBeNull();
});

test("planned visits come first, soonest first; the rest most recent first", () => {
  const items = [
    { id: "a", status: "completed", planned_at: "2026-12-01T09:00:00Z" },
    { id: "b", status: "planned", planned_at: "2026-12-09T09:00:00Z" },
    { id: "c", status: "planned", planned_at: "2026-12-07T09:00:00Z" },
    { id: "d", status: "cancelled", planned_at: "2026-12-04T09:00:00Z" },
  ];
  const { planned: p, recent } = sortVisits(items);
  expect(p.map((v) => v.id)).toEqual(["c", "b"]);
  expect(recent.map((v) => v.id)).toEqual(["d", "a"]);
});

test("formatWhen handles missing and bad dates", () => {
  expect(formatWhen(null)).toBe("No date set");
  expect(formatWhen("not a date")).toBe("No date set");
  expect(formatWhen("2026-12-05T14:30:00")).toMatch(/^Dec 5, 2026 14:30$/);
});

test("notices: sent, waiting (offline wording), parked (server reason)", () => {
  expect(noticeFor({ status: "sent" }).tone).toBe("ok");
  expect(noticeFor({ status: "waiting" })).toEqual({ tone: "warn", text: "Saved offline, will sync" });
  expect(noticeFor({ status: "sending" }).text).toBe("Saved offline, will sync");
  expect(noticeFor({ status: "parked", error: "Visit is completed" })).toEqual({ tone: "error", text: "Visit is completed" });
});

test("distances above 1000 m read in km", () => {
  expect(formatDistance(42)).toBe("42 m");
  expect(formatDistance(999.6)).toBe("1000 m");
  expect(formatDistance(1520)).toBe("1.5 km");
  expect(formatDistance(23_400)).toBe("23 km");
  expect(siteNote({ in_radius: false, distance_m: 12_345, radius_m: 500 })?.text).toBe("Outside 500 m (about 12 km away). Flagged for review.");
});

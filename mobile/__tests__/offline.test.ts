/// <reference types="jest" />
// P20: queued work shows on screen at once; late records carry a "Sent offline" note.
import { applyPendingClock, applyPendingItinerary, offlineNote, pendingPosts } from "../src/features/home/offline";

const q = (o: any) => ({ id: "1", label: "x", status: "waiting", created_at: "2026-12-09T08:00:00+08:00", ...o });

test("a queued clock-out applies to the clock at once", () => {
  const r = applyPendingClock({ has_employee: true, time_in: "2026-12-09T00:00:00Z" } as any,
    [q({ path: "/hr/me/clock", json: { action: "out" }, captured_at: "2026-12-09T17:30:00+08:00" })]);
  expect(r.clock.time_out).toBe("2026-12-09T17:30:00+08:00");
  expect(r.waiting).toBe(true);
});

test("queued visit check-out ticks the itinerary; queued stories become waiting posts", () => {
  const it = applyPendingItinerary([{ type: "visit", id: "v1", title: "A", done: false }], [q({ path: "/field/visits/v1/check-out" })]);
  expect(it.done).toBe(1);
  const posts = pendingPosts([q({ path: "/activity/stories", form: { body: "Met buyer" }, captured_at: "2026-12-09T09:00:00+08:00" })], { id: "u" });
  expect(posts[0].post.body).toBe("Met buyer");
});

test("offline note names the delivery time, nothing for live records", () => {
  expect(offlineNote(null)).toBeNull();
  expect(offlineNote({ received_at: "2026-12-09T11:40:00+08:00" })).toMatch(/^Sent offline, delivered /);
});

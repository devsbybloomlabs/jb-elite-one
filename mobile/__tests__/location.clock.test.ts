/// <reference types="jest" />
// MOB-06: one clock-in per day, so after clocking out the day reads "out" and the app offers no second clock-in.
jest.mock("../src/lib/storage", () => ({ storage: { get: async () => null, set: async () => {}, remove: async () => {}, keys: async () => [] } }));
jest.mock("../src/lib/files", () => ({ keepFile: async (u: string) => u, dropFile: async () => {}, fileReadable: async () => true }));
import { clockState } from "../src/features/location/tracking";

test("clock state for today", () => {
  expect(clockState(null)).toBe("none");
  expect(clockState({ time_in: "2026-12-05T00:30:00Z", time_out: null })).toBe("in");
  expect(clockState({ time_in: "2026-12-05T00:30:00Z", time_out: "2026-12-05T09:30:00Z" })).toBe("out");
});

/* P21 G: the welcome's greeting follows the company timezone, it is taken once per sign-in and never at Off, and
   onboarding is due until finished or skipped. */
import { act } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import { dateLine, greeting, groupByDepartment, onboardingDue, queueWelcome, takeWelcome } from "@/lib/arrival";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})), get: jest.fn(() => Promise.resolve({ data: { items: [] } })) }, getToken: () => null, errorText: (e) => String(e) }));

const level = (l) => act(() => { __setLevelForTests(l); });
afterEach(() => { level("full"); sessionStorage.clear(); });

test("greeting and date use the company timezone, not the browser's", () => {
  const at = new Date("2026-12-10T23:30:00Z");  // 07:30 on the 11th in Manila
  expect(greeting(at, "Asia/Manila")).toBe("Good morning");
  expect(greeting(at, "UTC")).toBe("Good evening");
  expect(dateLine(at, "Asia/Manila")).toMatch(/Friday/);
  expect(greeting(new Date("2026-12-10T06:00:00Z"), "Asia/Manila")).toBe("Good afternoon");
});

test("a queued welcome is taken once, and none is queued at Off", () => {
  level("full");
  queueWelcome({ name: "Grace Lim", role_ids: ["hr_officer"] }, "Asia/Manila", "/");
  const w = takeWelcome();
  expect(w).toMatchObject({ name: "Grace Lim", tz: "Asia/Manila", next: "/" });
  expect(takeWelcome()).toBeNull();  // a reload finds nothing
  level("off");
  queueWelcome({ name: "Grace Lim" }, "Asia/Manila");
  expect(takeWelcome()).toBeNull();
});

test("onboarding is due until done or skipped", () => {
  expect(onboardingDue(null)).toBe(false);
  expect(onboardingDue({ id: "u1", prefs: {} })).toBe(true);
  expect(onboardingDue({ id: "u1", prefs: { onboarding: { step: 3 } } })).toBe(true);
  expect(onboardingDue({ id: "u1", prefs: { onboarding: { step: 5, done_at: "2026-12-10T01:00:00Z" } } })).toBe(false);
  expect(onboardingDue({ id: "u1", prefs: { onboarding: { step: 2, skipped: true } } })).toBe(false);
});

test("demo accounts group by department, leadership first", () => {
  const groups = groupByDepartment([
    { id: "a", department: "Sales" }, { id: "b", department: null }, { id: "c", department: "HR" }, { id: "d", department: "Sales" },
  ]);
  expect(groups.map(([d, us]) => [d, us.map((u) => u.id)])).toEqual([["Leadership", ["b"]], ["Sales", ["a", "d"]], ["HR", ["c"]]]);
});

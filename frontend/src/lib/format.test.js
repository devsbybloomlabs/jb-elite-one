import { companyYear, fmtCalendar, fmtDateOrDash, fmtWhole, isNumeric, localMonth } from "./format";

test("isNumeric accepts a nine-digit money value and rejects words (UI4-3)", () => {
  expect(isNumeric(fmtWhole(73250000000, "PHP"))).toBe(true);  // PHP 732,500,000 with a no-break space
  expect(isNumeric("92%")).toBe(true);
  expect(isNumeric(18)).toBe(true);
  expect(isNumeric("Not started yet")).toBe(false);
});

test("calendar helpers read a day as that day, whatever the zone (UI4-4)", () => {
  expect(fmtCalendar("2026-12-14", { weekday: "short" })).toBe("Mon");
  expect(fmtCalendar("2026-12-14")).toBe("Dec 14, 2026");
  expect(fmtDateOrDash(null)).toBe("-");
  expect(fmtDateOrDash("2026-12-05T10:00:00Z")).toBe("Dec 5, 2026");
  expect(localMonth(1, new Date("2026-01-10T12:00:00Z"))).toBe("2025-12");
  expect(companyYear()).toBeGreaterThan(2025);
});

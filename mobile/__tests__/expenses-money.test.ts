/// <reference types="jest" />
// Money parsing and formatting for claims: integer minor units, no float drift, local dates.
import { formatMinor, isCalendarDate, localISODate, majorText, parseAmount, parseMajor } from "../src/features/expenses/money";

test("parses major units to minor integers", () => {
  expect(parseMajor("1250")).toBe(125000);
  expect(parseMajor("1250.5")).toBe(125050);
  expect(parseMajor("1,234.56")).toBe(123456);
  expect(parseMajor(" 0.01 ")).toBe(1);
  expect(parseMajor("0.1")).toBe(10);
});

test("rejects zero, negatives, too many decimals, garbage and amounts over the limit", () => {
  for (const bad of ["", "0", "0.00", "-5", "12.345", "abc", "1e3", ".5", "1000000000000"]) {
    expect(parseMajor(bad)).toBeNull();
  }
});

test("decimal inputs that drift as floats stay exact", () => {
  expect(parseMajor("19.99")).toBe(1999);
  expect(parseMajor("4.35")).toBe(435);
});

test("formats with grouping and currency", () => {
  expect(formatMinor(123456, "PHP")).toBe("PHP 1,234.56");
  expect(formatMinor(5, "USD")).toBe("USD 0.05");
  expect(formatMinor(100000000, "SGD")).toBe("SGD 1,000,000.00");
  expect(formatMinor(null, "PHP")).toBe("No amount");
});

test("majorText is the inverse of parseMajor for prefilled fields", () => {
  expect(majorText(123450)).toBe("1234.50");
  expect(parseMajor(majorText(98765))).toBe(98765);
});

test("calendar date checks reject impossible days", () => {
  expect(isCalendarDate("2026-02-28")).toBe(true);
  expect(isCalendarDate("2026-02-30")).toBe(false);
  expect(isCalendarDate("2026-13-01")).toBe(false);
  expect(isCalendarDate("01/12/2026")).toBe(false);
});

test("local date uses the device's calendar day, not UTC", () => {
  expect(localISODate(new Date(2026, 11, 5, 23, 30))).toBe("2026-12-05");
});

test("commas only as thousands separators", () => {
  expect(parseMajor("1,234.50")).toBe(123450);
  expect(parseMajor("12,345,678")).toBe(1234567800);
  for (const bad of ["1,2,3", "12,34", "1234,567", ",123", "1,23.4"]) expect(parseMajor(bad)).toBeNull();
  expect(parseAmount("1,2,3")).toEqual({ error: "Use commas only between thousands, for example 1,234.50" });
});

test("zero says it must be more than 0", () => {
  expect(parseAmount("0")).toEqual({ error: "Amount must be more than 0" });
  expect(parseAmount("0.00")).toEqual({ error: "Amount must be more than 0" });
  expect(parseAmount("")).toEqual({ error: "Enter the amount, for example 1250.00" });
});

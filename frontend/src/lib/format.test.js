import { fmtWhole, isNumeric } from "./format";

test("isNumeric accepts a nine-digit money value and rejects words (UI4-3)", () => {
  expect(isNumeric(fmtWhole(73250000000, "PHP"))).toBe(true);  // PHP 732,500,000 with a no-break space
  expect(isNumeric("92%")).toBe(true);
  expect(isNumeric(18)).toBe(true);
  expect(isNumeric("Not started yet")).toBe(false);
});

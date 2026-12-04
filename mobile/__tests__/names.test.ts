/// <reference types="jest" />
import { greetingName } from "../src/lib/names";

test("greets by first name, or the full name when it starts with an initial", () => {
  expect(greetingName("Paolo Garcia")).toBe("Paolo");
  expect(greetingName("J. Briones Jr.")).toBe("J. Briones Jr.");
  expect(greetingName("J Briones")).toBe("J Briones");
  expect(greetingName("  Grace   Lim ")).toBe("Grace");
  expect(greetingName(null)).toBe("");
});

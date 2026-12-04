/// <reference types="jest" />
// MOB-01: tabs and actions follow the same permission rule as the backend (core/rbac.py), including "*" wildcards.
import { allows } from "../src/lib/rbac";

test("module and action match", () => {
  expect(allows({ field: ["view", "create"] }, "field")).toBe(true);
  expect(allows({ field: ["view"] }, "field", "create")).toBe(false);
  expect(allows({ field: ["view"] }, "service")).toBe(false);
});

test("a wildcard action allows every action on that module", () => {
  expect(allows({ service: ["*"] }, "service", "approve")).toBe(true);
});

test("a wildcard module key applies to every module (super admin)", () => {
  expect(allows({ "*": ["*"] }, "expenses")).toBe(true);
  expect(allows({ "*": ["view"] }, "field")).toBe(true);
  expect(allows({ "*": ["view"] }, "field", "delete")).toBe(false);
});

test("no permissions loaded means nothing is allowed", () => {
  expect(allows(null, "field")).toBe(false);
  expect(allows({}, "field")).toBe(false);
});

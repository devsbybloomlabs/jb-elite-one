/// <reference types="jest" />
// Approvals on the phone: a reject needs a reason, and a queued decision shows before the server answers.
import { queuedDecision, validateDecision } from "../src/features/approvals/decision";

test("approving needs no reason", () => {
  expect(validateDecision(true, "")).toBeNull();
});

test("rejecting needs a reason", () => {
  expect(validateDecision(false, "   ")).toMatch(/reason/);
  expect(validateDecision(false, "Receipt is blurry")).toBeNull();
});

test("a long reason is refused locally", () => {
  expect(validateDecision(true, "x".repeat(1001))).toMatch(/under 1000/);
});

test("queued decision for this approval, ignoring parked ones", () => {
  const pending = [
    { path: "/approvals/apr_1/decide", status: "waiting", json: { approve: true } },
    { path: "/approvals/apr_2/decide", status: "waiting", json: { approve: false } },
  ];
  expect(queuedDecision(pending, "apr_1")).toBe("approved");
  expect(queuedDecision(pending, "apr_2")).toBe("rejected");
  expect(queuedDecision(pending, "apr_3")).toBeNull();
  expect(queuedDecision([{ path: "/approvals/apr_1/decide", status: "parked", json: { approve: true } }], "apr_1")).toBeNull();
});

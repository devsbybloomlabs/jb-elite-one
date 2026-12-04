// Approve / reject rules on the phone. Reject needs a reason (the server refuses one without it).
export const MAX_COMMENT = 1000;

/** Inline error for the decision form, or null when it can be sent. */
export function validateDecision(approve: boolean, comment: string): string | null {
  const c = comment.trim();
  if (!approve && !c) return "Add a reason so the requester knows why";
  if (c.length > MAX_COMMENT) return `Keep the reason under ${MAX_COMMENT} characters`;
  return null;
}

/** The decision already queued for this approval, if any (not parked ones: those were refused). */
export function queuedDecision(
  pending: { path: string; status: string; json?: unknown }[],
  approvalId: string,
): "approved" | "rejected" | null {
  const path = `/approvals/${approvalId}/decide`;
  const live = pending.filter((p) => p.path === path && p.status !== "parked");
  const last = live[live.length - 1];
  if (!last) return null;
  return (last.json as { approve?: boolean } | undefined)?.approve ? "approved" : "rejected";
}

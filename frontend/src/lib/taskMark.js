/**
 * A task's status as a Status Mark (P21 H2): Not started is a dashed ring, In progress a turning arc, On hold a still
 * part arc, Completed a drawn check, Abandoned a cross. Used by the Tasks list and the Home itinerary.
 *
 *   <StatusMark {...taskMark(t.status)} />
 */
const MARKS = {
  open: { status: "pending", label: "Not started" },
  in_progress: { status: "running", label: "In progress" },
  on_hold: { status: "running", progress: 0.35, label: "On hold" },
  done: { status: "done", label: "Completed" },
  abandoned: { status: "failed", label: "Abandoned" },
};

export const taskMark = (status) => MARKS[status] || MARKS.open;

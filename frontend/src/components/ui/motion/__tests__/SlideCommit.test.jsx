/* P21 H1: SlideCommit keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import SlideCommit from "../SlideCommit";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("Enter commits without dragging", () => {
  const onCommit = jest.fn();
  render(<SlideCommit onCommit={onCommit}>Slide to approve</SlideCommit>);
  userEvent.tab();
  userEvent.keyboard("{enter}");
  expect(onCommit).toHaveBeenCalledTimes(1);
});

test("at Off it is a plain button: no knob, no Done pill", async () => {
  level("off");
  const onCommit = jest.fn(() => true);
  const { container } = render(<SlideCommit onCommit={onCommit}>Slide to approve</SlideCommit>);
  expect(container.querySelector(".cursor-grab")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /Slide to approve/ }));
  expect(onCommit).toHaveBeenCalled();
  expect(container.querySelector(".jb-done-pill")).toBeNull();
});

/* P21 H2: payouts (`requireSlide`) are slid or committed from the keyboard; a pointer click only nudges the knob. */
test("requireSlide: a click nudges, Enter commits", () => {
  const onCommit = jest.fn();
  const { container } = render(<SlideCommit requireSlide onCommit={onCommit} hint="Slide to pay, or press Enter">Mark paid</SlideCommit>);
  const btn = screen.getByRole("button", { name: "Mark paid" });
  expect(btn).toHaveAccessibleDescription("Slide to pay, or press Enter");
  fireEvent.click(btn, { detail: 1 });
  expect(onCommit).not.toHaveBeenCalled();
  expect(container.querySelector(".jb-slide-nudge")).not.toBeNull();
  userEvent.tab();
  userEvent.keyboard("{enter}");
  expect(onCommit).toHaveBeenCalledTimes(1);
});

test("requireSlide at Off: an ordinary button that a click commits (the dialog is the confirm)", () => {
  level("off");
  const onCommit = jest.fn();
  render(<SlideCommit requireSlide onCommit={onCommit}>Mark paid</SlideCommit>);
  const btn = screen.getByRole("button", { name: "Mark paid" });
  expect(btn).not.toHaveAttribute("aria-describedby");
  fireEvent.click(btn, { detail: 1 });
  expect(onCommit).toHaveBeenCalledTimes(1);
});

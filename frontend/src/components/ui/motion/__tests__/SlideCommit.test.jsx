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

/* P21 H1: StatusMark keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, render, screen } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import StatusMark from "../StatusMark";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("is a named image (nothing to focus)", () => {
  render(<StatusMark status="done" />);
  const mark = screen.getByRole("img");
  expect(mark).toHaveAttribute("data-status", "done");
  expect(mark.getAttribute("aria-label")).toBeTruthy();
});

test("at Off a running mark does not spin and a done tick is already drawn", () => {
  level("off");
  const { container, rerender } = render(<StatusMark status="running" label="Running" />);
  expect(container.querySelector(".jb-mark-spin")).toBeNull();
  rerender(<StatusMark status="done" label="Done" />);
  expect(container.querySelector(".jb-mark-draw")).toBeNull();
  expect(container.querySelector("path")).toBeInTheDocument();
});

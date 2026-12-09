/* P21 H1: GhostFibers keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import GhostFibers from "../GhostFibers";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("at Full it draws one hidden canvas that takes no focus", () => {
  const { container } = render(<GhostFibers />);
  const canvas = container.querySelector("canvas");
  expect(canvas).toHaveAttribute("aria-hidden");
  userEvent.tab();
  expect(document.body).toHaveFocus();
});

test("at Light and Off nothing mounts", () => {
  level("light");
  const { container, rerender } = render(<GhostFibers />);
  expect(container.querySelector("canvas")).toBeNull();
  level("off");
  rerender(<GhostFibers />);
  expect(container.querySelector("canvas")).toBeNull();
});

/* P21 H1: FuseButton keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import FuseButton from "../FuseButton";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

afterEach(() => jest.useRealTimers());

test("Enter starts the fuse, Enter again undoes, and it commits when the window ends", () => {
  jest.useFakeTimers();
  const onCommit = jest.fn();
  const onUndo = jest.fn();
  render(<FuseButton label="Approve" onCommit={onCommit} onUndo={onUndo} undoWindow={3000} />);
  userEvent.tab();
  userEvent.keyboard("{enter}");
  const btn = screen.getByRole("button");
  expect(btn).toHaveAttribute("data-phase", "fused");
  userEvent.keyboard("{enter}");
  expect(onUndo).toHaveBeenCalled();
  expect(btn).toHaveAttribute("data-phase", "idle");
  userEvent.keyboard("{enter}");
  act(() => { jest.advanceTimersByTime(3100); });
  expect(onCommit).toHaveBeenCalledTimes(1);
  expect(btn).toHaveAttribute("data-phase", "done");
});

test("at Off the fuse is a countdown in words, no burning edge", () => {
  jest.useFakeTimers();
  level("off");
  const { container } = render(<FuseButton label="Approve" undoWindow={6000} />);
  fireEvent.click(screen.getByRole("button"));
  expect(screen.getByRole("button")).toHaveTextContent("Undo (6)");
  expect(container.querySelector(".jb-fuse")).toBeNull();
});

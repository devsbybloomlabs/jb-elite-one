/* P21 H1: RubberSegment keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import RubberSegment from "../RubberSegment";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

const items = [{ value: "a", label: "Alpha" }, { value: "b", label: "Beta" }, { value: "c", label: "Gamma" }];

test("arrow keys choose the next option, like native radios", () => {
  const onChange = jest.fn();
  render(<RubberSegment aria-label="Pick" items={items} value="a" onChange={onChange} />);
  const alpha = screen.getByRole("radio", { name: "Alpha" });
  expect(alpha).toHaveAttribute("aria-checked", "true");
  alpha.focus();
  fireEvent.keyDown(alpha, { key: "ArrowRight" });
  expect(onChange).toHaveBeenCalledWith("b", 1);
  expect(screen.getByRole("radio", { name: "Beta" })).toHaveFocus();
  fireEvent.keyDown(screen.getByRole("radio", { name: "Beta" }), { key: "End" });
  expect(onChange).toHaveBeenLastCalledWith("c", 2);
});

test("at Off the thumb jumps (no transition)", () => {
  level("off");
  const { container, rerender } = render(<RubberSegment aria-label="Pick" items={items} value="a" onChange={() => {}} />);
  rerender(<RubberSegment aria-label="Pick" items={items} value="c" onChange={() => {}} />);
  expect(container.querySelector("[data-rubber-thumb]").style.transition).toBe("none");
  expect(screen.getByRole("radio", { name: "Gamma" })).toHaveAttribute("aria-checked", "true");
});

// P21 H2: rows that were pressed-button groups stay buttons (specs and people find them as buttons)
test("pressed: a group of toggle buttons; arrows still move", () => {
  const onChange = jest.fn();
  render(<RubberSegment pressed aria-label="View" items={[{ value: "s", label: "Simplified", testid: "v-s" }, { value: "f", label: "Full", testid: "v-f" }]} value="s" onChange={onChange} />);
  expect(screen.getByRole("group", { name: "View" })).toBeInTheDocument();
  const simplified = screen.getByRole("button", { name: "Simplified" });
  expect(simplified).toHaveAttribute("aria-pressed", "true");
  expect(simplified).toHaveAttribute("data-testid", "v-s");
  expect(screen.getByRole("button", { name: "Full" })).not.toHaveAttribute("tabindex", "-1");
  fireEvent.keyDown(simplified, { key: "ArrowRight" });
  expect(onChange).toHaveBeenCalledWith("f", 1);
  expect(screen.queryByRole("radio")).toBeNull();
});

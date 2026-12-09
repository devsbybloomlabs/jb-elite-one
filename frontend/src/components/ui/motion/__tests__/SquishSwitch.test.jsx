/* P21 H1: SquishSwitch keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import SquishSwitch from "../SquishSwitch";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("Space toggles it from the keyboard", () => {
  const onCheckedChange = jest.fn();
  render(<SquishSwitch aria-label="Sounds" onCheckedChange={onCheckedChange} />);
  userEvent.tab();
  const sw = screen.getByRole("switch", { name: "Sounds" });
  expect(sw).toHaveFocus();
  userEvent.keyboard("{space}");
  expect(onCheckedChange).toHaveBeenCalledWith(true);
  expect(sw).toHaveAttribute("aria-checked", "true");
  expect(sw).toHaveAttribute("data-state", "checked");
});

test("at Off it flips without the squash", () => {
  level("off");
  const { container } = render(<SquishSwitch aria-label="Sounds" />);
  fireEvent.click(screen.getByRole("switch"));
  expect(screen.getByRole("switch")).toHaveAttribute("aria-checked", "true");
  expect(container.querySelector(".jb-squish")).toBeNull();
});

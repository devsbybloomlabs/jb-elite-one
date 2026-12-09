/* P21 H1: GlideSelect keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import GlideSelect from "../GlideSelect";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

const options = [{ value: "a", label: "Alpha" }, { value: "b", label: "Beta" }, { value: "c", label: "Gamma" }];

test("opens, moves and picks from the keyboard", () => {
  const onChange = jest.fn();
  render(<GlideSelect aria-label="Business" value="a" onChange={onChange} options={options} />);
  const box = screen.getByRole("combobox", { name: "Business" });
  box.focus();
  fireEvent.keyDown(box, { key: "ArrowDown" });
  expect(box).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByRole("listbox")).toBeInTheDocument();
  fireEvent.keyDown(box, { key: "ArrowDown" });
  expect(box.getAttribute("aria-activedescendant")).toMatch(/-1$/);
  fireEvent.keyDown(box, { key: "Enter" });
  expect(onChange).toHaveBeenCalledWith("b");
  expect(screen.queryByRole("listbox")).toBeNull();
});

test("at Off the menu appears without the pop", () => {
  level("off");
  render(<GlideSelect aria-label="Business" value="a" onChange={() => {}} options={options} />);
  fireEvent.click(screen.getByRole("combobox"));
  const list = screen.getByRole("listbox");
  expect(list).not.toHaveClass("jb-glide-pop");
  expect(screen.getByRole("option", { name: "Alpha" })).toHaveAttribute("aria-selected", "true");
});

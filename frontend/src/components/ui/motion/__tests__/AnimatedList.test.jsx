/* P21 H1: AnimatedList keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import AnimatedList from "../AnimatedList";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

const items = [{ id: 1, name: "One" }, { id: 2, name: "Two" }, { id: 3, name: "Three" }];

test("arrows move and Enter picks", () => {
  const onItemSelect = jest.fn();
  render(<AnimatedList aria-label="Alerts" items={items} renderItem={(it) => it.name} onItemSelect={onItemSelect} />);
  const list = screen.getByRole("listbox", { name: "Alerts" });
  act(() => list.focus());
  fireEvent.keyDown(list, { key: "ArrowDown" });
  fireEvent.keyDown(list, { key: "Enter" });
  expect(onItemSelect).toHaveBeenCalledWith(items[1], 1);
  expect(screen.getByRole("option", { name: "Two" })).toHaveAttribute("aria-selected", "true");
});

test("at Off rows are there without the pop", () => {
  level("off");
  const { container } = render(<AnimatedList items={items} renderItem={(it) => it.name} />);
  expect(screen.getAllByRole("option")).toHaveLength(3);
  expect(container.querySelector(".jb-list-pop")).toBeNull();
});

/* P21 H2: kind="list" for rows with their own buttons; the pop still applies at Full. */
test("kind list is a plain list of items that keep their own buttons", () => {
  const onClick = jest.fn();
  const { container } = render(<AnimatedList kind="list" aria-label="Alerts" items={items} renderItem={(it) => <button type="button" onClick={onClick}>{it.name}</button>} />);
  expect(screen.getByRole("list", { name: "Alerts" })).toBeInTheDocument();
  expect(screen.getAllByRole("listitem")).toHaveLength(3);
  expect(screen.queryByRole("option")).toBeNull();
  expect(container.querySelectorAll(".jb-list-pop")).toHaveLength(3);
  fireEvent.click(screen.getByRole("button", { name: "Two" }));
  expect(onClick).toHaveBeenCalled();
});

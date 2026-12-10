/* P21 H1: StarBorder keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import StarBorder from "../StarBorder";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("as a button it keeps the keyboard", () => {
  const onClick = jest.fn();
  render(<StarBorder as="button" type="button" onClick={onClick}>Ask JB AI</StarBorder>);
  userEvent.tab();
  userEvent.keyboard("{enter}");
  expect(onClick).toHaveBeenCalled();
});

test("at Off the star stands still", () => {
  level("off");
  const { container } = render(<StarBorder>Badge</StarBorder>);
  expect(container.firstChild).toHaveAttribute("data-star-border", "still");
  expect(container.firstChild).toHaveClass("jb-star-still");
});

// P21 H2: StarBorder took over MovingBorder's `on`
test("on false renders the child alone", () => {
  const { container } = render(<StarBorder on={false}><button type="button">New task</button></StarBorder>);
  expect(container.querySelector("[data-star-border]")).toBeNull();
  expect(container.querySelector("button")).toHaveTextContent("New task");
});

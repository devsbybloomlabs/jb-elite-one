/* P21 H1: MagicBento keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
// react-router-dom 7 ships exports Jest 27 cannot resolve; a plain anchor stands in for Link
jest.mock("react-router-dom", () => ({ Link: ({ to, ...p }) => require("react").createElement("a", { href: to, ...p }) }), { virtual: true });
import MagicBento from "../MagicBento";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

const items = [{ key: "a", label: "Sales", title: "12", href: "/sales" }, { key: "b", label: "Open tickets", title: "4" }];

test("a card with a link is reached and followed from the keyboard", () => {
  render(<MagicBento items={items} />);
  userEvent.tab();
  const link = screen.getByRole("link");
  expect(link).toHaveFocus();
  expect(link).toHaveAttribute("href", "/sales");
});

test("at Off the cards are plain: no glow, no particles", () => {
  level("off");
  const { container } = render(<MagicBento items={items} />);
  expect(container.querySelector(".jb-spotlight")).toBeNull();
  fireEvent.pointerEnter(screen.getByRole("link"));
  expect(container.querySelector("canvas")).toBeNull();
  expect(screen.getByText("Open tickets")).toBeInTheDocument();
});

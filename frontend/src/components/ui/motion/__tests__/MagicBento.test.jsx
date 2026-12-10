/* P21 H1: MagicBento keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
// react-router-dom 7 ships exports Jest 27 cannot resolve; a plain anchor stands in for Link
jest.mock("react-router-dom", () => ({ Link: ({ to, ...p }) => require("react").createElement("a", { href: to, ...p }) }), { virtual: true });
import MagicBento, { BentoCard } from "../MagicBento";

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

// P21 H2: a first-screen figure keeps its own look (plain), its test id and its link; glow only at Full
test("plain cards keep the caller's look, test id and link", () => {
  const { container } = render(<MagicBento as="ul"><li><BentoCard plain href="/sales?open=1" data-testid="fig" className="bg-ink-800 p-3.5">12</BentoCard></li></MagicBento>);
  const link = screen.getByTestId("fig");
  expect(link).toHaveAttribute("href", "/sales?open=1");
  expect(link).not.toHaveClass("card");
  expect(link).toHaveClass("jb-spotlight");
  expect(container.firstChild.tagName).toBe("UL");
});

test("at Light a plain card has no glow", () => {
  level("light");
  render(<BentoCard plain as="div" data-testid="fig">12</BentoCard>);
  expect(screen.getByTestId("fig")).not.toHaveClass("jb-spotlight");
  expect(screen.getByTestId("fig").tagName).toBe("DIV");
});

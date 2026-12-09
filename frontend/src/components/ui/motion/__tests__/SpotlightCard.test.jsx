/* P21 H1: SpotlightCard keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, render } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import SpotlightCard from "../SpotlightCard";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("as a button it stays a button for the keyboard", () => {
  const onClick = jest.fn();
  render(<SpotlightCard as="button" type="button" onClick={onClick}>Open</SpotlightCard>);
  userEvent.tab();
  userEvent.keyboard("{enter}");
  expect(onClick).toHaveBeenCalled();
});

test("at Off there is no spotlight", () => {
  level("off");
  const { container } = render(<SpotlightCard>Card</SpotlightCard>);
  expect(container.firstChild).not.toHaveAttribute("data-spotlight");
  expect(container.firstChild).not.toHaveClass("jb-spotlight");
});

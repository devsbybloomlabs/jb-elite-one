/* P21 H1: SpecularButton keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import SpecularButton from "../SpecularButton";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("Enter presses it", () => {
  const onClick = jest.fn();
  render(<SpecularButton onClick={onClick}>Sign in</SpecularButton>);
  userEvent.tab();
  userEvent.keyboard("{enter}");
  expect(onClick).toHaveBeenCalled();
});

test("at Off it is a solid JB blue button with no rim light", () => {
  level("off");
  render(<SpecularButton>Sign in</SpecularButton>);
  const btn = screen.getByRole("button", { name: "Sign in" });
  expect(btn).not.toHaveAttribute("data-specular");
  expect(btn).not.toHaveClass("jb-specular");
  expect(btn).toHaveClass("bg-jb");
});

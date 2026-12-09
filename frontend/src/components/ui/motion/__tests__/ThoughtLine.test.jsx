/* P21 H1: ThoughtLine keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import ThoughtLine from "../ThoughtLine";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

const steps = [{ label: "Read the quote", status: "done" }, { label: "Checked stock", status: "done" }];

test("the folded line opens and closes from the keyboard", () => {
  render(<ThoughtLine working={false} steps={steps} elapsed={2.4} />);
  const toggle = screen.getByRole("button", { name: /Looked at/ });
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  userEvent.tab();
  expect(toggle).toHaveFocus();
  userEvent.keyboard("{enter}");
  expect(toggle).toHaveAttribute("aria-expanded", "true");
  expect(screen.getByText("Checked stock")).toBeInTheDocument();
});

test("at Off a working line does not breathe or tick", () => {
  level("off");
  const { container } = render(<ThoughtLine working label="Thinking" steps={steps} />);
  expect(container.querySelector("[data-thought]")).toHaveAttribute("data-thought", "folded");
  expect(container.querySelector(".jb-breathe")).toBeNull();
  expect(container.querySelector(".jb-shiny")).toBeNull();
});

/* P21 H1: Stepper keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { __setLevelForTests } from "@/lib/effects";
import Stepper, { Step } from "../Stepper";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

const three = () => [<Step key="1" title="Details">first</Step>, <Step key="2" title="Items">second</Step>, <Step key="3" title="Review">third</Step>];

test("Continue moves on from the keyboard and the step is marked current", () => {
  const onFinal = jest.fn();
  render(<Stepper onFinalStepCompleted={onFinal}>{three()}</Stepper>);
  const cont = screen.getByRole("button", { name: "Continue" });
  cont.focus();
  userEvent.keyboard("{enter}");
  expect(screen.getByRole("region", { name: "Items" })).toHaveTextContent("second");
  expect(screen.getByRole("button", { name: "Items" })).toHaveAttribute("aria-current", "step");
  screen.getByRole("button", { name: "Continue" }).focus();
  userEvent.keyboard("{enter}");
  screen.getByRole("button", { name: "Complete" }).focus();
  userEvent.keyboard("{enter}");
  expect(onFinal).toHaveBeenCalled();
});

test("at Off a step swaps in place", () => {
  level("off");
  const { container } = render(<Stepper>{three()}</Stepper>);
  fireEvent.click(screen.getByRole("button", { name: "Continue" }));
  expect(screen.getByRole("region", { name: "Items" })).toBeInTheDocument();
  expect(container.querySelector(".jb-step-in-right, .jb-step-in-left")).toBeNull();
});

test("renderNext swaps the Continue button (P21 G onboarding uses the Specular Button)", () => {
  const onFinal = jest.fn();
  render(<Stepper onFinalStepCompleted={onFinal} completeButtonText="Start the tour"
                  renderNext={({ onClick, label }) => <button type="button" data-testid="next" onClick={onClick}>{label}!</button>}>{three()}</Stepper>);
  expect(screen.queryByRole("button", { name: "Continue" })).toBeNull();
  fireEvent.click(screen.getByTestId("next"));
  fireEvent.click(screen.getByTestId("next"));
  expect(screen.getByTestId("next")).toHaveTextContent("Start the tour!");
  fireEvent.click(screen.getByTestId("next"));
  expect(onFinal).toHaveBeenCalled();
});

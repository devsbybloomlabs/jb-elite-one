/* P21 H1: LatticeLoader keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, render, screen } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import LatticeLoader from "../LatticeLoader";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

test("is a polite status with its label", () => {
  render(<LatticeLoader label="Reading the invoice" />);
  expect(screen.getByRole("status")).toHaveTextContent("Reading the invoice");
});

test("at Off the cells stand still", () => {
  level("off");
  const { container } = render(<LatticeLoader label="Working" />);
  expect(container.querySelector("[data-lattice]")).toHaveAttribute("data-lattice", "still");
  expect(container.querySelector(".jb-lattice-cell")).toBeNull();
});

// P21 H2: inside MultiStepLoader an outer status already speaks, so the lattice can be quiet
test("quiet drops the status role", () => {
  render(<LatticeLoader quiet label="Computing pay" />);
  expect(screen.queryByRole("status")).toBeNull();
  expect(screen.getByText("Computing pay")).toBeInTheDocument();
});

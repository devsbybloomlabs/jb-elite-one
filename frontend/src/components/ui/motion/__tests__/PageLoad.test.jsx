/* P21 H2: PageLoad stays quiet for a quick load, shows the lattice after 600 ms, and never changes its size. */
import { act, render } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import PageLoad from "../PageLoad";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => { jest.useFakeTimers(); level("full"); });
afterEach(() => { jest.useRealTimers(); level("full"); });

test("hidden until the load passes 600 ms, then the lattice shows", () => {
  const { container } = render(<PageLoad label="Loading" />);
  const box = container.firstChild;
  expect(box).toHaveAttribute("data-page-load", "wait");
  expect(box.querySelector("[data-lattice-loader]")).toHaveClass("invisible");
  act(() => { jest.advanceTimersByTime(650); });
  expect(box).toHaveAttribute("data-page-load", "slow");
  expect(box.querySelector("[data-lattice-loader]")).not.toHaveClass("invisible");
});

test("at Off the lattice stands still once it shows", () => {
  level("off");
  const { container } = render(<PageLoad overlay />);
  act(() => { jest.advanceTimersByTime(650); });
  expect(container.querySelector("[data-lattice]")).toHaveAttribute("data-lattice", "still");
});

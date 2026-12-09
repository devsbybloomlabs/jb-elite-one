/* P21 H1: BranchedMenu keeps its keyboard path and renders its end state at Motion and effects Off. */
import { act, fireEvent, render, screen } from "@testing-library/react";
import { __setLevelForTests } from "@/lib/effects";
import { useState } from "react";
import BranchedMenu from "../BranchedMenu";

jest.mock("@/lib/api", () => ({ api: { patch: jest.fn(() => Promise.resolve({})) }, getToken: () => null }));
const level = (l) => act(() => { __setLevelForTests(l); });
beforeEach(() => level("full"));
afterEach(() => level("full"));

const sections = [
  { key: "sales", label: "Sales", items: [{ key: "deals", label: "Deal Room", href: "/sales" }, { key: "field", label: "Fieldwork", href: "/field" }] },
  { key: "finance", label: "Finance", items: [{ key: "treasury", label: "Treasury", href: "/finance" }] },
];
function Menu(props) {
  const [open, setOpen] = useState(props.initial ?? null);
  return <BranchedMenu label="Modules" sections={sections} open={open} onOpenChange={setOpen} activeKey="field" />;
}

test("Right opens a section, Down reaches its links, Left goes back to the head", () => {
  render(<Menu />);
  const head = screen.getByRole("button", { name: "Sales" });
  head.focus();
  fireEvent.keyDown(head, { key: "ArrowRight" });
  expect(head).toHaveAttribute("aria-expanded", "true");
  fireEvent.keyDown(head, { key: "ArrowDown" });
  expect(screen.getByRole("link", { name: "Deal Room" })).toHaveFocus();
  fireEvent.keyDown(screen.getByRole("link", { name: "Deal Room" }), { key: "ArrowLeft" });
  expect(head).toHaveFocus();
  expect(screen.getByRole("link", { name: "Fieldwork" })).toHaveAttribute("aria-current", "page");
});

test("at Off a section opens without growing or drawing", () => {
  level("off");
  const { container } = render(<Menu initial="sales" />);
  expect(screen.getByRole("link", { name: "Fieldwork" })).toHaveAttribute("href", "/field");
  expect(container.querySelector(".jb-branch-grow, .jb-branch-trunk, .jb-branch-line")).toBeNull();
});

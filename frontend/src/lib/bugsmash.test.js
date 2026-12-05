import { applyTheme, bugsmashConfig, bugsmashEnabled, openBugSmash, startBugSmash } from "./bugsmash";

jest.mock("bugsmash-widget", () => ({ BugSmash: { init: jest.fn(), destroy: jest.fn() } }));
const { BugSmash } = require("bugsmash-widget");

const ON = { REACT_APP_BUGSMASH_ENABLED: "true", REACT_APP_BUGSMASH_PROJECT_ID: "p1" };

// A stand-in for the widget's markup: an open shadow root holding its trigger.
function fakeWidget({ disabled = false } = {}) {
  const host = document.createElement("div");
  host.id = "bugsmash-widget-root";
  const root = host.attachShadow({ mode: "open" });
  const wrap = document.createElement("div");
  wrap.className = "bs-trigger-wrap";
  const btn = document.createElement("button");
  btn.className = "bs-trigger";
  btn.disabled = disabled;
  btn.onclick = jest.fn();
  wrap.appendChild(btn);
  root.appendChild(wrap);
  document.body.appendChild(host);
  return { root, btn };
}

const tick = () => new Promise((r) => setTimeout(r, 0));

beforeEach(() => {
  jest.clearAllMocks();
  document.body.innerHTML = "";
});

test("off unless enabled and a project id is set", () => {
  expect(bugsmashConfig({})).toBeNull();
  expect(bugsmashConfig({ REACT_APP_BUGSMASH_ENABLED: "true" })).toBeNull();
  expect(bugsmashConfig({ REACT_APP_BUGSMASH_PROJECT_ID: "p1" })).toBeNull();
  expect(bugsmashEnabled({})).toBe(false);
  expect(bugsmashEnabled(ON)).toBe(true);
  startBugSmash({ REACT_APP_BUGSMASH_PROJECT_ID: "p1" })();
  expect(BugSmash.init).not.toHaveBeenCalled();
});

test("passes the signed-in user so the widget skips its name prompt", () => {
  expect(bugsmashConfig(ON, { name: "Ana", email: "ana@jbelite.demo" }).user).toEqual({ name: "Ana", email: "ana@jbelite.demo" });
  expect(bugsmashConfig(ON, { name: "Ana" }).user).toEqual({ name: "Ana" });
  expect(bugsmashConfig(ON, {}).user).toBeUndefined();
});

test("inits bottom-left with optional version, themes and hides the launcher, destroys on cleanup", async () => {
  const { root } = fakeWidget();
  BugSmash.init.mockResolvedValue(undefined);
  const stop = startBugSmash({ ...ON, REACT_APP_BUGSMASH_VERSION: "2" });
  expect(BugSmash.init).toHaveBeenCalledWith({ projectId: "p1", position: "bottom-left", version: "2" });
  await tick();
  const css = root.querySelector("#jb-bugsmash-theme").textContent;
  expect(css).toContain(".bs-trigger-wrap { display: none !important; }");
  expect(css).toContain("#1F99DD");
  expect(css).toContain("Manrope");
  stop();
  expect(BugSmash.destroy).toHaveBeenCalledTimes(1);
});

test("no theme after cleanup if init resolves late", async () => {
  const { root } = fakeWidget();
  let resolve;
  BugSmash.init.mockReturnValue(new Promise((r) => { resolve = r; }));
  const stop = startBugSmash(ON);
  stop();
  resolve();
  await tick();
  expect(root.querySelector("#jb-bugsmash-theme")).toBeNull();
});

test("theming is a no-op when the widget markup is not there, and adds one style only", () => {
  expect(applyTheme()).toBe(false);
  const { root } = fakeWidget();
  expect(applyTheme()).toBe(true);
  expect(applyTheme()).toBe(true);
  expect(root.querySelectorAll("style")).toHaveLength(1);
});

test("open clicks the widget's own trigger", () => {
  expect(openBugSmash()).toBe("missing");
  const { btn } = fakeWidget();
  expect(openBugSmash()).toBe("opened");
  expect(btn.onclick).toHaveBeenCalledTimes(1);
});

test("open reports paused when comments are off for that version", () => {
  const { btn } = fakeWidget({ disabled: true });
  expect(openBugSmash()).toBe("paused");
  expect(btn.onclick).not.toHaveBeenCalled();
});

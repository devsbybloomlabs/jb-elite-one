import { applyTheme, bugsmashConfig, bugsmashEnabled, bugsmashSettled, openBugSmash, startBugSmash } from "./bugsmash";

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
  await bugsmashSettled();
  expect(BugSmash.init).toHaveBeenCalledWith({ projectId: "p1", position: "bottom-left", version: "2" });
  const css = root.querySelector("#jb-bugsmash-theme").textContent;
  expect(css).toContain(".bs-trigger-wrap { display: none !important; }");
  expect(css).toContain("#1F99DD");
  expect(css).toContain("Manrope");
  stop();
  stop();
  await bugsmashSettled();
  expect(BugSmash.destroy).toHaveBeenCalledTimes(1);
});

test("StrictMode start, stop, start with a slow init leaves one widget: destroy waits for the init it cancels", async () => {
  const order = [];
  let release;
  BugSmash.init.mockImplementationOnce(() => { order.push("init1"); return new Promise((r) => { release = r; }); })
    .mockImplementationOnce(() => { order.push("init2"); return Promise.resolve(); });
  BugSmash.destroy.mockImplementation(() => order.push("destroy"));
  const stop1 = startBugSmash(ON);
  await tick();                       // init1 is in flight
  stop1();
  startBugSmash(ON);
  await tick();
  expect(order).toEqual(["init1"]);   // nothing overlaps the pending init
  release();
  await bugsmashSettled();
  expect(order).toEqual(["init1", "destroy", "init2"]);
  BugSmash.destroy.mockReset();
});

test("an init cancelled before it starts never runs", async () => {
  const stop = startBugSmash(ON);
  stop();
  await bugsmashSettled();
  expect(BugSmash.init).not.toHaveBeenCalled();
});

test("theming covers every widget root and adds one style per root", () => {
  expect(applyTheme()).toBe(false);
  const a = fakeWidget().root;
  const b = fakeWidget().root;
  expect(applyTheme()).toBe(true);
  expect(applyTheme()).toBe(true);
  expect(a.querySelectorAll("style")).toHaveLength(1);
  expect(b.querySelectorAll("style")).toHaveLength(1);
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

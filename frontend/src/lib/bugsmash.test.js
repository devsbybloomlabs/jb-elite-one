import { _resetVersionCache, applyTheme, bugsmashConfig, bugsmashEnabled, bugsmashSettled, matchVersion, openBugSmash, pinWithText, reportText, sendErrorMessage, sendReport, snapshotHtml, startBugSmash, toHtml } from "./bugsmash";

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
  const stop2 = startBugSmash(ON);
  await tick();
  expect(order).toEqual(["init1"]);   // nothing overlaps the pending init
  release();
  await bugsmashSettled();
  expect(order).toEqual(["init1", "destroy", "init2"]);
  stop2();
  await bugsmashSettled();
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

// ── Form reports ─────────────────────────────────────────────────────────────────────────────────────
const VERSIONS = [
  { id: "v1", versionNo: 1, versionName: "First pass", isLatest: false },
  { id: "v2", versionNo: 2, versionName: null, isLatest: true, pauseComment: "0" },
];

test("version match follows the widget's rules", () => {
  expect(matchVersion(VERSIONS, undefined).id).toBe("v2");
  expect(matchVersion(VERSIONS, "1").id).toBe("v1");
  expect(matchVersion(VERSIONS, "V1").id).toBe("v1");
  expect(matchVersion(VERSIONS, "first pass").id).toBe("v1");
  expect(matchVersion(VERSIONS, "9")).toBeNull();
});

test("report text leads with the type and ends with the context line", () => {
  expect(reportText({ type: "looks", text: "  Totals overlap ", context: "Role: CEO" })).toBe("[Looks wrong] Totals overlap\n\nRole: CEO");
  expect(reportText({ type: "nope", text: "x" })).toBe("[Something's broken] x");
});

function fakeFetch({ versions = VERSIONS, ok = true } = {}) {
  return jest.fn(async (url, opts) => {
    if (String(url).includes("/versions")) return { ok: true, json: async () => ({ data: versions }) };
    return { ok, status: ok ? 200 : 500, json: async () => ({ data: { number: 7 } }), opts };
  });
}

test("sendReport posts a page-level comment with no DOM snapshot", async () => {
  _resetVersionCache();
  document.body.innerHTML = "<main>page</main>";
  const fetchImpl = fakeFetch();
  const file = new File(["x"], "shot.png", { type: "image/png" });
  const n = await sendReport({ type: "broken", text: "Save does nothing", file, user: { name: "Ana", email: "ana@jbelite.demo" }, context: "Role: Admin" },
    { env: { ...ON, REACT_APP_BUGSMASH_VERSION: "1" }, fetchImpl, compress: async (t) => `Z:${t.length}` });
  expect(n).toBe(7);
  const [url, { method, body }] = fetchImpl.mock.calls[1];
  expect(url).toContain("/add-review");
  expect(method).toBe("POST");
  expect(body.get("projectVersionId")).toBe("v1");
  expect(body.get("text")).toBe("<p>[Something's broken] Save does nothing</p><p>Role: Admin</p>");
  expect(body.get("feedbackByName")).toBe("Ana");
  expect(body.get("feedbackByEmail")).toBe("ana@jbelite.demo");
  expect(body.get("domPath")).toBe("main");
  expect(body.get("attachment").name).toBe("shot.png");
  expect(body.get("screenshotHtml")).toMatch(/^Z:\d+$/);            // BugSmash lists only comments with a snapshot
  expect(body.get("isCompressed")).toBe("1");
  expect(JSON.parse(body.get("screenshotViewport")).width).toBe(window.innerWidth);
});

test("the page snapshot leaves out the dialog, the widget and the scroll lock, and absolutizes URLs", () => {
  document.body.innerHTML = '<div id="root" aria-hidden="true"><main><img src="/a.png"><a href="/x">x</a></main></div><div id="portal"><div role="dialog">Report a bug form</div></div>';
  fakeWidget();
  document.body.setAttribute("data-scroll-locked", "1");
  document.body.style.pointerEvents = "none";
  const html = snapshotHtml(document, [document.getElementById("portal")]);
  expect(html).not.toContain("Report a bug form");
  expect(html).not.toContain("bugsmash-widget-root");
  expect(html).not.toContain("data-scroll-locked");
  expect(html).not.toContain("pointer-events");
  expect(html).toContain(`src="${window.location.origin}/a.png"`);
  expect(html).toContain(`<base href="${window.location.href}">`);
  expect(document.body.getAttribute("data-scroll-locked")).toBe("1");   // the live page is untouched
});

test("text becomes escaped paragraphs", () => {
  expect(toHtml("a < b\n\nRole: x")).toBe("<p>a &lt; b</p><p>Role: x</p>");
});

test("sendReport refuses when comments are paused and surfaces HTTP errors", async () => {
  _resetVersionCache();
  await expect(sendReport({ text: "x" }, { env: ON, fetchImpl: fakeFetch({ versions: [{ id: "v", versionNo: 1, isLatest: true, pauseComment: 1 }] }) }))
    .rejects.toThrow("paused");
  _resetVersionCache();
  await expect(sendReport({ text: "x" }, { env: ON, fetchImpl: fakeFetch({ ok: false }), compress: async () => "Z" })).rejects.toThrow("HTTP 500");
});

test("sendReport retries without the snapshot when the snapshot post fails", async () => {
  _resetVersionCache();
  document.body.innerHTML = "<main>page</main>";
  let adds = 0;
  const fetchImpl = jest.fn(async (url, opts) => {
    if (String(url).includes("/versions")) return { ok: true, json: async () => ({ data: VERSIONS }) };
    adds += 1;
    return adds === 1 ? { ok: false, status: 413, text: async () => "too large" }
      : { ok: true, status: 200, json: async () => ({ data: { number: 9 } }), opts };
  });
  const n = await sendReport({ type: "broken", text: "x" }, { env: ON, fetchImpl, compress: async () => "Z" });
  expect(n).toBe(9);
  const bodies = fetchImpl.mock.calls.filter(([u]) => String(u).includes("/add-review")).map(([, o]) => o.body);
  expect(bodies[0].get("screenshotHtml")).toBe("Z");
  expect(bodies[1].get("screenshotHtml")).toBeNull();
  expect(bodies[1].get("text")).toBe("<p>[Something's broken] x</p>");
});

test("sendReport says the HTTP status and the reply when even the text-only post fails", async () => {
  _resetVersionCache();
  document.body.innerHTML = "<main>page</main>";
  const fetchImpl = jest.fn(async (url) => String(url).includes("/versions")
    ? { ok: true, json: async () => ({ data: VERSIONS }) } : { ok: false, status: 422, text: async () => "bad field" });
  await expect(sendReport({ text: "x" }, { env: ON, fetchImpl, compress: async () => "Z" })).rejects.toThrow("HTTP 422 bad field");
});

test("a pin left without opening a box does not prefill the next one", async () => {
  const { root } = fakeWidget();
  const frame = document.createElement("div");
  frame.className = "bs-viewport-border";
  root.appendChild(frame);
  pinWithText("old text");
  frame.style.display = "none";                     // pin mode left with Esc, no box opened
  await tick();
  frame.style.display = "";
  pinWithText("new text");
  const editor = document.createElement("div");
  editor.className = "bs-editor";
  root.appendChild(editor);
  await tick();
  expect(editor.textContent).toBe("new text");
});

test("pinWithText opens pin mode and fills the comment box once it appears", async () => {
  const { root, btn } = fakeWidget();
  expect(pinWithText("[Idea] Bigger totals")).toBe("opened");
  expect(btn.onclick).toHaveBeenCalledTimes(1);
  const editor = document.createElement("div");
  editor.className = "bs-editor";
  root.appendChild(editor);
  await tick();
  expect(editor.textContent).toBe("[Idea] Bigger totals");
});

test("Esc leaves pin mode through the widget's exit button, from the page or inside the widget", async () => {
  const { root } = fakeWidget();
  const frame = document.createElement("div");
  frame.className = "bs-viewport-border";
  root.appendChild(frame);
  const exit = document.createElement("button");
  exit.className = "bs-exit-btn";
  exit.style.display = "none";                      // the widget hides it while the comment box is open
  exit.onclick = jest.fn();
  root.appendChild(exit);
  BugSmash.init.mockResolvedValue(undefined);
  const stop = startBugSmash(ON);
  await bugsmashSettled();
  document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, composed: true }));
  expect(exit.onclick).toHaveBeenCalledTimes(1);
  const inner = jest.fn();
  exit.addEventListener("keydown", inner);
  exit.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, composed: true }));
  expect(exit.onclick).toHaveBeenCalledTimes(2);
  expect(inner).not.toHaveBeenCalled();             // nothing below sees it, so nothing can eat it first
  frame.style.display = "none";
  document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, composed: true }));
  expect(exit.onclick).toHaveBeenCalledTimes(2);    // not in pin mode: left alone
  stop();
  frame.style.display = "";
  document.body.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, composed: true }));
  expect(exit.onclick).toHaveBeenCalledTimes(2);    // listener removed with the widget
  await bugsmashSettled();
});

test("a paused round, a BugSmash refusal and a blocked connection each get their own message", () => {
  expect(sendErrorMessage(new Error("paused"))).toMatch(/paused/);
  expect(sendErrorMessage(new Error("BugSmash: HTTP 413 too large"))).toMatch(/\(HTTP 413\)/);
  expect(sendErrorMessage(new TypeError("Failed to fetch"))).toMatch(/Couldn't reach BugSmash/);
});

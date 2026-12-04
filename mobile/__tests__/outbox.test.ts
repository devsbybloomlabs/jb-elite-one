/// <reference types="jest" />
// MOB-05 offline queue: order, idempotency keys, parking on refusals, retry after reconnect, file clean-up.
import { ApiError, NetworkError } from "../src/lib/api";
import { Outbox } from "../src/lib/outbox";

jest.mock("../src/lib/storage", () => {
  const mem = new Map<string, string>();
  return { storage: { get: async (k: string) => mem.get(k) ?? null, set: async (k: string, v: string) => { mem.set(k, v); },
    remove: async (k: string) => { mem.delete(k); }, _mem: mem } };
});
jest.mock("../src/lib/files", () => ({ keepFile: async (uri: string) => `kept:${uri}`, dropFile: async () => {} }));

const ok = (data: unknown = { ok: true }) => ({ data, status: 200, replay: false });

function setup(handler: (path: string, opts: any) => Promise<any>) {
  const calls: { path: string; key: string; opts: any }[] = [];
  const dropped: string[] = [];
  let t = 1_000_000;
  const box = new Outbox(async (path, opts: any) => { calls.push({ path, key: opts.headers["Idempotency-Key"], opts }); return handler(path, opts); },
    () => t, async (uri) => `kept:${uri}`, async (uri) => { dropped.push(uri); });
  return { box, calls, dropped, advance: (ms: number) => { t += ms; } };
}

beforeEach(() => { (require("../src/lib/storage").storage._mem as Map<string, string>).clear(); });

test("sends in order with a unique Idempotency-Key per item", async () => {
  const { box, calls } = setup(async () => ok());
  const a = await box.submit({ label: "A", path: "/a" });
  const b = await box.submit({ label: "B", path: "/b" });
  expect(a.status).toBe("sent");
  expect(b.status).toBe("sent");
  expect(calls.map((c) => c.path)).toEqual(["/a", "/b"]);
  expect(calls[0].key).not.toEqual(calls[1].key);
  expect(box.list()).toHaveLength(0);
});

test("offline: item waits, then goes once with the same key when back online", async () => {
  let online = false;
  const { box, calls, advance } = setup(async () => { if (!online) throw new NetworkError("offline"); return ok(); });
  const r = await box.submit({ label: "Notes", path: "/notes", json: { notes: "x" } });
  expect(r.status).toBe("waiting");
  expect(box.pendingCount()).toBe(1);
  online = true;
  advance(10 * 60_000);
  await box.flush();
  expect(box.pendingCount()).toBe(0);
  expect(calls).toHaveLength(2);
  expect(calls[0].key).toBe(calls[1].key); // a replay of the same write, so the server applies it once
});

test("a refusal parks the item and blocks later items for the same record only", async () => {
  const { box, calls } = setup(async (path) => { if (path === "/v1/check-in") throw new ApiError(409, "Visit is not planned"); return ok(); });
  const first = await box.submit({ label: "Check in", group: "visit:v1", path: "/v1/check-in" });
  expect(first.status).toBe("parked");
  expect(first.error).toBe("Visit is not planned");
  await box.submit({ label: "Notes v1", group: "visit:v1", path: "/v1/notes" }, 50);
  const other = await box.submit({ label: "Notes v2", group: "visit:v2", path: "/v2/notes" });
  expect(other.status).toBe("sent");
  expect(calls.map((c) => c.path)).toEqual(["/v1/check-in", "/v2/notes"]);
  expect(box.parkedCount()).toBe(1);
  await box.remove(first.id);
  await box.flush();
  expect(calls.map((c) => c.path)).toContain("/v1/notes");
});

test("server errors are retried with backoff, not parked", async () => {
  let fail = true;
  const { box, advance } = setup(async () => { if (fail) throw new ApiError(503, "Busy"); return ok(); });
  const r = await box.submit({ label: "Report", path: "/report" }, 100);
  expect(["waiting", "sending"]).toContain(r.status);
  fail = false;
  advance(10 * 60_000);
  await box.flush();
  expect(box.list()).toHaveLength(0);
});

test("files are kept for the queue and removed after upload; the queue survives a restart", async () => {
  let online = false;
  const { box, calls, dropped } = setup(async () => { if (!online) throw new NetworkError("offline"); return ok(); });
  await box.submit({ label: "Photo", path: "/photo", form: { photo: { uri: "file:///cam/1.jpg", name: "1.jpg", type: "image/jpeg" }, lat: 1 } });
  // a new Outbox over the same storage (app restarted) still has it
  const again = new Outbox(async (p, o: any) => { calls.push({ path: p, key: o.headers["Idempotency-Key"], opts: o }); return ok(); },
    Date.now, async (u) => u, async (u) => { dropped.push(u); });
  await again.load();
  expect(again.pendingCount()).toBe(1);
  online = true;
  await again.flush();
  expect(calls.at(-1)!.opts.form.photo.uri).toBe("kept:file:///cam/1.jpg");
  expect(dropped).toEqual(["kept:file:///cam/1.jpg"]);
});

test("steps for one record never overtake each other, even when the first is backing off", async () => {
  let online = false;
  const { box, calls, advance } = setup(async () => { if (!online) throw new NetworkError("offline"); return ok(); });
  const a = await box.submit({ label: "En route", group: "wo:1", path: "/wo/1/en-route" });
  const b = await box.submit({ label: "Check in", group: "wo:1", path: "/wo/1/check-in" }, 50);
  expect(a.status).toBe("waiting");
  expect(b.status).toBe("waiting"); // answered at once, not after the wait timeout
  expect(calls.map((c) => c.path)).toEqual(["/wo/1/en-route"]); // check-in did not jump ahead while offline
  online = true;
  advance(10 * 60_000);
  await box.flush();
  expect(calls.map((c) => c.path).slice(1)).toEqual(["/wo/1/en-route", "/wo/1/check-in"]);
});

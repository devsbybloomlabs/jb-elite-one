/// <reference types="jest" />
// Privacy: cached screens are kept per user and all removed on sign-out, so a shared phone never shows the previous
// user's data.
import { NetworkError } from "../src/lib/api";
import { cachedGet, clearCache, setCacheUser } from "../src/lib/cache";

const mockMem = new Map<string, string>();
jest.mock("../src/lib/storage", () => ({ storage: {
  get: async (k: string) => mockMem.get(k) ?? null, set: async (k: string, v: string) => { mockMem.set(k, v); },
  remove: async (k: string) => { mockMem.delete(k); }, keys: async () => [...mockMem.keys()] } }));

let mockOnline = true;
let mockAnswer: unknown = null;
jest.mock("../src/lib/api", () => {
  const actual = jest.requireActual("../src/lib/api");
  return { ...actual, request: async () => { if (!mockOnline) throw new actual.NetworkError("offline"); return { data: mockAnswer, status: 200, replay: false }; } };
});

beforeEach(() => { mockMem.clear(); mockOnline = true; setCacheUser(null); });

test("the last mockAnswer is cached per user and served offline only to that user", async () => {
  setCacheUser("u1");
  mockAnswer = { items: ["mine"] };
  await cachedGet("/visits");
  mockOnline = false;
  expect(await cachedGet("/visits")).toEqual({ data: { items: ["mine"] }, stale: true });
  setCacheUser("u2");
  await expect(cachedGet("/visits")).rejects.toBeInstanceOf(NetworkError);
});

test("sign-out removes every cached screen and nothing else", async () => {
  setCacheUser("u1");
  mockAnswer = { x: 1 };
  await cachedGet("/a");
  mockMem.set("jb_outbox_v1", "[]");
  await clearCache();
  expect([...mockMem.keys()]).toEqual(["jb_outbox_v1"]);
});

test("signed out: nothing is written to the cache", async () => {
  mockAnswer = { x: 1 };
  await cachedGet("/a");
  expect(mockMem.size).toBe(0);
});

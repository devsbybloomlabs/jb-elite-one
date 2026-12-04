/// <reference types="jest" />
// MOB-04: the token is registered only after permission, skipped quietly where push is not set up, and removed on
// sign-out. The native notification module is mocked; the server call is the real api.request contract.
const mockState = { granted: false, canAskAgain: true, platform: "ios" as string, projectId: "proj-123" as string | undefined,
  rotate: null as null | (() => Promise<void> | void) };

jest.mock("expo-constants", () => ({
  __esModule: true,
  default: { get expoConfig() { return { version: "0.9.0", extra: { eas: { projectId: mockState.projectId } } }; } },
}));
jest.mock("expo-notifications", () => ({
  getPermissionsAsync: jest.fn(async () => ({ granted: mockState.granted, canAskAgain: mockState.canAskAgain, status: "granted" })),
  requestPermissionsAsync: jest.fn(async () => ({ granted: mockState.granted, canAskAgain: true, status: "granted" })),
  getExpoPushTokenAsync: jest.fn(async () => ({ data: "ExponentPushToken[abcdefghijklmn]", type: "expo" })),
  setNotificationChannelAsync: jest.fn(async () => null),
  AndroidImportance: { HIGH: 4 },
  addPushTokenListener: jest.fn((fn: () => void) => { mockState.rotate = fn; return { remove: jest.fn() }; }),
}));
jest.mock("../src/lib/api", () => {
  class ApiError extends Error {}
  return { ApiError, getToken: () => "session-abc", request: jest.fn(async () => ({ data: {}, status: 200, replay: false })) };
});
jest.mock("../src/lib/secure", () => {
  const mem = new Map<string, string>();
  return { secure: { get: async (k: string) => mem.get(k) ?? null, set: async (k: string, v: string) => { mem.set(k, v); },
    remove: async (k: string) => { mem.delete(k); }, _mem: mem } };
});
jest.mock("../src/lib/storage", () => {
  const mem = new Map<string, string>();
  return { storage: { get: async (k: string) => mem.get(k) ?? null, set: async (k: string, v: string) => { mem.set(k, v); },
    remove: async (k: string) => { mem.delete(k); }, _mem: mem } };
});
jest.mock("expo-router", () => ({ router: { push: jest.fn() } }));
const { Platform } = require("react-native");
Object.defineProperty(Platform, "OS", { get: () => mockState.platform, configurable: true });

const Notifications = require("expo-notifications");
const { request } = require("../src/lib/api");
const { storage } = require("../src/lib/storage");
const { enablePush, disablePush, pushSupported, flushPendingUnregister, watchTokenRotation } = require("../src/features/push/register");
const { secure } = require("../src/lib/secure");
const { pushStatus, setPushStatus } = require("../src/features/push/status");
const { routeForData } = require("../src/features/push/listeners");

beforeEach(() => {
  jest.clearAllMocks();
  storage._mem.clear();
  secure._mem.clear();
  Object.assign(mockState, { granted: false, canAskAgain: true, platform: "ios", projectId: "proj-123" });
  setPushStatus("unknown");
});

test("web and builds without an EAS project id say push is not set up, and make no calls", async () => {
  mockState.platform = "web";
  expect(pushSupported()).toBe(false);
  expect(await enablePush({ ask: true })).toBe("not_set_up");
  mockState.platform = "ios";
  mockState.projectId = undefined;
  expect(await enablePush({ ask: true })).toBe("not_set_up");
  expect(Notifications.getExpoPushTokenAsync).not.toHaveBeenCalled();
  expect(request).not.toHaveBeenCalled();
});

test("without permission and without asking, nothing is registered", async () => {
  expect(await enablePush({ ask: false })).toBe("off");
  expect(Notifications.requestPermissionsAsync).not.toHaveBeenCalled();
  expect(request).not.toHaveBeenCalled();
});

test("refusing the system prompt reports denied and registers nothing", async () => {
  expect(await enablePush({ ask: true })).toBe("denied");
  expect(request).not.toHaveBeenCalled();
});

test("granted permission registers the Expo token with the server and remembers it", async () => {
  mockState.granted = true;
  expect(await enablePush({ ask: true })).toBe("on");
  expect(Notifications.getExpoPushTokenAsync).toHaveBeenCalledWith({ projectId: "proj-123" });
  expect(request).toHaveBeenCalledWith("/devices", { json: { token: "ExponentPushToken[abcdefghijklmn]", platform: "ios", app_version: "0.9.0" } });
  expect(await storage.get("jb_push_token_v1")).toBe("ExponentPushToken[abcdefghijklmn]");
  expect(pushStatus().status).toBe("on");
});

test("a token failure is reported as an error, not a crash", async () => {
  mockState.granted = true;
  Notifications.getExpoPushTokenAsync.mockRejectedValueOnce(new Error("network down"));
  expect(await enablePush({ ask: true })).toBe("error");
  expect(pushStatus().detail).toBe("network down");
});

test("sign-out unregisters the stored token and forgets it", async () => {
  mockState.granted = true;
  await enablePush({ ask: true });
  jest.clearAllMocks();
  await disablePush();
  expect(request).toHaveBeenCalledWith("/devices/unregister", { json: { token: "ExponentPushToken[abcdefghijklmn]" }, quiet401: true });
  expect(await storage.get("jb_push_token_v1")).toBeNull();
  expect(pushStatus().status).toBe("off");
});

test("sign-out still forgets the token when the server cannot be reached", async () => {
  mockState.granted = true;
  await enablePush({ ask: true });
  request.mockRejectedValueOnce(new Error("offline"));
  await disablePush();
  expect(await storage.get("jb_push_token_v1")).toBeNull();
});

test("a tapped notification routes through its link, and unknown links do nothing", () => {
  expect(routeForData({ link: "/approvals/apr_9" })).toBe("/approvals/apr_9");
  expect(routeForData({ link: "/service/work-orders/wo_1" })).toBe("/jobs/wo_1");
  expect(routeForData({ link: "/somewhere/else" })).toBeNull();
  expect(routeForData({})).toBeNull();
  expect(routeForData(null)).toBeNull();
});

test("an offline sign-out keeps the removal and sends it with the old session once online", async () => {
  mockState.granted = true;
  await enablePush({ ask: true });
  request.mockRejectedValueOnce(new Error("offline"));
  await disablePush();
  expect(await storage.get("jb_push_token_v1")).toBeNull();
  request.mockRejectedValueOnce(new Error("still offline"));
  expect(await flushPendingUnregister()).toBe("kept");
  expect(await flushPendingUnregister()).toBe("sent");
  expect(request).toHaveBeenLastCalledWith("/devices/unregister", { json: { token: "ExponentPushToken[abcdefghijklmn]" },
    headers: { Authorization: "Bearer session-abc" }, quiet401: true });
  expect(await flushPendingUnregister()).toBe("none");
});

test("a rotated push token is registered again when alerts are on", async () => {
  mockState.granted = true;
  await enablePush({ ask: true });
  watchTokenRotation();
  jest.clearAllMocks();
  await mockState.rotate!();
  expect(request).toHaveBeenCalledWith("/devices", expect.objectContaining({ json: expect.objectContaining({ platform: "ios" }) }));
});

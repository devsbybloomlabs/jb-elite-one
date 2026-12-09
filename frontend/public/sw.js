/* JB Elite One service worker (P11.1): keeps the app itself loadable with no connection.
   Same-origin GETs go to the network first and fall back to the last copy; pages fall back to the cached app shell.
   API calls (another origin) are never cached here: the app keeps per-person copies itself (lib/offline.js). */
const CACHE = "jb-shell-v7";  // P21 H2: route transitions, 404 and no-access pages, skeletons, theme colour

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(["/", "/index.html", "/jb-logo.png", "/manifest.json", "/icon-192.png"])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

/* P18B web push: show the notification, and on a tap open or focus the app at the notification's link. */
self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch { d = { title: "JB Elite One", body: e.data ? e.data.text() : "" }; }
  const link = (d.data && d.data.link) || "/home";
  e.waitUntil(self.registration.showNotification(d.title || "JB Elite One", {
    body: d.body || "", icon: "/icon-192.png", badge: "/icon-192.png", tag: link, data: { link },
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const link = (e.notification.data && e.notification.data.link) || "/home";
  const target = new URL(link, self.location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(async (all) => {
    const mine = all.find((c) => new URL(c.url).origin === self.location.origin);
    if (!mine) return self.clients.openWindow(target);
    await mine.focus();
    if ("navigate" in mine) { try { return await mine.navigate(target); } catch { /* fall through */ } }
    return self.clients.openWindow(target);
  }));
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  const url = new URL(req.url);
  if (req.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.includes("hot-update") || url.pathname.startsWith("/sockjs-node") || url.pathname.startsWith("/ws")) return;
  e.respondWith(
    fetch(req).then((res) => {
      if (res.ok && res.type === "basic") {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(req, copy));
      }
      return res;
    }).catch(async () => (await caches.match(req)) || (req.mode === "navigate" ? caches.match("/index.html") : Response.error())),
  );
});

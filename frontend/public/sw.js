/* JB Elite One service worker (P11.1): keeps the app itself loadable with no connection.
   Same-origin GETs go to the network first and fall back to the last copy; pages fall back to the cached app shell.
   API calls (another origin) are never cached here: the app keeps per-person copies itself (lib/offline.js). */
const CACHE = "jb-shell-v2";

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(["/", "/index.html", "/jb-logo.png", "/manifest.json", "/icon-192.png"])).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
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

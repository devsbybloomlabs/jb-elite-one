// Local demo only. Forwards http://localhost:<port> to the real Bloom Connect app and
//  1. removes the headers that forbid framing, so the CEO dashboard can embed it;
//  2. makes the app see its real hostname (location.hostname / location.host), because it only
//     loads the BloomConnect brand (logo, colours) for hostnames it recognises, and
//     "localhost" isn't one. Without this it shows the default DMChamp brand;
//  3. caches the app's static files (/v2/assets/*) in memory and warms that cache at startup,
//     because Connect loads hundreds of script chunks and fetching them one by one is slow.
// Nothing changes on the live app. Do not deploy this.
const https = require("https");
const express = require("express");
const { createProxyMiddleware, responseInterceptor } = require("http-proxy-middleware");

const HOST = "app.connect.bybloomlabs.com";
const TARGET = `https://${HOST}`;
const PORT = Number(process.env.CONNECT_PROXY_PORT || 3104);
const ALLOWED_PARENT = process.env.CONNECT_PARENT_ORIGIN || "http://localhost:3000";

const BRAND_CODE = /white-label|wl-brand|useHostBrand|platform-identity/;
const HOST_REF = /\b(?:window\.)?location\.(?:hostname|host)\b/g;
const ASSET = /^\/v2\/assets\//;
const IMMUTABLE = "public, max-age=31536000, immutable";

const cache = new Map(); // url -> { type, body }
const agent = new https.Agent({ keepAlive: true, maxSockets: 64 });

const app = express();

// Serve cached static files straight from memory.
app.use((req, res, next) => {
  if (req.method !== "GET" || !ASSET.test(req.url)) return next();
  const hit = cache.get(req.url);
  if (!hit) return next();
  res.setHeader("content-type", hit.type);
  res.setHeader("cache-control", IMMUTABLE);
  res.setHeader("content-length", hit.body.length);
  res.end(hit.body);
});

app.use(
  "/",
  createProxyMiddleware({
    target: TARGET,
    changeOrigin: true,
    ws: true,
    secure: true,
    agent,
    cookieDomainRewrite: "localhost",
    selfHandleResponse: true,
    onProxyReq(proxyReq) {
      // Uncompressed bodies so they can be rewritten (the interceptor cannot decode zstd).
      proxyReq.setHeader("accept-encoding", "identity");
    },
    onProxyRes: responseInterceptor(async (buffer, proxyRes, req, res) => {
      res.removeHeader("x-frame-options");
      res.setHeader("content-security-policy", `frame-ancestors 'self' ${ALLOWED_PARENT}`);
      const loc = proxyRes.headers.location;
      if (loc) res.setHeader("location", loc.replace(TARGET, `http://localhost:${PORT}`));
      const type = String(proxyRes.headers["content-type"] || "");
      let out = buffer;
      if (/html/.test(type)) {
        out = Buffer.from(buffer.toString("utf8").replace(HOST_REF, JSON.stringify(HOST)));
      } else if (/javascript/.test(type)) {
        // Rewriting every script freezes the app, so only touch the ones that deal with branding.
        const text = buffer.toString("utf8");
        if (BRAND_CODE.test(text)) out = Buffer.from(text.replace(HOST_REF, JSON.stringify(HOST)));
      }
      if (req.method === "GET" && ASSET.test(req.url) && proxyRes.statusCode === 200) {
        cache.set(req.url, { type, body: out });
        res.setHeader("cache-control", IMMUTABLE);
      }
      return out;
    }),
    onError(err, _req, res) {
      res.writeHead(502, { "Content-Type": "text/plain" });
      res.end(`Connect proxy error: ${err.message}`);
    },
  })
);

// Warm the cache: load the login page, then fetch every chunk it references (recursively).
async function warm() {
  const base = `http://localhost:${PORT}`;
  const seen = new Set();
  const queue = [];
  const add = (text) => {
    for (const m of text.matchAll(/(?:\/v2\/assets\/|["']\.\/)([A-Za-z0-9_.-]+\.(?:js|css))/g)) {
      const url = `/v2/assets/${m[1]}`;
      if (!seen.has(url)) { seen.add(url); queue.push(url); }
    }
  };
  const t0 = Date.now();
  try {
    add(await (await fetch(`${base}/v2/login`)).text());
    const worker = async () => {
      while (queue.length) {
        const url = queue.shift();
        try {
          const r = await fetch(base + url);
          const t = await r.text();
          if (url.endsWith(".js")) add(t);
        } catch {}
      }
    };
    await Promise.all(Array.from({ length: 24 }, worker));
    console.log(`Warmed ${cache.size} files in ${((Date.now() - t0) / 1000).toFixed(1)}s`);
  } catch (e) {
    console.log(`Warm-up skipped: ${e.message}`);
  }
}

app.listen(PORT, () => {
  console.log(`Connect proxy: http://localhost:${PORT} -> ${TARGET}`);
  warm();
});

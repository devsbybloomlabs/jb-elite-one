/**
 * Dev-only: when DEV_API_PROXY is set (e.g. http://localhost:8001), the CRA dev server forwards /api to the backend so
 * the app can run with REACT_APP_BACKEND_URL="" from any address (https on the LAN for phone testing: one origin, one
 * certificate). Without DEV_API_PROXY nothing is registered, so other setups (Emergent, plain local) are unchanged.
 */
const { createProxyMiddleware } = require("http-proxy-middleware");

module.exports = function setupProxy(app) {
  const target = process.env.DEV_API_PROXY;
  if (!target) return;
  // v2 context form: matches /api/* on the original URL and forwards the path unchanged
  app.use(createProxyMiddleware("/api", { target, changeOrigin: true, ws: false }));
};

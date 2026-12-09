const path = require("path");

module.exports = {
  webpack: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  // Dev only: the red runtime-error overlay ignores errors the browser hides from us ("Script error." comes from
  // scripts on another origin, e.g. what iOS Safari injects for Add to Home Screen) and ResizeObserver noise, so a
  // phone tester is not blocked by something that is not an app error. Real app errors still show.
  devServer: (config) => {
    const quiet = (e) => {
      const msg = String(e?.message || e || "");
      return !(msg === "Script error." || msg.startsWith("Script error") || msg.includes("ResizeObserver loop"));
    };
    config.client = { ...(config.client || {}), overlay: { errors: true, warnings: false, runtimeErrors: quiet } };
    return config;
  },
  // the same "@/" alias for unit tests (glossary.test.js imports modules that use it)
  jest: {
    configure: {
      moduleNameMapper: { "^@/(.*)$": "<rootDir>/src/$1" },
    },
  },
};

const path = require("path");
const effectsCss = require("./scripts/postcss-effects");

module.exports = {
  webpack: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
    // Motion and effects (P21 H1): reduced-motion CSS also follows html[data-effects="light"|"off"]
    // (scripts/postcss-effects.js). Appended to CRA's own PostCSS list (Tailwind first) on every postcss-loader; craco's
    // `style.postcss.plugins` would replace that list with a function postcss-loader cannot read, dropping Tailwind.
    configure: (config) => {
      const visit = (rules) => (rules || []).forEach((rule) => {
        if (rule.oneOf) visit(rule.oneOf);
        (Array.isArray(rule.use) ? rule.use : []).forEach((use) => {
          const opts = use && typeof use === "object" && /postcss-loader/.test(use.loader || "") && use.options?.postcssOptions;
          if (opts && Array.isArray(opts.plugins) && !opts.plugins.includes(effectsCss)) opts.plugins.push(effectsCss);
        });
      });
      visit(config.module?.rules);
      return config;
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

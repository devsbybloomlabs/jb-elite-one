/**
 * PostCSS step for Motion and effects (P21 H1, see src/lib/effects.js). Runs after Tailwind, so it sees index.css and
 * the generated utilities alike:
 *
 * - every `@media (prefers-reduced-motion: reduce) { ... }` block (index.css and Tailwind's `motion-reduce:`) is copied
 *   once more with its selectors under `html[data-effects="light"]` and `html[data-effects="off"]`, so the in-app choice
 *   gets exactly what the OS setting gets. The original block stays, so the OS setting still wins on its own.
 * - every `@media (prefers-reduced-motion: no-preference) { ... }` block (Tailwind's `motion-safe:`, the aurora drift)
 *   gets `html:not([data-effects="light"]):not([data-effects="off"])` in front of its selectors, so it runs only at Full.
 *
 * Selectors that already start at `html` (html.light .x) get the attribute on that same html.
 */
const LEVELS = ["light", "off"];
const ON = 'html:not([data-effects="light"]):not([data-effects="off"])';

const scope = (selector, attr) => {
  const s = selector.trim();
  if (/^html(?![\w-])/.test(s)) return s.replace(/^html/, `html${attr}`);
  if (/^:root(?![\w-])/.test(s)) return s.replace(/^:root/, `html${attr}`);
  return `html${attr} ${s}`;
};
const inKeyframes = (rule) => {
  for (let p = rule.parent; p; p = p.parent) if (p.type === "atrule" && /keyframes$/i.test(p.name)) return true;
  return false;
};

const plugin = () => ({
  postcssPlugin: "jb-effects-reduce",
  OnceExit(root, { AtRule }) {
    const reduceBlocks = [];
    const safeBlocks = [];
    root.walkAtRules("media", (at) => {
      if (/\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)/i.test(at.params)) reduceBlocks.push(at);
      else if (/\(\s*prefers-reduced-motion\s*:\s*no-preference\s*\)/i.test(at.params)) safeBlocks.push(at);
    });
    reduceBlocks.forEach((at) => {
      const rest = at.params
        .replace(/\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)/i, "")
        .replace(/^\s*and\s+/i, "").replace(/\s+and\s*$/i, "").replace(/\s+and\s+and\s+/i, " and ").trim();
      const copy = at.clone();
      copy.walkRules((rule) => {
        if (inKeyframes(rule)) return;
        rule.selectors = rule.selectors.flatMap((sel) => LEVELS.map((l) => scope(sel, `[data-effects="${l}"]`)));
      });
      if (rest) at.after(new AtRule({ name: "media", params: rest, nodes: copy.nodes }));
      else at.after(copy.nodes);
    });
    safeBlocks.forEach((at) => {
      at.walkRules((rule) => {
        if (inKeyframes(rule)) return;
        rule.selectors = rule.selectors.map((sel) => scope(sel, ':not([data-effects="light"]):not([data-effects="off"])'));
      });
    });
  },
});
plugin.postcss = true;
plugin.ON = ON;

module.exports = plugin;

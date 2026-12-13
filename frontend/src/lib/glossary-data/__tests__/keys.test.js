// P27 (UI3-10): a key written twice in one glossary file means the earlier text is dead and the two can disagree.
const fs = require("fs");
const path = require("path");

describe("glossary data files", () => {
  for (const file of ["columns.js", "pages.js", "actions.js", "figures.js"]) {
    test(`${file} repeats no key`, () => {
      const src = fs.readFileSync(path.join(__dirname, "..", file), "utf8");
      const seen = new Map();
      const dupes = [];
      src.split("\n").forEach((line, i) => {
        const m = /^\s+"([^"]+)":/.exec(line);
        if (!m) return;
        if (seen.has(m[1])) dupes.push(`${m[1]} (lines ${seen.get(m[1])} and ${i + 1})`);
        else seen.set(m[1], i + 1);
      });
      expect(dupes).toEqual([]);
    });
  }
});

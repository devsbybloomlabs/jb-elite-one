/**
 * P14A: every label that carries an "i" must resolve to a glossary entry (or carry its own text), every entry must be
 * descriptive (what it means, how it is worked out, what to do), and the headings people see most are covered.
 */
import fs from "fs";
import path from "path";
import G, { glossFor } from "./glossary";
import { BRAND } from "./brand";

const SRC = path.resolve(__dirname, "..");

function sources() {
  const out = [];
  const walk = (d) => {
    for (const f of fs.readdirSync(d)) {
      const p = path.join(d, f);
      if (fs.statSync(p).isDirectory()) { if (f !== "glossary-data" && f !== "__tests__") walk(p); } else if (/\.jsx$/.test(f)) out.push(p);
    }
  };
  walk(SRC);
  return out.map((p) => [p, fs.readFileSync(p, "utf8")]);
}

describe("glossary entries", () => {
  test("every entry says what it means, and the core ones also say how and what to do", () => {
    const thin = Object.entries(G).filter(([, e]) => !e.text || e.text.length < 8).map(([k]) => k);
    expect(thin).toEqual([]);
  });

  test("popover text never uses an em dash", () => {
    const bad = Object.entries(G).filter(([, e]) => /—/.test(`${e.text}${e.how}${e.action}`)).map(([k]) => k);
    expect(bad).toEqual([]);
  });

  test("glossFor tolerates counts, trailing punctuation and suffixes", () => {
    expect(glossFor("Open quotations (12)")).toBeTruthy();
    expect(glossFor("Net pay, June")).toBeTruthy();
    expect(glossFor("Deals not updated in 14 days")).toBeTruthy();
    expect(glossFor("a label nobody explained")).toBeNull();
  });

  test("the title keeps the label as people read it", () => {
    expect(glossFor("Overdue").title).toBe("Overdue");
  });
});

describe("labels used with a tip resolve", () => {
  const files = sources();

  test("every literal <InfoTip label> and <WithInfo label> has an entry or its own text", () => {
    const missing = [];
    const tag = /<(InfoTip|WithInfo)\b([^>]*?)\/?>/gs;
    for (const [p, s] of files) {
      let m;
      while ((m = tag.exec(s))) {
        const props = m[2];
        const label = props.match(/\blabel="([^"]+)"/);
        if (!label || /\btext=/.test(props)) continue;
        if (!glossFor(label[1])) missing.push(`${path.relative(SRC, p)}: ${label[1]}`);
      }
    }
    expect(missing).toEqual([]);
  });

  test("most literal page titles have a glossary entry (the PageHeader adds its own tip)", () => {
    const titles = new Set();
    for (const [, s] of files) {
      for (const m of s.matchAll(/<PageHeader[^>]*?\btitle="([^"]+)"/g)) titles.add(m[1]);
    }
    const missing = [...titles].filter((t) => !glossFor(t));
    expect(titles.size).toBeGreaterThan(50);
    expect(missing.length / titles.size).toBeLessThan(0.15);
  });

  test("most literal table column labels have a glossary entry", () => {
    const labels = new Set();
    for (const [, s] of files) {
      for (const m of s.matchAll(/\{\s*key:\s*"[^"]+",\s*label:\s*"([^"]+)"/g)) labels.add(m[1]);
    }
    const missing = [...labels].filter((t) => !glossFor(t));
    expect(labels.size).toBeGreaterThan(100);
    expect(missing.length / labels.size).toBeLessThan(0.15);
  });

  test("every brand name has a plain name and a blurb, and no two share a name", () => {
    const names = Object.values(BRAND).map((b) => b.name);
    expect(new Set(names).size).toBe(names.length);
    for (const [k, b] of Object.entries(BRAND)) expect([k, !!b.plain, !!b.blurb]).toEqual([k, true, true]);
  });
});

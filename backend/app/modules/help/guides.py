"""User guides (SUP-04): markdown files in ./guides, split into sections and ranked with BM25.

The guides live inside backend/ because Emergent deploys only backend/ and frontend/; docs/user-guide/README.md
is an index that links here. Each file starts with a small front matter block (title, summary, roles) and uses
`## ` / `### ` headings; every heading is one searchable section with a stable anchor."""

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

GUIDES_DIR = Path(__file__).resolve().parent / "guides"
IMG_DIR = GUIDES_DIR / "img"

# order of the guide list (getting started first, then roughly the sidebar order); unknown slugs go last
ORDER = ["getting-started", "home-feed", "sop-day", "sales-crm", "field-sales", "inventory", "purchasing", "logistics", "inbox-and-tasks",
         "client-support", "finance", "expenses", "hr-payroll", "kpi-commissions", "service", "intelligence",
         "ceo-dashboard", "marketing", "customer-portal", "mobile-app", "ai-assistant"]

STOP = set("""a an and are as at be by can do does for from get go how i if in into is it its me my of on or so that the
their them then there this to up use using was we what when where which who why will with you your our out about
should would could need want please""".split())


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "section"


def stem(word: str) -> str:
    """Tiny suffix stripper so 'receipts', 'recording' and 'approved' match 'receipt', 'record', 'approve'."""
    w = word
    if w.endswith("ies") and len(w) > 4:
        w = w[:-3] + "y"
    elif w.endswith(("sses", "uses", "xes", "ches", "shes")) and len(w) > 5:
        w = w[:-2]
    elif w.endswith(("ing", "ed")) and len(w) > 5:
        w = w[:-3] if w.endswith("ing") else w[:-2]
        if len(w) > 3 and w[-1] == w[-2] and w[-1] not in "ls":  # shipped -> ship
            w = w[:-1]
    elif w.endswith("s") and not w.endswith(("ss", "us", "is")) and len(w) > 3:
        w = w[:-1]
    elif w.endswith(("val", "sal", "wal")) and len(w) > 6:  # approval -> approv, renewal -> renew
        w = w[:-2]
    if w.endswith("e") and len(w) > 4:  # approve / approved / approving -> approv
        w = w[:-1]
    return w


# "check in" and "check out" are different tasks, so phrasal verbs become one word before stop words are dropped
PHRASAL = re.compile(r"\b(check|sign|clock|log)[\s-]+(in|out|on|off)\b")


def tokens(text: str) -> list[str]:
    text = PHRASAL.sub(r"\1\2", text.lower())
    return [stem(w) for w in re.findall(r"[a-z0-9]+", text) if w not in STOP and len(w) > 1]


@dataclass
class Section:
    guide: str
    guide_title: str
    heading: str
    anchor: str
    body: str
    level: int = 2
    tf: Counter = field(default_factory=Counter)
    length: int = 0


@dataclass
class Guide:
    slug: str
    title: str
    summary: str
    roles: list[str]
    markdown: str
    sections: list[Section]
    primary: list[str] = field(default_factory=list)  # the roles it is mainly written for: the "For you" badge (PLAT-34)


def _front_matter(text: str) -> tuple[dict, str]:
    meta: dict = {}
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            for line in text[3:end].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    meta[k.strip()] = v.strip()
            text = text[end + 4:].lstrip("\n")
    return meta, text


def _parse(path: Path) -> Guide:
    meta, body = _front_matter(path.read_text(encoding="utf-8"))
    slug = path.stem
    title = meta.get("title") or slug.replace("-", " ").title()
    sections: list[Section] = []
    seen: set[str] = set()
    heading, level, buf = "Overview", 2, []

    def flush():
        text = "\n".join(buf).strip()
        if not text and heading == "Overview":
            return
        anchor = base = slugify(heading)
        n = 2
        while anchor in seen:
            anchor, n = f"{base}-{n}", n + 1
        seen.add(anchor)
        sec = Section(slug, title, heading, anchor, text, level)
        # the heading counts three times and the guide title once, so "How to record a receipt" beats a passing mention
        toks = tokens(heading) * 3 + tokens(title) + tokens(text)
        sec.tf, sec.length = Counter(toks), len(toks)
        sections.append(sec)

    in_code = False
    for line in body.splitlines():
        if line.startswith("```"):
            in_code = not in_code
        m = None if in_code else re.match(r"^(#{2,3})\s+(.*\S)\s*$", line)
        if m:
            flush()
            heading, level, buf = m.group(2), len(m.group(1)), []
        else:
            buf.append(line)
    flush()
    roles = [r.strip() for r in meta.get("roles", "").split(",") if r.strip()]
    primary = [r.strip() for r in meta.get("primary", "").split(",") if r.strip()]
    return Guide(slug, title, meta.get("summary", ""), roles, body, sections, primary)


@lru_cache(maxsize=1)
def library() -> dict[str, Guide]:
    found = {p.stem: _parse(p) for p in GUIDES_DIR.glob("*.md")}
    rank = {s: i for i, s in enumerate(ORDER)}
    return dict(sorted(found.items(), key=lambda kv: (rank.get(kv[0], len(ORDER)), kv[0])))


@lru_cache(maxsize=1)
def _stats() -> tuple[list[Section], dict[str, int], float]:
    secs = [s for g in library().values() for s in g.sections]
    df: Counter = Counter()
    for s in secs:
        df.update(set(s.tf))
    avg = sum(s.length for s in secs) / len(secs) if secs else 1.0
    return secs, dict(df), avg


def search(query: str, limit: int = 10, k1: float = 1.4, b: float = 0.75) -> list[tuple[float, Section]]:
    """BM25 over sections. Returns (score, section), best first; sections matching no query word are dropped."""
    secs, df, avg = _stats()
    q = list(dict.fromkeys(tokens(query)))
    if not q or not secs:
        return []
    n = len(secs)
    first = (re.findall(r"[a-z]+", query.lower()) or [""])[0]
    intent = {"how": "how ", "why": "why", "where": "where", "what": "what", "can": "can"}.get(first)
    out = []
    for s in secs:
        score, hits = 0.0, 0
        for t in q:
            f = s.tf.get(t)
            if not f:
                continue
            hits += 1
            idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * s.length / avg))
        if hits:
            # reward sections that cover more of the question, so one rare word alone ranks below a full match
            score *= 0.5 + 0.5 * hits / len(q)
            # "how do I..." prefers the task sections ("How to ...", "How a customer ..."), "why..." prefers the FAQ answers
            if intent and s.heading.lower().startswith(intent):
                score *= 1.3
            out.append((score, s))
    out.sort(key=lambda x: -x[0])
    return out[:limit]


def snippet(text: str, query: str, width: int = 220) -> str:
    plain = re.sub(r"[*_`#>|]", "", re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text))
    plain = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", plain)
    plain = re.sub(r"\s+", " ", plain).strip()
    words = set(tokens(query))
    pos = 0
    for m in re.finditer(r"[A-Za-z0-9]+", plain):
        if stem(m.group(0).lower()) in words:
            pos = max(0, m.start() - 60)
            break
    cut = plain[pos:pos + width]
    return ("..." if pos else "") + cut + ("..." if pos + width < len(plain) else "")


def steps(text: str, limit: int = 8) -> list[str]:
    """Numbered or bulleted lines of a section, without markdown emphasis."""
    out = []
    for line in text.splitlines():
        m = re.match(r"^\s*(?:\d+[.)]|[-*])\s+(.*\S)", line)
        if m:
            out.append(re.sub(r"[*_`]", "", m.group(1)))
        if len(out) >= limit:
            break
    return out

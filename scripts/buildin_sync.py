#!/usr/bin/env python3
"""Turn the JB Elite One handbook into Buildin block JSON.

Sources of truth:
- docs/handbook/ (Admin Guide, Developer Docs, Product & Decisions, Help Center landing/FAQ/troubleshooting)
- backend/app/modules/help/guides/*.md (the in-app staff guides, rendered as Help Center pages,
  so the app and Buildin never drift)

The script renders native Buildin blocks (header callouts, toggle FAQs, quick-fact callouts,
page mentions, card grids, screenshots) so the mirror reads like a real help center.
It does not call Buildin itself (the API is driven through the Buildin MCP connector):

    python3 scripts/buildin_sync.py --out /tmp/out [--only help-center/sales-crm.md root]

Each output file holds {"page_id", "title", "icon", "chunks": [[block, ...], ...]}.
Append each chunk with buildin_append_block_children (page_id as block_id).
Page IDs: docs/handbook/buildin-ids.json (handbook path -> Buildin page id).
Screenshots: docs/handbook/buildin-images.json (guide img file -> {"oss_name", "size"}), filled
by uploading each img/ file with buildin_create_file_upload. Missing images are skipped.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HANDBOOK = os.path.join(ROOT, "docs", "handbook")
GUIDES = os.path.join(ROOT, "backend", "app", "modules", "help", "guides")
VERIFIED = datetime.date.today().isoformat()

# The 18 in-app guides, in the order of the app's Help center.
GUIDE_ORDER = [
    "getting-started", "sales-crm", "field-sales", "inventory", "purchasing", "logistics",
    "inbox-and-tasks", "client-support", "finance", "expenses", "hr-payroll", "kpi-commissions",
    "service", "intelligence", "ceo-dashboard", "marketing", "customer-portal", "mobile-app",
]

# Icon per page slug (same slug in help-center/ and admin-guide/ share the icon).
ICONS = {
    "getting-started": "🚀", "faq": "💬", "troubleshooting": "🛠️",
    "sales-crm": "🤝", "sales": "🤝", "field-sales": "📍", "inventory": "📦", "purchasing": "🛒",
    "logistics": "🚚", "inbox-and-tasks": "📥", "client-support": "💬", "finance": "💰",
    "expenses": "🧾", "hr-payroll": "👥", "kpi-commissions": "🎯", "service": "🔧",
    "intelligence": "🧠", "ceo-dashboard": "📊", "marketing": "📣", "customer-portal": "🪟",
    "mobile-app": "📱", "system": "⚙️",
    "architecture": "🏗️", "system-map": "🗺️", "local-setup": "💻", "backend": "🐍", "frontend": "⚛️", "ai": "✨",
    "integrations": "🔌", "jobs-and-rules": "⏱️", "mobile-and-website": "🌐", "testing": "🧪",
    "deploy-and-ops": "🚢", "env-vars": "🔑", "security": "🔒",
    "overview": "🏢", "client-blockers": "📝", "decisions": "🗂️",
}
SECTION_README_ICON = {"help-center": "🛟", "admin-guide": "🧭", "developer": "🧑‍💻", "product": "🧩"}
AUDIENCE = {
    "help-center": "JB Elite staff",
    "admin-guide": "JB Elite admins and managers",
    "developer": "Bloom developers",
    "product": "JB Elite leadership and the Bloom team",
}

# Headings at this level become toggles (heading text is the toggle title).
TOGGLE_LEVEL = {"help-center/faq.md": 3, "help-center/troubleshooting.md": 2}

# Bullets with these labels are lifted into a "quick facts" callout per section.
FACT_LABELS = ("Route", "Routes", "Roles", "Code", "Module")

SECTION_META = {
    "help": ("help-center", "Help Center", "🛟", "Step-by-step guides for every part of JB Elite One, plus FAQ and troubleshooting."),
    "admin": ("admin-guide", "Admin Guide", "🧭", "Every module, screen, role, approval and automation, grouped like the sidebar."),
    "dev": ("developer", "Developer Docs", "🧑‍💻", "How JB Elite One is built, run, tested and shipped (Bloom team)."),
    "product": ("product", "Product & Decisions", "🧩", "What JB Elite One is, what is still waiting on JB Elite, and why it is built this way."),
}

MAX_BLOCKS = 90  # per append request, counting nested children


def section_files(folder):
    """Handbook paths in a section, README first. Help Center adds the in-app guides."""
    files = []
    d = os.path.join(HANDBOOK, folder)
    own = sorted(f for f in os.listdir(d) if f.endswith(".md")) if os.path.isdir(d) else []
    # The Help Center README is the repo index; the Buildin section page already lists every guide.
    if "README.md" in own and folder != "help-center":
        files.append(f"{folder}/README.md")
    if folder == "help-center":
        files += [f"help-center/{g}.md" for g in GUIDE_ORDER if os.path.exists(os.path.join(GUIDES, f"{g}.md"))]
        files += [f"help-center/{f}" for f in ("faq.md", "troubleshooting.md") if f in own]
        files += [f"help-center/{f}" for f in own if f"help-center/{f}" not in files and f != "README.md"]
    else:
        order = {n: i for i, n in enumerate([
            "overview.md", "client-blockers.md", "decisions.md",
            "architecture.md", "system-map.md", "local-setup.md", "backend.md", "frontend.md", "ai.md", "integrations.md",
            "jobs-and-rules.md", "mobile-and-website.md", "testing.md", "deploy-and-ops.md", "env-vars.md",
            "sales.md", "field-sales.md", "inventory.md", "purchasing.md", "logistics.md", "inbox-and-tasks.md",
            "client-support.md", "finance.md", "expenses.md", "hr-payroll.md", "kpi-commissions.md", "service.md",
            "intelligence.md", "ceo-dashboard.md", "marketing.md", "customer-portal.md", "system.md"])}
        extra = [k.split("/", 1)[1] for k in SOURCE_OVERRIDES if k.startswith(folder + "/")]
        names = sorted(set(own) | set(extra), key=lambda f: (order.get(f, 99), f))
        files += [f"{folder}/{f}" for f in names if f != "README.md"]
    return files


# Handbook pages rendered straight from a doc that lives elsewhere (single source of truth).
SOURCE_OVERRIDES = {"developer/system-map.md": "docs/SYSTEM_MAP.md"}


def source_path(rel):
    """Handbook path -> real file. Guide pages come from the app's guides folder; overrides from their doc."""
    if rel in SOURCE_OVERRIDES:
        return os.path.join(ROOT, SOURCE_OVERRIDES[rel])
    folder, name = rel.split("/", 1)
    if folder == "help-center" and name[:-3] in GUIDE_ORDER:
        return os.path.join(GUIDES, name)
    return os.path.join(HANDBOOK, rel)


def style(rel):
    folder, name = rel.split("/", 1)
    slug = name[:-3]
    icon = SECTION_README_ICON[folder] if slug == "README" else ICONS.get(slug, "📄")
    return icon, AUDIENCE.get(folder, "JB Elite One team")


# ---------- rich text ----------

def rt(content, bold=False, italic=False, code=False, color=None, bg=None, link=None):
    item = {"type": "text", "text": {"content": content}}
    if link:
        item["text"]["link"] = {"url": link}
    ann = {}
    if bold:
        ann["bold"] = True
    if italic:
        ann["italic"] = True
    if code:
        ann["code"] = True
    if color:
        ann["text_color"] = color
    if bg:
        ann["background_color"] = bg
    if ann:
        item["annotations"] = ann
    return item


def mention(page_id):
    return {"type": "mention", "mention": {"type": "page", "page": {"id": page_id}}}


INLINE = re.compile(
    r"(\*\*(?P<b>.+?)\*\*)|(`(?P<c>[^`]+)`)|(\[(?P<lt>[^\]]+)\]\((?P<lu>[^)]+)\))|(?<![\w*])\*(?P<i>[^*\s][^*]*?)\*(?![\w*])"
)


class Ctx:
    def __init__(self, rel, ids, images=None):
        self.rel = rel
        self.ids = ids
        self.images = images or {}

    def resolve(self, url):
        """Map a relative .md link to a Buildin page id, or None."""
        if re.match(r"^[a-z]+://", url) or url.startswith("#"):
            return None
        path = url.split("#")[0]
        if not path.endswith(".md"):
            return None
        target = os.path.normpath(os.path.join(os.path.dirname(self.rel), path))
        if target in self.ids:
            return self.ids[target]
        # A link to a doc that is rendered as a handbook page (SOURCE_OVERRIDES) becomes that page.
        absolute = os.path.normpath(os.path.join(os.path.dirname(source_path(self.rel)), path))
        for rel, src in SOURCE_OVERRIDES.items():
            if absolute == os.path.normpath(os.path.join(ROOT, src)) and rel in self.ids:
                return self.ids[rel]
        # A guide linking to a sibling guide by bare filename.
        if "/" not in path:
            return self.ids.get(f"help-center/{path}")
        return None


def parse_inline(text, ctx, base=None):
    base = base or {}
    out = []
    pos = 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out += styled(text[pos:m.start()], base)
        if m.group("b") is not None:
            out += parse_inline(m.group("b"), ctx, {**base, "bold": True})
        elif m.group("c") is not None:
            out += styled(m.group("c"), {**base, "code": True})
        elif m.group("i") is not None:
            out += styled(m.group("i"), {**base, "italic": True})
        else:
            label, url = m.group("lt"), m.group("lu")
            pid = ctx.resolve(url)
            if pid and "#" in url:
                out += styled(label.strip("`"), {**base, "link": f"https://buildin.ai/{pid}"})
            elif pid:
                out.append(mention(pid))
            elif re.match(r"^https?://", url):
                out += styled(label, {**base, "link": url})
            else:
                # Link to a repo file outside the handbook: show the path as code.
                rel_src = os.path.relpath(source_path(ctx.rel), ROOT) if "/" in ctx.rel else ctx.rel
                path = os.path.normpath(os.path.join(os.path.dirname(rel_src), url.split("#")[0]))
                if label.strip("`").endswith((".md", ".py", ".js", ".jsx", ".json")) or label.strip("`") == path:
                    out += styled(path, {**base, "code": True})
                    pos = m.end()
                    continue
                out += styled(label, base)
                if label.strip("`") != os.path.basename(path):
                    out += styled(" (", base) + styled(path, {**base, "code": True}) + styled(")", base)
        pos = m.end()
    if pos < len(text):
        out += styled(text[pos:], base)
    return out


def styled(text, ann):
    """Plain text run; highlights '(unconfirmed)' so open questions stand out."""
    parts = re.split(r"(\(unconfirmed[^)]*\)|unconfirmed)", text)
    res = []
    for p in parts:
        if not p:
            continue
        if "unconfirmed" in p:
            res.append(rt(p, **{**ann, "color": "orange", "bg": "light_yellow"}))
        else:
            res.append(rt(p, **ann))
    return res


# ---------- blocks ----------

def blk(kind, rich=None, children=None, **extra):
    body = dict(extra)
    if rich is not None:
        body["rich_text"] = rich
    b = {"type": kind, kind: body}
    if children:
        b["children"] = children
    return b


def callout(rich, icon="💡", bg="gray", children=None):
    b = {"type": "callout", "callout": {"rich_text": rich, "icon": {"type": "emoji", "emoji": icon},
                                         "background_color": bg}}
    if children:
        b["children"] = children
    return b


def toggle(rich, kids):
    """Native toggle block (Buildin ignores is_toggleable on headings)."""
    return {"type": "toggle", "toggle": {"rich_text": rich}, "children": kids or [blk("paragraph", [])]}


IMAGE = re.compile(r"^!\[(?P<alt>[^\]]*)\]\((?P<src>[^)]+)\)$")


def image_block(alt, src, ctx):
    hosted = ctx.images.get(os.path.basename(src))
    if not hosted:
        return None
    return {"type": "image", "image": {"type": "file", "file": {"oss_name": hosted["oss_name"], "size": hosted["size"]},
                                       "caption": [rt(alt)] if alt else []}}


def parse_blocks(lines, ctx):
    """Markdown lines -> list of blocks (no toggle/section handling)."""
    blocks = []
    i = 0
    para = []

    def flush():
        if para:
            blocks.append(blk("paragraph", parse_inline(" ".join(para), ctx)))
            para.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            flush()
            i += 1
            continue
        im = IMAGE.match(s)
        if im:
            flush()
            b = image_block(im.group("alt"), im.group("src"), ctx)
            if b:
                blocks.append(b)
            i += 1
            continue
        if s.startswith("```"):
            flush()
            lang = s[3:].strip() or "plain text"
            body = []
            i += 1
            while i < len(lines) and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            i += 1
            extra = {"language": lang}
            if lang == "mermaid":
                extra["display_mode"] = "split"
            blocks.append(blk("code", [rt("\n".join(body))], **extra))
            continue
        m = re.match(r"^(#{2,4})\s+(.*)", s)
        if m:
            flush()
            level = min(len(m.group(1)), 3)
            blocks.append(blk(f"heading_{level}", parse_inline(m.group(2), ctx)))
            i += 1
            continue
        if re.match(r"^(-{3,}|\*{3,})$", s):
            flush()
            blocks.append({"type": "divider", "divider": {}})
            i += 1
            continue
        if s.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            width = max(len(r) for r in rows)
            trows = [{"type": "table_row", "table_row": {"cells": [parse_inline(c, ctx) for c in r + [""] * (width - len(r))]}} for r in rows]
            blocks.append({"type": "table", "table": {"table_width": width, "has_column_header": True,
                                                      "width_mode": "adaptive"}, "children": trows})
            continue
        if s.startswith(">"):
            flush()
            q = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q.append(lines[i].strip()[1:].strip())
                i += 1
            text = " ".join(q)
            warn = re.match(r"^\*\*(Warning|Trap|Never|Important)", text)
            blocks.append(callout(parse_inline(text, ctx), "⚠️" if warn else "💡", "red" if warn else "blue"))
            continue
        if re.match(r"^\s*([-*]|\d+\.)\s+", line):
            flush()
            items, i = parse_list(lines, i, ctx, indent_of(line))
            blocks += items
            continue
        para.append(s)
        i += 1
    flush()
    return blocks


def indent_of(line):
    return len(line) - len(line.lstrip(" "))


def parse_list(lines, i, ctx, indent):
    items = []
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            if i + 1 < len(lines) and re.match(r"^\s*([-*]|\d+\.)\s+", lines[i + 1]) and indent_of(lines[i + 1]) >= indent:
                i += 1
                continue
            break
        m = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)", line)
        if not m:
            if indent_of(line) > indent and items:
                items[-1][items[-1]["type"]]["rich_text"] += parse_inline(" " + line.strip(), ctx)
                i += 1
                continue
            break
        ind = len(m.group(1))
        if ind < indent:
            break
        if ind > indent and items:
            kids, i = parse_list(lines, i, ctx, ind)
            items[-1].setdefault("children", []).extend(kids)
            continue
        kind = "numbered_list_item" if m.group(2)[0].isdigit() else "bulleted_list_item"
        items.append(blk(kind, parse_inline(m.group(3), ctx)))
        i += 1
    return items, i


def split_sections(lines, level, upto=False):
    out = [(None, [])]
    pat = re.compile(r"^(#{2,%d})\s+(.*)" % level) if upto else re.compile(r"^" + "#" * level + r"\s+(.*)")
    in_code = False
    for line in lines:
        if line.strip().startswith("```"):
            in_code = not in_code
        m = pat.match(line) if not in_code else None
        if m and upto:
            out.append(((len(m.group(1)), m.group(2)), []))
        elif m:
            out.append((m.group(1), []))
        else:
            out[-1][1].append(line)
    return out


def lift_facts(blocks):
    """Move 'Route:' / 'Roles:' style bullets into one quick-facts callout."""
    facts, rest = [], []
    for b in blocks:
        if b["type"] == "bulleted_list_item":
            first = b["bulleted_list_item"]["rich_text"][:1]
            label = first[0]["text"]["content"].rstrip(": ") if first and first[0].get("annotations", {}).get("bold") else ""
            if label in FACT_LABELS:
                facts.append(b)
                continue
        rest.append(b)
    if not facts:
        return blocks
    lines = []
    for f in facts:
        if lines:
            lines.append(rt("\n"))
        lines += f["bulleted_list_item"]["rich_text"]
    return [callout(lines, "📍", "gray")] + rest


def read_source(rel):
    """(title, summary lines, body lines, frontmatter) for a handbook page or an in-app guide."""
    with open(source_path(rel), encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    front = {}
    if lines and lines[0].strip() == "---":
        end = lines.index("---", 1)
        for ln in lines[1:end]:
            k, _, v = ln.partition(":")
            front[k.strip()] = v.strip()
        lines = lines[end + 1:]
    if "title" in front:
        title, body = front["title"], lines
    else:
        title, body = lines[0].lstrip("# ").strip(), lines[1:]
        # Short sidebar titles: "Admin guide: Finance (sidebar "Finance")" -> "Finance".
        title = re.sub(r"\s*\((sidebar|no sidebar)[^)]*\)$", "", re.sub(r"^Admin guide:\s*", "", title))
    if front.get("summary"):
        return title, [front["summary"]], body, front
    j = 0
    while j < len(body) and not body[j].strip():
        j += 1
    summary = []
    while j < len(body) and body[j].strip() and not body[j].startswith(("#", "-", "|", "```", ">", "!")):
        summary.append(body[j].strip())
        j += 1
    return title, summary, body[j:], front


def render_page(rel, ids, page_id, images):
    title, summary, body, front = read_source(rel)
    ctx = Ctx(rel, ids, images)
    icon, audience = style(rel)
    if front.get("roles"):
        audience = front["roles"].replace("_", " ")
    src = os.path.relpath(source_path(rel), ROOT)

    header = parse_inline(" ".join(summary), ctx) if summary else []
    meta = [rt("\n"), rt("For: ", bold=True, color="gray"), rt(audience, color="gray"),
            rt("   Verified: ", bold=True, color="gray"), rt(VERIFIED, color="gray"),
            rt("   Source: ", bold=True, color="gray"), rt(src, code=True)]
    blocks = [callout(header + meta, icon, "gray")]

    tl = TOGGLE_LEVEL.get(rel)
    if tl:
        for head, sec in split_sections(body, tl, upto=True):
            if head is None:
                blocks += parse_blocks(sec, ctx)
                continue
            level, text = head
            if level < tl:
                blocks.append(blk(f"heading_{level}", parse_inline(text, ctx)))
                blocks += parse_blocks(sec, ctx)
                continue
            blocks.append(toggle(parse_inline(text, ctx, {"bold": True}), parse_blocks(sec, ctx)))
    else:
        for head, sec in split_sections(body, 2):
            sec_blocks = parse_blocks(sec, ctx)
            if head is None:
                blocks += sec_blocks
                continue
            blocks.append(blk("heading_2", parse_inline(head, ctx)))
            blocks += lift_facts(sec_blocks) if rel.startswith("admin-guide/") else sec_blocks

    if src.startswith("backend/app/modules/help/guides/"):
        blocks.append(callout([rt("Also in the app: ", bold=True),
                               rt("open Help in the sidebar (or ? in the header) to read this guide or ask \"How do I...\" "
                                  "and get an answer that links to the steps.")], "🛟", "blue"))
    blocks.append({"type": "divider", "divider": {}})
    blocks.append(blk("paragraph", [rt("Edit this page in the repo first (", color="gray"), rt(src, code=True),
                                    rt("), then re-sync it here.", color="gray")]))
    return {"page_id": page_id, "rel": rel, "title": title, "icon": icon, "chunks": chunk(blocks)}


def count(b):
    return 1 + sum(count(c) for c in b.get("children", []))


def chunk(blocks):
    chunks, cur, n = [], [], 0
    for b in blocks:
        c = count(b)
        if cur and n + c > MAX_BLOCKS:
            chunks.append(cur)
            cur, n = [], 0
        cur.append(b)
        n += c
    if cur:
        chunks.append(cur)
    return chunks


# ---------- landing pages ----------

def first_summary(rel):
    _title, summary, _body, _front = read_source(rel)
    s = " ".join(summary)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s).replace("`", "").replace("**", "")
    return s[:180] + ("..." if len(s) > 180 else "")


def card(page_id, icon, desc, bg="gray"):
    return callout([mention(page_id), rt("\n"), rt(desc, color="gray")], icon, bg)


def grid(cards, cols=2):
    columns = [[] for _ in range(cols)]
    for n, c in enumerate(cards):
        columns[n % cols].append(c)
    return {"type": "column_list", "column_list": {},
            "children": [{"type": "column", "column": {"width_ratio": 1}, "children": col} for col in columns if col]}


def render_section(key, ids):
    folder, name, icon, blurb = SECTION_META[key]
    files = [f for f in section_files(folder) if f in ids]
    blocks = [callout([rt(blurb, bold=True), rt("\n"), rt(f"Verified {VERIFIED}. Source: ", color="gray"),
                       rt(f"docs/handbook/{folder}/", code=True)]
                      + ([rt(" and ", color="gray"), rt("backend/app/modules/help/guides/", code=True)] if key == "help" else []),
                      icon, "gray")]
    if key == "help":
        guides = [f for f in files if f.split("/")[1][:-3] in GUIDE_ORDER]
        other = [f for f in files if f not in guides]
        blocks.append(blk("heading_2", [rt("Guides by area")]))
        blocks.append(grid([card(ids[f], style(f)[0], first_summary(f)) for f in guides]))
        if other:
            blocks.append(blk("heading_2", [rt("When something goes wrong")]))
            blocks.append(grid([card(ids[f], style(f)[0], first_summary(f)) for f in other]))
    elif key == "product":
        blocks.append(blk("heading_2", [rt("Start here")]))
        blocks.append(grid([card(ids[f], style(f)[0],
                                 "Every product, architecture, deploy and security decision: context, decision, consequences, source."
                                 if f.endswith("decisions.md") else first_summary(f)) for f in files]))
        blocks.append(callout([rt("Decision status: ", bold=True), rt("Accepted", bold=True, color="green"),
                               rt(" is final. "), rt("Default (unconfirmed)", bold=True, color="orange"),
                               rt(" is a working default or placeholder waiting on JB Elite sign-off. "),
                               rt("Superseded", bold=True, color="gray"), rt(" was replaced by a later decision.")],
                              "🏷️", "blue"))
    else:
        blocks.append(blk("heading_2", [rt("Pages")]))
        blocks.append(grid([card(ids[f], style(f)[0], first_summary(f)) for f in files]))
    return {"page_id": ids[f"section:{key}"], "title": name, "icon": icon, "chunks": chunk(blocks)}


def render_root(ids):
    cards = [card(ids[f"section:{k}"], icon, blurb) for k, (_f, _n, icon, blurb) in SECTION_META.items()]
    popular = [
        ("help-center/getting-started.md", "sign in, set up MFA and find your way around"),
        ("help-center/faq.md", "quick answers for everyday questions"),
        ("help-center/sales-crm.md", "customers, pipeline, quotations and discount approvals"),
        ("admin-guide/system.md", "users, roles, rules and the approval matrix"),
        ("product/client-blockers.md", "what we still need from JB Elite before go-live"),
        ("developer/local-setup.md", "run the whole stack locally"),
        ("product/decisions.md", "why things are the way they are"),
    ]
    blocks = [
        callout([rt("JB Elite One is JB Elite's connected ERP and AI platform: sales, field sales, inventory, purchasing, "
                    "logistics, finance, expenses, HR and payroll, service, intelligence, the CEO dashboard, the customer "
                    "portal and the mobile app, in one system.", bold=True),
                 rt("\nThis is the handbook for everyone who uses, runs or builds it: how to use each module, how to "
                    "administer it, how it is built, and why it works the way it does.", color="gray")],
                "🔷", "blue"),
        blk("heading_2", [rt("Browse by section")]),
        grid(cards),
        blk("heading_2", [rt("Popular pages")]),
    ]
    for rel, why in popular:
        if rel in ids:
            blocks.append(blk("bulleted_list_item", [mention(ids[rel]), rt("  " + why, color="gray")]))
    blocks.append(blk("heading_2", [rt("Good to know")]))
    blocks.append(grid([
        callout([rt("Demo data until go-live. ", bold=True),
                 rt("Every customer, order and figure you see today is synthetic. Real JB Elite data arrives with the client exports.")],
                "🧪", "yellow"),
        callout([rt("Who reads what. ", bold=True),
                 rt("Help Center and Admin Guide are for JB Elite staff. Developer Docs are for the Bloom team. "
                    "Product & Decisions is for both.")], "👥", "gray"),
        callout([rt("Placeholders. ", bold=True),
                 rt("Rules marked PLACEHOLDER (statutory tables, chart of accounts, bank layouts and more) are working "
                    "defaults until JB Elite confirms them. See Client blockers.")], "📝", "orange"),
        callout([rt("Ask in the app. ", bold=True),
                 rt("Help in the sidebar answers \"How do I...\" questions from these same guides, with links to the steps.")],
                "🛟", "blue"),
    ]))
    blocks.append(toggle([rt("How these docs are kept current", bold=True)], [
        blk("numbered_list_item", [rt("Edit the markdown in the repo first: "), rt("docs/handbook/", code=True),
                                   rt(", or "), rt("backend/app/modules/help/guides/", code=True), rt(" for the staff guides.")]),
        blk("numbered_list_item", [rt("Re-render with "), rt("python3 scripts/buildin_sync.py", code=True),
                                   rt(" and replace the changed page here.")]),
        blk("numbered_list_item", [rt("Page IDs live in "), rt("docs/handbook/buildin-ids.json", code=True),
                                   rt("; the style rules in "), rt("docs/handbook/buildin-style.md", code=True), rt(".")]),
    ]))
    return {"page_id": ids["root"], "title": "JB Elite One Docs", "icon": "🔷", "chunks": chunk(blocks)}


def all_pages():
    pages = []
    for folder, *_ in SECTION_META.values():
        pages += section_files(folder)
    return [p for p in pages if not p.endswith("decisions.md")]  # the Decision Log is a database


def main():
    global MAX_BLOCKS
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default=os.path.join(HANDBOOK, "buildin-ids.json"))
    ap.add_argument("--images", default=os.path.join(HANDBOOK, "buildin-images.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--only", nargs="*", help="handbook paths, section:<key> or root")
    ap.add_argument("--list", action="store_true", help="print every page path and exit")
    ap.add_argument("--max-blocks", type=int, default=MAX_BLOCKS,
                    help="blocks per chunk; use ~12 when chunks pass through tool output that may be compressed")
    ap.add_argument("--split", action="store_true",
                    help="also write each chunk to <name>.<n>.json plus a manifest.json of {file, page_id, blocks, bytes}")
    a = ap.parse_args()
    MAX_BLOCKS = a.max_blocks
    if a.list:
        print("\n".join(all_pages()))
        return
    ids = json.load(open(a.ids, encoding="utf-8")) if os.path.exists(a.ids) else {}
    images = json.load(open(a.images, encoding="utf-8")) if os.path.exists(a.images) else {}
    os.makedirs(a.out, exist_ok=True)
    jobs = [(rel, lambda r=rel: render_page(r, ids, ids[r], images)) for rel in all_pages()]
    jobs += [(f"section:{k}", lambda k=k: render_section(k, ids)) for k in SECTION_META]
    jobs.append(("root", lambda: render_root(ids)))
    manifest = []
    for key, fn in jobs:
        if a.only and key not in a.only:
            continue
        if key not in ids:
            print(f"skip {key}: no page id", file=sys.stderr)
            continue
        page = fn()
        name = key.replace("/", "__").replace(":", "_").replace(".md", "") + ".json"
        with open(os.path.join(a.out, name), "w", encoding="utf-8") as fh:
            json.dump(page, fh, ensure_ascii=False, separators=(",", ":"))
        sizes = [sum(count(b) for b in c) for c in page["chunks"]]
        print(f"{name}: {len(page['chunks'])} chunk(s) {sizes}")
        if a.split:
            for n, c in enumerate(page["chunks"]):
                part = name[:-5] + f".{n:02d}.json"
                text = json.dumps({"children": c}, ensure_ascii=False, separators=(",", ":"))
                with open(os.path.join(a.out, part), "w", encoding="utf-8") as fh:
                    fh.write(text)
                manifest.append({"file": part, "page_id": page["page_id"], "top_level_blocks": len(c),
                                 "bytes": len(text.encode())})
    if a.split:
        with open(os.path.join(a.out, "manifest.json"), "w", encoding="utf-8") as fh:
            json.dump(manifest, fh, indent=1)


if __name__ == "__main__":
    main()

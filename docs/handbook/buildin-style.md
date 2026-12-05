# Buildin style guide

How the JB Elite One Docs space in Buildin is laid out, so every page looks and reads the same.

The repo is the source of truth: `docs/handbook/` for the handbook, and `backend/app/modules/help/guides/` for the 18 staff guides (the same files the in-app Help center serves). `scripts/buildin_sync.py` renders both into native Buildin blocks; nobody hand-formats pages in Buildin.

## Page anatomy

1. **Icon** on every page (see `ICONS` in `scripts/buildin_sync.py`). Sidebar titles are short ("FAQ", "Finance", "Backend").
2. **Header callout** (gray, page icon): the one-line summary (a guide's frontmatter `summary`), then `For:` (audience, or a guide's `roles`), `Verified:` (render date) and `Source:` (repo path).
3. **Body** with H2 sections. In the Admin Guide, each section's **Route**, **Roles**, **Module** and **Code** bullets are lifted into a gray "📍" quick-facts callout under the heading.
4. **Screenshots** in guides (`![caption](img/x.jpg)`) become image blocks with the caption, once uploaded (see below).
5. Guide pages end with a blue "Also in the app" callout pointing at in-app Help.
6. **Footer**: divider plus "Edit this page in the repo first".

## Block rules

| Markdown | Buildin |
| --- | --- |
| Link to another handbook page or guide | Page mention (live link) |
| Link to a repo file outside the handbook | Inline code path |
| `> **Warning** ...` / `> **Never** ...` / `> **Trap** ...` | Red callout with ⚠️ |
| `> ...` | Blue callout with 💡 |
| FAQ question (`###` in `faq.md`), troubleshooting problem (`##` in `troubleshooting.md`) | Toggle with a bold title |
| `(unconfirmed)` | Orange text on light yellow, so open questions stand out |
| Tables | Native tables (inline code kept) |
| Mermaid blocks | Code block in split view (diagram plus source) |

## Landing pages

- **Root (JB Elite One Docs):** intro callout, "Browse by section" card grid, "Popular pages", "Good to know" callouts (demo data, who reads what, placeholders, ask in the app), and a toggle on keeping the docs current.
- **Help Center:** card grid of the 18 guides, then FAQ and Troubleshooting cards.
- **Other sections:** summary callout, then a two-column grid of cards (icon, page mention, one-line description).
- **Product & Decisions:** cards for the overview, client blockers and the Decision Log database, plus a status legend (Accepted, Default (unconfirmed), Superseded).

## Pushing to Buildin

Use the Buildin CLI (`buildin`, signed in once with `buildin login --browser`), never agents copying block JSON (they rebuilt pages inexactly from compressed tool output).

- `python3 scripts/buildin_push.py rebuild [--only <handbook path> ...]`: creates a fresh page beside each old one, uploads its screenshots, appends the exact render, checks the block count, repoints landing page mentions and rewrites `buildin-ids.json` / `buildin-images.json`. Resumable via its state file.
- `python3 scripts/buildin_push.py trash-old`: moves the replaced pages to Buildin's trash (recoverable).
- `python3 scripts/buildin_push.py verify`: compares every page's block count with the render.
- The CLI cannot delete blocks, which is why pages are replaced rather than cleared. Landing pages (root, sections) are only repointed; re-render them by hand if their text changes.
- `python3 scripts/buildin_sync.py --out <dir> [--split]` still writes the block JSON for inspection.
- `developer/system-map.md` has no file under `docs/handbook/`: `SOURCE_OVERRIDES` in `scripts/buildin_sync.py` renders it from `docs/SYSTEM_MAP.md`. Edit that doc, then `rebuild --only developer/system-map.md` and `trash-old`. A brand new page also needs its card added to its section landing page by hand (`buildin block append ... after <card id>`).
- The Decision Log is a database: add or edit rows when `product/decisions.md` changes.

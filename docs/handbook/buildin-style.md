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

## Screenshots

Upload each `backend/app/modules/help/guides/img/*.jpg` with `buildin_create_file_upload` (parent: its guide page), PUT the bytes to the returned URL, then record `{"<file>.jpg": {"oss_name": ..., "size": ...}}` in `docs/handbook/buildin-images.json`. The renderer skips images not in that file.

## Re-syncing a page

1. Edit the markdown (handbook file or guide).
2. `python3 scripts/buildin_sync.py --out <dir> --only help-center/finance.md` writes the block JSON (chunks of at most 90 blocks). `--list` prints every page path.
3. Replace pages whole: create a new page under the same parent with the same title and icon, append each chunk with `buildin_append_block_children`, trash the old page, and update its id in `docs/handbook/buildin-ids.json`.
4. Landing pages: append the new blocks with `"after": <first block id>` so they sit above the child pages, then trash the old blocks (never child pages or databases).
5. Decisions: each one is a row in the Decision Log database (ID, Date, Area, Status, Source). Add a row when you add a decision to `product/decisions.md`.

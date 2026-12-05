#!/usr/bin/env python3
"""Push the rendered handbook to Buildin over its REST API, exactly, and verify it.

Renders pages with scripts/buildin_sync.py, then for each page:
  1. trashes the page's own content blocks (never child pages or databases),
  2. appends the rendered chunks (landing pages: above their child pages),
  3. re-counts the page's top-level content blocks and checks them against the render.

    export BUILDIN_TOKEN=...   # or save it in ~/.config/buildin/token (chmod 600); never commit it
    python3 scripts/buildin_push.py --dry-run          # show what would change
    python3 scripts/buildin_push.py                    # push every page
    python3 scripts/buildin_push.py --only help-center/finance.md root

The integration must be connected to the "JB Elite One Docs" root page in Buildin.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(__file__))
import buildin_sync as bs  # noqa: E402

API = os.environ.get("BUILDIN_API", "https://api.buildin.ai/v2")
KEEP = {"child_page", "child_database"}


def call(method, path, body=None, tries=4):
    token = os.environ.get("BUILDIN_TOKEN")
    path = os.path.expanduser("~/.config/buildin/token")
    if not token and os.path.exists(path):
        token = open(path, encoding="utf-8").read().strip()
    if not token:
        sys.exit("Set BUILDIN_TOKEN or put the token in ~/.config/buildin/token")
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    for attempt in range(tries):
        req = urllib.request.Request(API + path, data=data, method=method, headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            msg = e.read().decode(errors="replace")[:400]
            if e.code in (429, 500, 502, 503, 504) and attempt < tries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise SystemExit(f"{method} {path} -> {e.code}: {msg}")
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt < tries - 1:
                time.sleep(2 * (attempt + 1))
                continue
            raise SystemExit(f"{method} {path} -> {e}")


def children(page_id):
    out, cursor = [], None
    while True:
        q = f"?page_size=100" + (f"&start_cursor={cursor}" if cursor else "")
        r = call("GET", f"/blocks/{page_id}/children{q}")
        out += [b for b in r.get("results", []) if not b.get("in_trash")]
        if not r.get("has_more"):
            return out
        cursor = r.get("next_cursor")


def push(page, landing, dry):
    pid = page["page_id"]
    existing = children(pid)
    content = [b for b in existing if b["type"] not in KEEP]
    anchor = next((b["id"] for b in existing if b["type"] in KEEP), None) if landing else None
    expected = sum(len(c) for c in page["chunks"])
    label = page.get("rel") or page["title"]
    if dry:
        print(f"{label}: would trash {len(content)}, append {expected} in {len(page['chunks'])} chunk(s)")
        return True
    for b in content:
        call("DELETE", f"/blocks/{b['id']}")
    for chunk in page["chunks"]:
        before = len([b for b in children(pid) if b["type"] not in KEEP])
        body = {"children": chunk}
        if anchor:
            body["before"] = anchor
        try:
            call("PATCH", f"/blocks/{pid}/children", body, tries=1)
        except SystemExit as e:
            # A timed-out append may still have landed: only retry if the count did not move.
            after = len([b for b in children(pid) if b["type"] not in KEEP])
            if after == before:
                call("PATCH", f"/blocks/{pid}/children", body)
            elif after != before + len(chunk):
                raise SystemExit(f"{label}: partial append after error {e}")
    got = len([b for b in children(pid) if b["type"] not in KEEP])
    ok = got == expected
    print(f"{label}: {'ok' if ok else 'MISMATCH'} ({got}/{expected} blocks)")
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="handbook paths, section:<key> or root")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    ids = json.load(open(os.path.join(bs.HANDBOOK, "buildin-ids.json"), encoding="utf-8"))
    images_path = os.path.join(bs.HANDBOOK, "buildin-images.json")
    images = json.load(open(images_path, encoding="utf-8")) if os.path.exists(images_path) else {}
    bs.MAX_BLOCKS = 90
    jobs = [(rel, False, lambda r=rel: bs.render_page(r, ids, ids[r], images)) for rel in bs.all_pages()]
    jobs += [(f"section:{k}", True, lambda k=k: bs.render_section(k, ids)) for k in bs.SECTION_META]
    jobs.append(("root", True, lambda: bs.render_root(ids)))
    bad = []
    for key, landing, fn in jobs:
        if a.only and key not in a.only:
            continue
        if key not in ids:
            print(f"skip {key}: no page id", file=sys.stderr)
            continue
        if not push(fn(), landing, a.dry_run):
            bad.append(key)
    if bad:
        sys.exit(f"mismatched: {', '.join(bad)}")


if __name__ == "__main__":
    main()

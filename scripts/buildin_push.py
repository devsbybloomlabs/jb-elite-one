#!/usr/bin/env python3
"""Push the rendered handbook to Buildin exactly, through the Buildin CLI.

The Buildin CLI (`buildin`, signed in with `buildin login --browser`) cannot delete
blocks, so a page is never cleared in place. Instead `rebuild`:

  1. creates a fresh page next to each content page (same parent, title, icon),
  2. uploads that page's screenshots to it,
  3. renders the page with the new page ids (so links between pages point at the new pages)
     and appends the blocks, then checks the block count against the render,
  4. repoints every page mention on the landing pages (root and sections) from the old
     page to the new one (block update, no deletion),
  5. writes the new ids to docs/handbook/buildin-ids.json and buildin-images.json.

The old pages stay in place until `trash-old` moves them to Buildin's trash (recoverable).
State lives in --state so an interrupted run resumes where it stopped.

    python3 scripts/buildin_push.py rebuild [--only help-center/finance.md ...]
    python3 scripts/buildin_push.py trash-old
    python3 scripts/buildin_push.py verify
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))
import buildin_sync as bs  # noqa: E402

IDS = os.path.join(bs.HANDBOOK, "buildin-ids.json")
IMAGES = os.path.join(bs.HANDBOOK, "buildin-images.json")
PARENT = {"help-center": "section:help", "admin-guide": "section:admin", "developer": "section:dev", "product": "section:product"}
KEEP = {"child_page", "child_database"}


def cli(*args, body=None):
    cmd = ["buildin", "--json", *args]
    tmp = None
    if body is not None:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(body, tmp, ensure_ascii=False)
        tmp.close()
        cmd += ["--body", tmp.name]
    try:
        for attempt in range(4):
            r = subprocess.run(cmd, capture_output=True, text=True)
            try:
                out = json.loads(r.stdout or "{}")
            except json.JSONDecodeError:
                out = {"ok": False, "error": (r.stdout + r.stderr)[:300]}
            if out.get("ok"):
                return out.get("data", {})
            err = json.dumps(out.get("error"))[:300]
            if any(s in err.lower() for s in ("timeout", "timed out", "429", "502", "503", "504", "reset", "error sending request", "local_error")) and attempt < 3:
                import time; time.sleep(3 * (attempt + 1))
                continue
            raise SystemExit(f"buildin {' '.join(args)} failed: {err}")
    finally:
        if tmp:
            os.unlink(tmp.name)


def children(block_id):
    out, cursor = [], None
    while True:
        args = ["block", "children", block_id, "--page-size", "100"]
        if cursor:
            args += ["--start-cursor", cursor]
        d = cli(*args)
        out += [b for b in d.get("results", []) if not b.get("in_trash")]
        if not d.get("has_more"):
            return out
        cursor = d.get("next_cursor")


def load(path, default):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else default


def save(path, data):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=path.endswith("images.json")) + "\n")


def content_pages(only):
    pages = [p for p in bs.all_pages() if not only or p in only]
    return pages


def rebuild(a):
    ids = load(IDS, {})
    state = load(a.state, {"old": {}, "new": {}, "images": {}, "pushed": []})
    pages = content_pages(a.only)

    # 1. fresh pages, placed right after the old ones
    for rel in pages:
        if rel in state["new"]:
            continue
        old = state["old"].setdefault(rel, ids.get(rel))  # None for a brand new page
        title, _s, _b, _f = bs.read_source(rel)
        icon = bs.style(rel)[0]
        parent = ids[PARENT[rel.split("/")[0]]]
        d = cli("page", "create", body={"parent": {"page_id": parent}, "icon": {"type": "emoji", "emoji": icon},
                                       "properties": {"title": {"type": "title", "title": [{"type": "text", "text": {"content": title}}]}}})
        state["new"][rel] = d["id"]
        if old:
            cli("page", "move", d["id"], body={"parent": {"page_id": parent}, "after": old})
        save(a.state, state)
        print(f"created {rel} -> {d['id']}")

    new_ids = {**ids, **state["new"]}

    # 2. screenshots for guide pages, uploaded to their new page
    for rel in pages:
        src = bs.source_path(rel)
        if not src.startswith(bs.GUIDES):
            continue
        _t, _s, body, _f = bs.read_source(rel)
        for line in body:
            m = bs.IMAGE.match(line.strip())
            if not m:
                continue
            name = os.path.basename(m.group("src"))
            if name in state["images"]:
                continue
            d = cli("file", "upload", "--parent-page", state["new"][rel], os.path.join(bs.GUIDES, "img", name))
            state["images"][name] = {"oss_name": d.get("oss_name") or d["file"]["oss_name"],
                                     "size": d.get("size") or d["file"]["size"]}
            save(a.state, state)
            print(f"uploaded {name}")

    # 3. content
    bs.MAX_BLOCKS = 90
    for rel in pages:
        if rel in state["pushed"]:
            continue
        pid = state["new"][rel]
        page = bs.render_page(rel, new_ids, pid, state["images"])
        if [b for b in children(pid) if b["type"] not in KEEP]:
            raise SystemExit(f"{rel}: new page {pid} is not empty; resolve by hand before resuming")
        for chunk in page["chunks"]:
            cli("block", "append", pid, body={"children": chunk})
        got = len([b for b in children(pid) if b["type"] not in KEEP])
        want = sum(len(c) for c in page["chunks"])
        if got != want:
            raise SystemExit(f"{rel}: MISMATCH {got}/{want} blocks")
        state["pushed"].append(rel)
        save(a.state, state)
        print(f"pushed {rel}: {got} blocks ok")

    # 4. landing pages: repoint mentions old -> new
    swap = {state["old"][r]: state["new"][r] for r in state["new"] if state["old"].get(r)}
    for key in ["root"] + [f"section:{k}" for k in bs.SECTION_META]:
        n = repoint(ids[key], swap)
        print(f"{key}: repointed {n} block(s)")

    # 5. id maps
    save(IDS, new_ids)
    save(IMAGES, {**load(IMAGES, {}), **state["images"]})
    print("ids written; old pages still exist: run `trash-old` after checking Buildin")


def repoint(block_id, swap):
    n = 0
    for b in children(block_id):
        t = b["type"]
        if t in KEEP:
            continue
        rich = (b.get(t) or {}).get("rich_text")
        if rich and any(r.get("type") == "mention" and r["mention"].get("page", {}).get("id") in swap for r in rich):
            new_rich = []
            for r in rich:
                if r.get("type") == "mention" and r["mention"].get("page", {}).get("id") in swap:
                    new_rich.append({"type": "mention", "mention": {"type": "page", "page": {"id": swap[r["mention"]["page"]["id"]]}}})
                elif r.get("type") == "text":
                    item = {"type": "text", "text": {"content": r["text"]["content"]}}
                    if r["text"].get("link"):
                        item["text"]["link"] = r["text"]["link"]
                    ann = {k: v for k, v in (r.get("annotations") or {}).items() if v not in (False, "default", None) and k != "color"}
                    if ann:
                        item["annotations"] = ann
                    new_rich.append(item)
                else:
                    new_rich.append(r)
            cli("block", "update", b["id"], body={t: {"rich_text": new_rich}})
            n += 1
        if b.get("has_children"):
            n += repoint(b["id"], swap)
    return n


def trash_old(a):
    state = load(a.state, {})
    for rel, old in state.get("old", {}).items():
        if old and rel in state.get("pushed", []):
            cli("api", "call", "PATCH", "/v2/pages/:page_id", "--param", f"page_id={old}", body={"in_trash": True})
            print(f"trashed old {rel} ({old})")


def verify(a):
    ids = load(IDS, {})
    images = load(IMAGES, {})
    bad = 0
    for rel in content_pages(a.only):
        page = bs.render_page(rel, ids, ids[rel], images)
        want = sum(len(c) for c in page["chunks"])
        got = len([b for b in children(ids[rel]) if b["type"] not in KEEP])
        ok = got == want
        bad += not ok
        print(f"{rel}: {'ok' if ok else 'MISMATCH'} ({got}/{want})")
    sys.exit(1 if bad else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["rebuild", "trash-old", "verify"])
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--state", default=os.path.join(tempfile.gettempdir(), "jbe-buildin-push-state.json"))
    a = ap.parse_args()
    {"rebuild": rebuild, "trash-old": trash_old, "verify": verify}[a.command](a)


if __name__ == "__main__":
    main()

"""PLT-08 restore drill check: compare per-collection document counts between two databases.

    cd backend && .venv/bin/python -m scripts.verify_restore jb_elite jb_elite_restore_drill [--drop-target]

Exits 0 when every collection in the source exists in the target with the same count (system.* and the
mongod profiler collection are skipped), 1 otherwise. Counts are exact (count_documents), so run it against a
quiet source or right after the backup; a busy dev DB can gain rows between dump and check, which the report
shows as "source newer". --drop-target drops the scratch database after a successful check (never the source).
"""

import os
import sys

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


def compare(client: MongoClient, source: str, target: str) -> tuple[list[tuple], bool]:
    s, t = client[source], client[target]
    names = sorted(n for n in s.list_collection_names() if not n.startswith("system."))
    tnames = set(t.list_collection_names())
    rows, ok = [], True
    for n in names:
        a = s[n].count_documents({})
        b = t[n].count_documents({}) if n in tnames else None
        status = "ok" if a == b else ("missing" if b is None else ("source newer" if a > b else "mismatch"))
        ok &= status == "ok"
        rows.append((n, a, b, status))
    return rows, ok


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        print(__doc__)
        return 2
    source, target = args
    if source == target:
        print("source and target must differ")
        return 2
    client = MongoClient(os.environ["MONGO_URL"].strip('"'))
    rows, ok = compare(client, source, target)
    width = max(len(r[0]) for r in rows) if rows else 10
    for n, a, b, status in rows:
        print(f"{n:<{width}}  {a:>8}  {'-' if b is None else b:>8}  {status}")
    total_s, total_t = sum(r[1] for r in rows), sum(r[2] or 0 for r in rows)
    bad = [r for r in rows if r[3] != "ok"]
    print(f"\n{len(rows)} collections, {total_s} source docs, {total_t} restored docs, {len(bad)} differ -> "
          f"{'PASS' if ok else 'FAIL'}")
    if ok and "--drop-target" in argv:
        protected = os.environ.get("DB_NAME", "").strip('"')
        if target in (protected, source):
            print("refusing to drop the live database")
            return 1
        client.drop_database(target)
        print(f"dropped {target}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

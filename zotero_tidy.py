#!/usr/bin/env python3
"""zotero-tidy: audit and tidy your Zotero library via the Web API.

Read-only checks by default. Rename runs in dry-run mode unless --apply
is given. Nothing is ever deleted by this tool.

Usage:
  export ZOTERO_API_KEY=your_key ZOTERO_USER_ID=your_id
  python3 zotero_tidy.py audit            # full audit report
  python3 zotero_tidy.py audit --json     # machine-readable (agent-friendly)
  python3 zotero_tidy.py rename           # dry-run attachment renames
  python3 zotero_tidy.py rename --apply   # actually rename
"""
import argparse, json, os, re, sys, urllib.request, collections

API = "https://api.zotero.org"
SKIP_TYPES = {"attachment", "note", "annotation"}

def get(path, key):
    req = urllib.request.Request(API + path, headers={"Zotero-API-Key": key, "Zotero-API-Version": "3"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read()), r.headers

def fetch_all(uid, key, kind="items"):
    rows, start = [], 0
    while True:
        batch, headers = get(f"/users/{uid}/{kind}?limit=100&start={start}", key)
        rows += batch
        start += len(batch)
        if start >= int(headers.get("Total-Results", 0)) or not batch:
            return rows

def norm_doi(d):
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", (d or "").strip().lower())

def year_of(d):
    m = re.search(r"(19|20)\d{2}", d.get("date") or "")
    return m.group(0) if m else None

def build_report(items, colls):
    by_key = {it["key"]: it["data"] for it in items}
    coll_name = {c["key"]: c["data"].get("name", c["key"]) for c in colls}
    dois = collections.defaultdict(list)
    attachments, orphans, missing_doi, missing_year = [], [], [], []
    coll_bytes = collections.Counter()
    for it in items:
        d = it["data"]
        if d.get("deleted"):
            continue
        if d.get("itemType") == "attachment":
            attachments.append(d)
            parent = by_key.get(d.get("parentItem"))
            if not parent:
                orphans.append(d.get("filename") or d.get("title") or it["key"])
            else:
                for ck in parent.get("collections") or []:
                    coll_bytes[coll_name.get(ck, ck)] += d.get("filesize") or 0
            continue
        if d.get("itemType") in SKIP_TYPES:
            continue
        title = (d.get("title") or "(untitled)")[:60]
        if norm_doi(d.get("DOI")):
            dois[norm_doi(d["DOI"])].append(title)
        else:
            missing_doi.append(title)
        if not year_of(d):
            missing_year.append(title)
    dupes = {k: v for k, v in dois.items() if len(v) > 1}
    sized = sorted(attachments, key=lambda a: -(a.get("filesize") or 0))
    return {
        "items": len(items),
        "attachments": len(attachments),
        "duplicate_dois": [{"doi": k, "count": len(v), "title": v[0]} for k, v in dupes.items()],
        "orphan_attachments": orphans,
        "missing_doi": missing_doi,
        "missing_year": missing_year,
        "storage_mb": round(sum(a.get("filesize") or 0 for a in attachments) / 1e6, 1),
        "largest": [{"mb": round((a.get("filesize") or 0) / 1e6, 1),
                     "filename": a.get("filename", "?")} for a in sized[:15]],
        "storage_by_collection_mb": {k: round(v / 1e6, 1)
                                     for k, v in coll_bytes.most_common()},
    }

def print_report(r):
    print(f"Items: {r['items']}  Attachments: {r['attachments']}")
    print(f"\nDuplicate DOIs: {len(r['duplicate_dois'])}")
    for d in r["duplicate_dois"]:
        print(f"  {d['doi']} x{d['count']}: {d['title']}")
    print(f"\nOrphan attachments (no parent item): {len(r['orphan_attachments'])}")
    for name in r["orphan_attachments"][:15]:
        print(f"  {name}")
    print(f"\nItems missing DOI: {len(r['missing_doi'])}")
    for t in r["missing_doi"][:10]:
        print(f"  {t}")
    print(f"\nItems missing year: {len(r['missing_year'])}")
    for t in r["missing_year"][:10]:
        print(f"  {t}")
    print(f"\nAttachment storage (reported sizes): {r['storage_mb']} MB")
    print("Largest attachments:")
    for a in r["largest"]:
        print(f"  {a['mb']:7.1f} MB  {a['filename']}")
    if r["storage_by_collection_mb"]:
        print("\nStorage by collection (attachment bytes, shared items counted per collection):")
        for name, mb in r["storage_by_collection_mb"].items():
            print(f"  {mb:7.1f} MB  {name}")
    print("\nTip: free quota is 300 MB, and trash counts toward it. "
          "Permanently delete confirmed-duplicate PDFs from trash to reclaim space.")

def short_title(title, words=6):
    t = re.sub(r"[^\w\- ]", "", title or "untitled")
    return "-".join(t.split()[:words]) or "untitled"

def rename(items, uid, key, apply):
    by_key = {it["key"]: it["data"] for it in items}
    planned = 0
    for it in items:
        d = it["data"]
        if d.get("itemType") != "attachment" or not (d.get("filename") or "").lower().endswith(".pdf"):
            continue
        parent = by_key.get(d.get("parentItem"), {})
        if not parent.get("title"):
            continue
        author = (parent.get("creators") or [{}])[0].get("lastName", "Unknown")
        year = year_of(parent) or "n.d."
        new = f"{short_title(parent['title'])}_{author}_{year}.pdf"
        if new == d["filename"]:
            continue
        planned += 1
        print(f"  {d['filename']}  ->  {new}")
        if apply:
            body = json.dumps({"filename": new, "title": new}).encode()
            req = urllib.request.Request(f"{API}/users/{uid}/items/{it['key']}", data=body, method="PATCH",
                headers={"Zotero-API-Key": key, "Zotero-API-Version": "3",
                         "Content-Type": "application/json",
                         "If-Unmodified-Since-Version": str(it["version"])})
            urllib.request.urlopen(req, timeout=60).read()
    print(f"\n{planned} rename(s) {'applied' if apply else 'planned (dry-run; add --apply to execute)'}")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=["audit", "rename"])
    p.add_argument("--apply", action="store_true", help="rename only: actually apply")
    p.add_argument("--json", action="store_true", help="audit only: JSON output")
    args = p.parse_args()
    key, uid = os.environ.get("ZOTERO_API_KEY"), os.environ.get("ZOTERO_USER_ID")
    if not key or not uid:
        sys.exit("Set ZOTERO_API_KEY and ZOTERO_USER_ID (https://www.zotero.org/settings/keys)")
    items = fetch_all(uid, key)
    if args.command == "rename":
        rename(items, uid, key, args.apply)
    else:
        report = build_report(items, fetch_all(uid, key, "collections"))
        print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else "", end="")
        if not args.json:
            print_report(report)

if __name__ == "__main__":
    main()

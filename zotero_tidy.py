#!/usr/bin/env python3
"""zotero-tidy: audit and tidy your Zotero library via the Web API.

Read-only checks by default. Rename runs in dry-run mode unless --apply
is given. Nothing is ever deleted by this tool.

Usage:
  export ZOTERO_API_KEY=your_key ZOTERO_USER_ID=your_id
  python3 zotero_tidy.py audit            # duplicates + storage report
  python3 zotero_tidy.py rename           # dry-run attachment renames
  python3 zotero_tidy.py rename --apply   # actually rename
"""
import argparse, json, os, re, sys, urllib.request, collections

API = "https://api.zotero.org"

def get(path, key):
    req = urllib.request.Request(API + path, headers={"Zotero-API-Key": key, "Zotero-API-Version": "3"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read()), r.headers

def fetch_all(uid, key):
    items, start = [], 0
    while True:
        batch, headers = get(f"/users/{uid}/items?limit=100&start={start}", key)
        items += batch
        start += len(batch)
        if start >= int(headers.get("Total-Results", 0)) or not batch:
            return items

def norm_doi(d):
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", (d or "").strip().lower())

def audit(items):
    dois = collections.defaultdict(list)
    attachments = []
    for it in items:
        d = it["data"]
        if d.get("itemType") == "attachment":
            attachments.append(d)
        elif norm_doi(d.get("DOI")):
            dois[norm_doi(d["DOI"])].append(d.get("title", "")[:60])
    dupes = {k: v for k, v in dois.items() if len(v) > 1}
    print(f"Items: {len(items)}  Attachments: {len(attachments)}")
    print(f"\nDuplicate DOIs: {len(dupes)}")
    for doi, titles in dupes.items():
        print(f"  {doi} x{len(titles)}: {titles[0]}")
    sized = sorted((a for a in attachments if a.get("md5")), key=lambda a: -(a.get("filesize") or 0))
    total = sum(a.get("filesize") or 0 for a in attachments)
    print(f"\nAttachment storage (reported sizes): {total/1e6:.1f} MB")
    print("Largest attachments:")
    for a in sized[:15]:
        print(f"  {(a.get('filesize') or 0)/1e6:7.1f} MB  {a.get('filename','?')}")
    print("\nTip: free quota is 300 MB. Delete duplicate PDFs from trash to reclaim space.")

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
        year = (parent.get("date") or "")[:4] or "n.d."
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
    args = p.parse_args()
    key, uid = os.environ.get("ZOTERO_API_KEY"), os.environ.get("ZOTERO_USER_ID")
    if not key or not uid:
        sys.exit("Set ZOTERO_API_KEY and ZOTERO_USER_ID (https://www.zotero.org/settings/keys)")
    items = fetch_all(uid, key)
    audit(items) if args.command == "audit" else rename(items, uid, key, args.apply)

if __name__ == "__main__":
    main()

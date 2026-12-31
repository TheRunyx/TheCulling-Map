#!/usr/bin/env python3
"""Write <folder>/news.json for the NEWS popup from the git history, newest first.

  python3 -I tools/build_news.py <folder>

Every commit subject becomes an entry: [{"date": "2026-12-30", "hash": "aecaa85", "text": "..."}, ...].
Left out: commits with "[skip news]" anywhere in the message, and the hashes listed in news-skip.txt (the subject's own
"[skip news]" tag is never shown). Run by tools/build_site.sh (production copy) and serve.sh (dev, into the repository
folder; that news.json is git-ignored). Needs the full history: the Pages workflow checks out with fetch-depth 0.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = "[skip news]"


def skip_list():
    path = os.path.join(ROOT, "news-skip.txt")
    if not os.path.isfile(path):
        return []
    out = []
    for line in open(path, encoding="utf-8"):
        h = line.split("#", 1)[0].split()
        if h:
            if len(h[0]) < 7:
                sys.exit(f"news-skip.txt: hash too short: {h[0]}")
            out.append(h[0].lower())
    return out


def main():
    skip = skip_list()
    # one record per commit: full hash, short hash, date, whole message; \x1e between commits, \x1f between fields
    log = subprocess.run(["git", "-C", ROOT, "log", "--no-merges", "--format=%H%x1f%h%x1f%ad%x1f%B%x1e", "--date=short"],
                         check=True, capture_output=True, text=True, encoding="utf-8").stdout
    news, skipped = [], 0
    for rec in log.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        full, short, date, msg = rec.split("\x1f", 3)
        text = msg.strip().split("\n", 1)[0].replace(TAG, "").strip()
        if TAG in msg or any(full.startswith(h) for h in skip) or not text:
            skipped += 1
            continue
        news.append({"date": date, "hash": short, "text": text})
    with open(os.path.join(sys.argv[1], "news.json"), "w", encoding="utf-8") as f:
        json.dump(news, f, ensure_ascii=False, indent=1)
    print(f"news.json: {len(news)} entries ({skipped} skipped)")


if __name__ == "__main__":
    main()

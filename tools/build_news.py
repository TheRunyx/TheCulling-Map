#!/usr/bin/env python3
"""Write <folder>/news.json for the NEWS popup from the git history, newest first.

  python3 -I tools/build_news.py <folder>

Every commit subject becomes an entry: [{"date": "2026-12-30", "hash": "aecaa85", "text": "..."}, ...].
Left out: commits with "[skip news]" anywhere in the message, and the hashes listed in news-skip.txt (the subject's own
"[skip news]" tag is never shown). Run by tools/build_site.sh (production copy) and serve.sh (dev, into the repository
folder; that news.json is git-ignored). Needs the full history: CI clones are often shallow (Cloudflare Workers Builds,
actions/checkout without fetch-depth 0), so a shallow repository is unshallowed first; if that fails, the news are built from
the commits that are there and a warning is printed.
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


def git(*args, check=True):
    return subprocess.run(["git", "-C", ROOT, *args], check=check, capture_output=True, text=True, encoding="utf-8")


def full_history():
    if git("rev-parse", "--is-shallow-repository").stdout.strip() != "true":
        return
    print("news.json: shallow clone, fetching the full history")
    r = git("fetch", "--unshallow", "--quiet", check=False)
    if r.returncode != 0:
        print(f"WARNING news.json: could not fetch the full history, older entries are missing\n{r.stderr.strip()}", file=sys.stderr)


def main():
    full_history()
    skip = skip_list()
    # one record per commit: full hash, short hash, date, whole message; \x1e between commits, \x1f between fields
    log = git("log", "--no-merges", "--format=%H%x1f%h%x1f%ad%x1f%B%x1e", "--date=short").stdout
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

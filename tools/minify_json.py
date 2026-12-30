#!/usr/bin/env python3
"""Minify every .json file below a folder in place (no spaces, no line breaks, UTF-8 instead of \\u escapes).

  python3 -I tools/minify_json.py <folder>

Only for the production copy (tools/build_site.sh runs it on _site/); the sources in the repository stay readable.
The parsed content is checked to be identical after writing; a file that does not parse stops the build.
"""
import json
import os
import sys


def main():
    root = sys.argv[1]
    files = before = after = 0
    for d, _, names in os.walk(root):
        for n in names:
            if not n.endswith(".json"):
                continue
            p = os.path.join(d, n)
            raw = open(p, encoding="utf-8").read()
            data = json.loads(raw)
            out = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
            assert json.loads(out) == data, p
            with open(p, "w", encoding="utf-8") as f:     # rsync gave us a real copy of the file, never a link to the source
                f.write(out)
            files += 1
            before += len(raw.encode())
            after += len(out.encode())
    print(f"minified {files} json files: {before / 1e3:.0f} kB -> {after / 1e3:.0f} kB")


if __name__ == "__main__":
    main()

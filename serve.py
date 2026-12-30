#!/usr/bin/env python3
# Static server for the viewer:  python3 serve.py [port]
#  - every file gets an ETag (+ Last-Modified). Data/JSON/HTML: "Cache-Control: no-cache" = the browser keeps its copy but revalidates it each
#    time (If-None-Match -> 304, no body), so edits show up at once.
#  - tiles (/tiles/ in the URL): "Cache-Control: public, max-age=43200" = cached for 12 h without asking the server at all
#    (afterwards revalidated via ETag). After re-building tiles, hard-reload (Ctrl+Shift+R) to see them before the 12 h are over.
#  - tiles that do not exist (they are omitted when completely black) are answered with a black tile instead of a 404
import http.server, os, sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))
BLACK = open("black.jpg", "rb").read()
TILE_CC = "public, max-age=%d" % (12 * 3600)
BLACK_ETAG = '"black-%d"' % len(BLACK)
def etag_of(st): return '"%x-%x-%x"' % (st.st_mtime_ns, st.st_size, st.st_ino)
class H(http.server.SimpleHTTPRequestHandler):
    etag = None
    def end_headers(self):
        self.send_header("Cache-Control", TILE_CC if "/tiles/" in self.path else "no-cache")
        if self.etag: self.send_header("ETag", self.etag)
        super().end_headers()
    def matches(self, etag):
        inm = self.headers.get("If-None-Match")
        return bool(inm) and (inm.strip() == "*" or etag in [t.strip().removeprefix("W/") for t in inm.split(",")])
    def do_GET(self):
        self.etag = None
        if self.path.startswith("/tiles/"): self.path = "/maps/island" + self.path
        p = self.translate_path(self.path.split("?")[0])
        if "/tiles/" in self.path and self.path.split("?")[0].endswith(".jpg") and not os.path.exists(p):
            self.etag = BLACK_ETAG
            if self.matches(BLACK_ETAG): self.send_response(304); self.end_headers(); return
            self.send_response(200); self.send_header("Content-Type", "image/jpeg"); self.send_header("Content-Length", str(len(BLACK)))
            self.end_headers(); self.wfile.write(BLACK); return
        if os.path.isfile(p):
            st = os.stat(p); self.etag = etag_of(st)
            if self.matches(self.etag): self.send_response(304); self.end_headers(); return
        super().do_GET()
    def do_HEAD(self):
        self.etag = None
        p = self.translate_path(self.path.split("?")[0])
        if os.path.isfile(p): self.etag = etag_of(os.stat(p))
        super().do_HEAD()
    def log_message(self, f, *a):
        if "/tiles/" not in (str(a[0]) if a else ""): super().log_message(f, *a)
port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
print(f"open http://localhost:{port}")
http.server.ThreadingHTTPServer(("", port), H).serve_forever()

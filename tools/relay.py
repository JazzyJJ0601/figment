"""The VM-facing half of tools/relay."""
import itertools
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BOX, count = Path("/figment/work/relay"), itertools.count(1)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        base = BOX / f"{next(count):03}"
        base.with_suffix(".part").write_bytes(self.rfile.read(int(self.headers["Content-Length"])))
        base.with_suffix(".part").rename(base.with_suffix(".ask"))
        while not base.with_suffix(".reply").exists():
            time.sleep(0.3)
        body = base.with_suffix(".reply").read_bytes()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


ThreadingHTTPServer(("127.0.0.1", 8018), Handler).serve_forever()

"""Package cache for test VMs: fetch each file once, then serve it locally."""
import shutil
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPSTREAM = "https://geo.mirror.pkgbuild.com"
STORE = Path("/figment/work/mirror")
SEEDS = [Path("/var/cache/pacman/pkg")]
locks, guard = {}, threading.Lock()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        name = Path(urllib.request.url2pathname(self.path)).name
        path = STORE / name
        with guard:
            lock = locks.setdefault(name, threading.Lock())
        try:
            with lock:
                seed = next((s / name for s in SEEDS if (s / name).is_file()), None)
                if seed:
                    path = seed
                # Databases change; packages never do.
                elif not path.is_file() or ".pkg.tar" not in name:
                    part = STORE / (name + ".part")
                    with urllib.request.urlopen(UPSTREAM + self.path, timeout=60) as r, part.open("wb") as f:
                        shutil.copyfileobj(r, f)
                    part.rename(path)
        except urllib.error.HTTPError as e:
            return self.send_error(e.code)
        except OSError:
            return self.send_error(502)
        self.send_response(200)
        self.send_header("Content-Length", str(path.stat().st_size))
        self.end_headers()
        with path.open("rb") as f:
            shutil.copyfileobj(f, self.wfile)

    def log_message(self, *args):
        pass


STORE.mkdir(parents=True, exist_ok=True)
ThreadingHTTPServer(("127.0.0.1", 8017), Handler).serve_forever()

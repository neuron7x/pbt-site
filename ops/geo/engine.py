#!/usr/bin/env python3
"""Локальний рушій маршрутів: Valhalla (pyvalhalla) за 127.0.0.1 — лише для server/geo.py, не для мережі.

    engine.py --tiles <GEO_DIR>/valhalla_tiles.tar [--port 4181] [--parallel 2]

POST /route | /isochrone | /locate з JSON-запитом Valhalla → JSON-відповідь. Помилка запиту (немає шляху, точка поза
дорогами) → 400; будь-що інше → 500. Паралельність обмежена семафором: комп'ютер спільний, CRM у пріоритеті."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import sys
import threading

ACTIONS = ('route', 'isochrone', 'locate')
MAX_BODY = 64 * 1024


def make_handler(actor_for_thread, gate):
    class H(BaseHTTPRequestHandler):
        timeout = 15

        def _send(self, code, body):
            raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode('utf-8')
            self.send_response(code); self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw))); self.end_headers(); self.wfile.write(raw)

        def do_GET(self):
            return self._send(200, {'ok': True}) if self.path == '/status' else self._send(404, {'error': 'not_found'})

        def do_POST(self):
            action = self.path.strip('/')
            n = int(self.headers.get('Content-Length') or 0)
            if action not in ACTIONS or not 0 < n <= MAX_BODY:
                return self._send(404 if action not in ACTIONS else 413, {'error': 'request'})
            try:
                req = json.loads(self.rfile.read(n))
            except ValueError:
                return self._send(400, {'error': 'json'})
            if not gate.acquire(timeout=10):
                return self._send(503, {'error': 'busy'})
            try:
                out = getattr(actor_for_thread(), action)(req)
            except RuntimeError as e:                     # valhalla: «No path could be found», «No suitable edges near location»
                return self._send(400, {'error': str(e)[:200]})
            except Exception as e:  # noqa: BLE001
                return self._send(500, {'error': type(e).__name__})
            finally:
                gate.release()
            return self._send(200, out if isinstance(out, (dict, list)) else str(out).encode('utf-8'))

        def log_message(self, *a):                        # запити несуть координати — у журнал не пишемо
            pass
    return H


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--tiles', required=True)
    ap.add_argument('--port', type=int, default=4181)
    ap.add_argument('--parallel', type=int, default=2)
    a = ap.parse_args(argv)
    import valhalla
    config = valhalla.get_config(tile_extract=a.tiles, tile_dir='', verbose=False)
    local = threading.local()

    def actor():
        if not hasattr(local, 'actor'):
            local.actor = valhalla.Actor(config)
        return local.actor
    actor().status()                                      # зламаний граф — відмова на старті, не на першому кліку
    httpd = ThreadingHTTPServer(('127.0.0.1', a.port), make_handler(actor, threading.BoundedSemaphore(a.parallel)))
    httpd.daemon_threads = True
    print(f'geo engine on 127.0.0.1:{a.port}, pyvalhalla {valhalla.__version__}', flush=True)
    httpd.serve_forever()


if __name__ == '__main__':
    sys.exit(main())

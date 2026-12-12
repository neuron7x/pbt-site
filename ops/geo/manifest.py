#!/usr/bin/env python3
"""Маніфест геоданих: провенанс до хеша. manifest.py --dir out --osm-sha256 … --osm-timestamp … --planetiler … > manifest.json"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

LIMIT = 2 * 1024 ** 3 - 1          # стеля файла релізу GitHub


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    for k in ('osm-sha256', 'osm-timestamp', 'osm-url', 'planetiler', 'valhalla', 'osmium', 'source-sha'):
        ap.add_argument(f'--{k}', required=True)
    a = ap.parse_args(argv)
    files = {}
    for p in sorted(Path(a.dir).iterdir()):
        if p.name == 'manifest.json' or not p.is_file():
            continue
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''):
                h.update(chunk)
        files[p.name] = {'bytes': p.stat().st_size, 'sha256': h.hexdigest()}
    need = {'ukraine.pmtiles', 'valhalla_tiles.tar', 'places.json', 'route-check.json', 'restrictions.json', 'admin.json', 'roads.sqlite'}
    bad = sorted(need - files.keys()) + sorted(n for n, v in files.items() if not 0 < v['bytes'] <= LIMIT)
    manifest = {'schema': 'pbt-geo-manifest-v1',
                'osm': {'url': a.osm_url, 'sha256': a.osm_sha256, 'timestamp': a.osm_timestamp,
                        'license': '© учасники OpenStreetMap, ODbL 1.0'},
                'tools': {'planetiler': a.planetiler, 'pyvalhalla': a.valhalla, 'osmium': a.osmium},
                'source_sha': a.source_sha, 'files': files}
    json.dump(manifest, sys.stdout, ensure_ascii=False, indent=1); print()
    if bad:
        print(f'manifest: бракує або поза межею розміру: {bad}', file=sys.stderr)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())

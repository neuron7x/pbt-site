#!/usr/bin/env python3
"""Індекс населених пунктів для пошуку й оберненого геокодування: geojsonseq (osmium export) зі stdin → компактний JSON.

    osmium export places.osm.pbf -f geojsonseq -x print_record_separator=false | places.py --out places.json

Рядок: [назва, тип, широта, довгота, населення|0, КАТОТТГ|""] — назва українською (name:uk, інакше name).
Без назви або поза типами city/town/village/hamlet — пропускаємо. Порядок детермінований: тип, назва, координати."""
import argparse
import json
import sys

KINDS = {'city': 0, 'town': 1, 'village': 2, 'hamlet': 3}


def rows(lines):
    out = []
    for line in lines:
        line = line.strip().lstrip('\x1e')
        if not line:
            continue
        f = json.loads(line)
        p, g = f.get('properties') or {}, f.get('geometry') or {}
        name, kind = (p.get('name:uk') or p.get('name') or '').strip(), p.get('place')
        if not name or kind not in KINDS or g.get('type') != 'Point':
            continue
        lon, lat = g['coordinates'][:2]
        pop = ''.join(ch for ch in str(p.get('population', '')) if ch.isdigit())
        out.append([name, kind, round(lat, 5), round(lon, 5), int(pop) if pop else 0, (p.get('katotth') or '').strip()])
    out.sort(key=lambda r: (KINDS[r[1]], r[0], r[2], r[3]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True)
    ap.add_argument('--min', type=int, default=20000)          # Україна: ~29 тис. поселень; менше — зламаний екстракт
    ap.add_argument('--min-cities', type=int, default=20)
    a = ap.parse_args(argv)
    data = rows(sys.stdin)
    with open(a.out, 'w', encoding='utf-8') as f:
        json.dump({'fields': ['name', 'kind', 'lat', 'lon', 'population', 'katottg'], 'places': data}, f, ensure_ascii=False, separators=(',', ':'))
    counts = {k: sum(r[1] == k for r in data) for k in KINDS}
    print(json.dumps({'places': len(data), **counts}, ensure_ascii=False))
    return 0 if counts['city'] >= a.min_cities and len(data) >= a.min else 1


if __name__ == '__main__':
    sys.exit(main())

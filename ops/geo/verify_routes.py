#!/usr/bin/env python3
"""Числова перевірка графа доріг на еталонних маршрутах — до того, як дані вважаються придатними (fail-closed).

    verify_routes.py --tiles valhalla_tiles.tar --out route-check.json

Для кожного еталона (ops/geo/reference_routes.json; км — з content/site.json, незалежний рушій OSRM):
  1. легковий маршрут у допуску max(4 %, 6 км) від еталона;
  2. маршрут ≥ геодезичної відстані WGS84 (server/geodesy.py) — дорога не коротша за еліпсоїд;
  3. вантажний профіль (габарити з еталона): час ≥ легкового, довжина ≥ геодезичної.
Плюс димові: ізохрона 30 хв від бази — непорожній полігон; locate — ребро з класом дороги й покриттям.
Код 0 лише якщо пройшло все; звіт пишеться завжди."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server import geodesy  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--tiles', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args(argv)
    import valhalla                                      # лише в середовищі геозбірки (ops/geo/requirements.txt)
    actor = valhalla.Actor(valhalla.get_config(tile_extract=a.tiles, verbose=False))
    ref = json.loads((ROOT / 'ops/geo/reference_routes.json').read_text(encoding='utf-8'))
    km = {k: v['km'] for k, v in json.loads((ROOT / 'content/site.json').read_text(encoding='utf-8'))['routes']['to'].items()}
    base, tol = ref['from'], ref['tolerance']
    pt = lambda p: {'lat': p['lat'], 'lon': p['lon']}   # noqa: E731
    report, ok = {'valhalla': getattr(valhalla, '__version__', '?'), 'routes': {}}, True
    for name, dst in ref['to'].items():
        geo = geodesy.inverse(base['lat'], base['lon'], dst['lat'], dst['lon']) / 1000
        row = {'ref_km': km[name], 'geodesic_km': round(geo, 3)}
        try:
            req = {'locations': [pt(base), pt(dst)], 'units': 'kilometers'}
            car = actor.route({**req, 'costing': 'auto'})['trip']['summary']
            trk = actor.route({**req, 'costing': 'truck', 'costing_options': {'truck': ref['truck']}})['trip']['summary']
            row.update(auto_km=round(car['length'], 2), auto_min=round(car['time'] / 60, 1),
                       truck_km=round(trk['length'], 2), truck_min=round(trk['time'] / 60, 1))
            row['checks'] = {
                'auto_within_tolerance': abs(car['length'] - km[name]) <= max(tol['relative'] * km[name], tol['km']),
                'auto_not_shorter_than_geodesic': car['length'] >= geo,
                'truck_not_shorter_than_geodesic': trk['length'] >= geo,
                'truck_not_faster_than_auto': trk['time'] >= car['time']}
        except Exception as e:  # noqa: BLE001 — збій маршруту = провал перевірки, не виняток збірки
            row['error'] = f'{type(e).__name__}: {e}'[:300]
            row['checks'] = {'routed': False}
        ok &= all(row['checks'].values())
        report['routes'][name] = row
    try:
        iso = actor.isochrone({'locations': [pt(base)], 'costing': 'auto', 'contours': [{'time': 30}], 'polygons': True})
        ring = iso['features'][0]['geometry']['coordinates'][0]
        report['isochrone_30min_vertices'] = len(ring)
        loc = actor.locate({'locations': [pt(base)], 'costing': 'auto', 'verbose': True})[0]
        edge = loc['edges'][0]['edge_info'] | {k: loc['edges'][0]['edge'].get(k) for k in ('classification', 'surface', 'speed', 'length')}
        report['locate_sample'] = edge
        ok &= len(ring) >= 8 and bool(loc['edges'])
    except Exception as e:  # noqa: BLE001
        report['smoke_error'] = f'{type(e).__name__}: {e}'[:300]; ok = False
    report['ok'] = bool(ok)
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())

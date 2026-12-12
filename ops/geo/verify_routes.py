#!/usr/bin/env python3
"""Числова перевірка графа доріг на еталонних маршрутах — до того, як дані вважаються придатними (fail-closed).

    verify_routes.py --tiles valhalla_tiles.tar --out route-check.json [--reference ops/geo/reference_routes.json]

Для кожного еталона (км — з самого еталона або з content/site.json: незалежний рушій OSRM, ті самі дані OSM):
  1. легковий маршрут у жорсткому допуску tolerance.relative (10 %: інший рушій з іншою моделлю швидкості може
     обрати іншу дорогу) або tolerance.km; відхилення понад tolerance.target (4 %) — у звіті як «review», не збій;
     еталон без км (передпольотна проба на малому екстракті) — лише інваріанти 2–3;
  2. маршрут ≥ геодезичної відстані WGS84 (server/geodesy.py) — дорога не коротша за еліпсоїд;
  3. вантажний профіль (габарити з еталона): маршрут є (еталонні точки мусять бути досяжні автопоїздом),
     час ≥ легкового, довжина ≥ геодезичної.
Плюс димові: ізохрона 30 хв від бази — непорожній полігон; locate — знайдено ребро дороги біля бази;
ізодистанція автопоїзда 10 км (модель сталої швидкості, web/js/karta-travel.mjs): рушій підтверджує метрику
«distance», а зона лежить у геодезичному крузі того ж радіуса — шлях дорогами не коротший за еліпсоїд.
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
    ap.add_argument('--reference', default=str(ROOT / 'ops/geo/reference_routes.json'))
    a = ap.parse_args(argv)
    import valhalla                                      # лише в середовищі геозбірки (ops/geo/requirements.txt)
    actor = valhalla.Actor(valhalla.get_config(tile_extract=a.tiles, tile_dir='', verbose=False))
    ref = json.loads(Path(a.reference).read_text(encoding='utf-8'))
    site = {k: v['km'] for k, v in json.loads((ROOT / 'content/site.json').read_text(encoding='utf-8'))['routes']['to'].items()}
    km = {k: v['km'] if 'km' in v else site[k] for k, v in ref['to'].items()}
    base, tol = ref['from'], ref['tolerance']
    pt = lambda p: {'lat': p['lat'], 'lon': p['lon']}   # noqa: E731
    report, ok = {'valhalla': getattr(valhalla, '__version__', '?'), 'reference': Path(a.reference).name, 'routes': {}, 'review': []}, True
    for name, dst in ref['to'].items():
        geo = geodesy.inverse(base['lat'], base['lon'], dst['lat'], dst['lon']) / 1000
        row = {'ref_km': km[name], 'geodesic_km': round(geo, 3)}
        req, car, trk = {'locations': [pt(base), pt(dst)], 'units': 'kilometers'}, None, None
        row['checks'] = {}
        for profile, extra in (('auto', {'costing': 'auto'}), ('truck', {'costing': 'truck', 'costing_options': {'truck': ref['truck']}})):
            try:                                         # профілі окремо: у звіті видно, який саме не проїхав
                s = actor.route({**req, **extra})['trip']['summary']
                row[f'{profile}_km'], row[f'{profile}_min'] = round(s['length'], 2), round(s['time'] / 60, 1)
                car, trk = (s, trk) if profile == 'auto' else (car, s)
            except Exception as e:  # noqa: BLE001 — збій маршруту = провал перевірки, не виняток збірки
                row[f'{profile}_error'] = f'{type(e).__name__}: {e}'[:300]
            row['checks'][f'{profile}_routed'] = f'{profile}_km' in row
        if car and trk:
            if km[name] is not None:
                dev = abs(car['length'] - km[name])
                row['deviation_pct'] = round(100 * dev / km[name], 2)
                row['checks']['auto_within_tolerance'] = dev <= max(tol['relative'] * km[name], tol['km'])
                if dev > max(tol['target'] * km[name], tol['km']):
                    report['review'].append(name)
            row['checks'] |= {
                'auto_not_shorter_than_geodesic': car['length'] >= geo,
                'truck_not_shorter_than_geodesic': trk['length'] >= geo,
                'truck_not_faster_than_auto': trk['time'] >= car['time']}
        ok &= all(row['checks'].values())
        report['routes'][name] = row
    try:
        iso = actor.isochrone({'locations': [pt(base)], 'costing': 'auto', 'contours': [{'time': 30}], 'polygons': True})
        ring = iso['features'][0]['geometry']['coordinates'][0]
        report['isochrone_30min_vertices'] = len(ring)
        loc = actor.locate({'locations': [pt(base)], 'costing': 'auto', 'verbose': True})[0]
        report['locate_sample'] = (loc.get('edges') or [None])[0]         # сира форма ребра — під неї пишеться панель кліку
        ok &= len(ring) >= 8 and bool(loc.get('edges'))
        d_km = 10
        zone = actor.isochrone({'locations': [pt(base)], 'costing': 'truck', 'costing_options': {'truck': ref['truck']},
                                'contours': [{'distance': d_km}], 'polygons': True})['features'][0]
        far = max(geodesy.inverse(base['lat'], base['lon'], lat, lon) for lon, lat in zone['geometry']['coordinates'][0]) / 1000
        report['truck_reach_10km'] = {'properties': zone.get('properties'), 'vertices': len(zone['geometry']['coordinates'][0]),
                                      'farthest_geodesic_km': round(far, 3)}
        # запас 10 % + 0,5 км — крок сітки ізолінії рушія; нижня межа відсікає вироджену зону
        ok &= (zone.get('properties') or {}).get('metric') == 'distance' and 0.3 * d_km <= far <= 1.1 * d_km + 0.5
    except Exception as e:  # noqa: BLE001
        report['smoke_error'] = f'{type(e).__name__}: {e}'[:300]; ok = False
    report['ok'] = bool(ok)
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())

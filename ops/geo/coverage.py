#!/usr/bin/env python3
"""Зв'язність графа доріг (ітерація 7, docs/geo/SPEC.md): чи доїжджає маршрут від бази до кожного міста й селища.

    coverage.py --tiles valhalla_tiles.tar --places places.json --out coverage.json [--kinds city,town] [--min-auto 0.98]

Для кожного поселення обраних типів — маршрут від бази легковим і автопоїздом (габарити з reference_routes.json).
Звіт: частка досяжних, список недосяжних з причиною, медіана відношення «дорога / геодезична» (звивистість; для рівнинної
України очікується ≈ 1,2–1,4 — різке відхилення вказує на розриви графа). Збій — якщо легковим досяжно менше --min-auto.
Недосяжність автопоїздом не є збоєм: це властивість даних (обмеження для вантажних), її треба бачити, а не ховати."""
import argparse
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from server import geodesy  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--tiles', required=True)
    ap.add_argument('--places', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--kinds', default='city,town')
    ap.add_argument('--min-auto', type=float, default=0.98)
    a = ap.parse_args(argv)
    import valhalla
    actor = valhalla.Actor(valhalla.get_config(tile_extract=a.tiles, tile_dir='', verbose=False))
    ref = json.loads((ROOT / 'ops/geo/reference_routes.json').read_text(encoding='utf-8'))
    base, kinds = ref['from'], set(a.kinds.split(','))
    rows = [r for r in json.loads(Path(a.places).read_text(encoding='utf-8'))['places'] if r[1] in kinds]
    stats = {p: {'ok': 0, 'fail': []} for p in ('auto', 'truck')}
    ratio = []
    for name, kind, lat, lon, *_ in rows:
        geo = geodesy.inverse(base['lat'], base['lon'], lat, lon)
        req = {'locations': [{'lat': base['lat'], 'lon': base['lon']}, {'lat': lat, 'lon': lon}], 'units': 'kilometers'}
        for profile, extra in (('auto', {'costing': 'auto'}), ('truck', {'costing': 'truck', 'costing_options': {'truck': ref['truck']}})):
            try:
                km = actor.route({**req, **extra})['trip']['summary']['length']
                stats[profile]['ok'] += 1
                if profile == 'auto' and geo and geo > 20_000:
                    ratio.append(km * 1000 / geo)
            except Exception as e:  # noqa: BLE001 — недосяжність фіксується, а не ховається
                stats[profile]['fail'].append([name, kind, lat, lon, str(e)[:80]])
    n = len(rows)
    report = {'base': base['name'], 'kinds': sorted(kinds), 'places': n,
              **{f'{p}_share': round(s['ok'] / n, 4) if n else 0 for p, s in stats.items()},
              'detour_median': round(statistics.median(ratio), 3) if ratio else None,
              'detour_p95': round(sorted(ratio)[int(.95 * len(ratio))], 3) if ratio else None,
              'unreachable_auto': stats['auto']['fail'], 'unreachable_truck': stats['truck']['fail']}
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if not k.startswith('unreachable')} |
                     {'unreachable_auto': len(stats['auto']['fail']), 'unreachable_truck': len(stats['truck']['fail'])}, ensure_ascii=False))
    return 0 if n and stats['auto']['ok'] / n >= a.min_auto else 1


if __name__ == '__main__':
    sys.exit(main())

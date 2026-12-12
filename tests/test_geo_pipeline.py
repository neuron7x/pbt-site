"""Геозбірка: індекс поселень і маніфест — детерміновані й fail-closed (важка частина йде лише в geo-build.yml)."""
import hashlib
import json

from ops.geo import manifest as M
from ops.geo import places as P


def feat(name, kind, lon, lat, **extra):
    return json.dumps({'type': 'Feature', 'properties': {'name': name, 'place': kind, **extra},
                       'geometry': {'type': 'Point', 'coordinates': [lon, lat]}}, ensure_ascii=False)


def test_places_prefer_ukrainian_name_filter_kinds_and_sort_deterministically():
    lines = [feat('Poltava', 'city', 34.55141, 49.58826, **{'name:uk': 'Полтава', 'population': '279 593', 'katotth': 'UA53080370010073240'}),
             '\x1e' + feat('Яреськи', 'village', 33.9, 49.85), feat('', 'village', 1, 1), feat('Хутір', 'isolated_dwelling', 2, 2),
             feat('Абазівка', 'village', 34.4, 49.6), '']
    rows = P.rows(lines)
    assert rows == [['Полтава', 'city', 49.58826, 34.55141, 279593, 'UA53080370010073240'],
                    ['Абазівка', 'village', 49.6, 34.4, 0, ''], ['Яреськи', 'village', 49.85, 33.9, 0, '']]
    assert P.rows(reversed(lines)) == rows


def test_manifest_hashes_every_file_and_refuses_an_incomplete_set(tmp_path, capsys):
    args = ['--dir', str(tmp_path), '--osm-url', 'u', '--osm-sha256', 's', '--osm-timestamp', '2026-12-10T21:20:00Z',
            '--planetiler', 'p', '--valhalla', 'v', '--osmium', 'o', '--source-sha', 'c']
    (tmp_path / 'places.json').write_bytes(b'{}')
    assert M.main(args) == 1                                              # бракує тайлів, графа, перевірки маршрутів
    capsys.readouterr()
    for name in ('ukraine.pmtiles', 'valhalla_tiles.tar', 'route-check.json'):
        (tmp_path / name).write_bytes(name.encode())
    assert M.main(args) == 1                                              # без шарів обмежень і меж набір неповний
    capsys.readouterr()
    for name in ('restrictions.json', 'admin.json'):
        (tmp_path / name).write_bytes(name.encode())
    assert M.main(args) == 1                                              # без шару дорожніх ознак набір неповний
    assert "['roads.sqlite']" in capsys.readouterr().err
    (tmp_path / 'roads.sqlite').write_bytes(b'roads.sqlite')
    assert M.main(args) == 0
    m = json.loads(capsys.readouterr().out)
    assert m['files']['ukraine.pmtiles'] == {'bytes': 15, 'sha256': hashlib.sha256(b'ukraine.pmtiles').hexdigest()}
    assert m['osm']['timestamp'] == '2026-12-10T21:20:00Z' and set(m['files']) == {'places.json', 'ukraine.pmtiles', 'valhalla_tiles.tar', 'route-check.json', 'restrictions.json', 'admin.json', 'roads.sqlite'}
    (tmp_path / 'route-check.json').write_bytes(b'')
    assert M.main(args) == 1                                              # порожній файл — не дані

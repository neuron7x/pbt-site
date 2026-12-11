"""Власні шари даних (ops/geo/overlays.py): знаки обмежень і межі з OSM — розбір точний, сміття рахується, не вгадується."""
import json

import ops.geo.overlays as O


def test_restriction_values_are_parsed_exactly_and_garbage_is_counted_not_guessed():
    way = lambda props, coords: json.dumps({'type': 'Feature', 'properties': props, 'geometry': {'type': 'LineString', 'coordinates': coords}})
    node = lambda props, lon, lat: json.dumps({'type': 'Feature', 'properties': props, 'geometry': {'type': 'Point', 'coordinates': [lon, lat]}})
    lines = [way({'maxheight': '3.5', 'maxweight': '12 t', 'highway': 'primary'}, [[34.5, 49.5], [34.6, 49.6], [34.7, 49.7]]),
             node({'maxheight': '4,2 м'}, 34.551234567, 49.588765432), way({'maxaxleload': '8', 'maxwidth': '2.5 m'}, [[30, 50], [30.1, 50.1]]),
             way({'maxheight': 'default'}, [[1, 1], [2, 2]]), way({'maxheight': "12'6\""}, [[1, 1], [2, 2]]), way({'maxweight': '3500'}, [[1, 1], [2, 2]]),
             way({'hgv': 'no', 'highway': 'residential'}, [[31, 49], [31.2, 49.2], [31.4, 49.4]]), way({'hgv': 'no'}, [[1, 1], [2, 2]]),
             way({'maxheight': '3.5', 'highway': 'primary'}, [[34.5, 49.5], [34.6, 49.6], [34.7, 49.7]])]      # дубль — один рядок
    rows, skipped = O.restrictions(lines)
    assert rows == [('a', 8.0, 50.1, 30.1), ('h', 3.5, 49.6, 34.6), ('h', 4.2, 49.58877, 34.55123), ('t', 12.0, 49.6, 34.6),
                    ('w', 2.5, 50.1, 30.1), ('x', 0, 49.2, 31.2)]
    assert skipped == 3                                                         # default, фути, 3500 «тонн» — поза межами


def test_admin_polygons_keep_name_code_and_shape_within_the_simplification_tolerance():
    ring = [[34.0 + i * 0.001, 49.0 + (0.00001 if i % 2 else 0)] for i in range(200)] + [[34.2, 49.2], [34.0, 49.2], [34.0, 49.0]]
    f = lambda level, name, **p: json.dumps({'type': 'Feature', 'properties': {'boundary': 'administrative', 'admin_level': level, 'name': name, **p},
                                             'geometry': {'type': 'Polygon', 'coordinates': [ring]}}, ensure_ascii=False)
    levels = O.admin([f('7', 'Диканська селищна громада', katotth='UA53080050000012345'), f(4, 'Полтавська область'), f('8', 'зайвий рівень'),
                      json.dumps({'type': 'Feature', 'properties': {'boundary': 'national_park', 'admin_level': '4', 'name': 'x'}, 'geometry': {'type': 'Polygon', 'coordinates': [ring]}})])
    assert [r['name'] for r in levels['4']] == ['Полтавська область'] and levels['6'] == []
    h = levels['7'][0]
    assert h['katottg'] == 'UA53080050000012345' and h['bbox'] == [34.0, 49.0, 34.2, 49.2]
    out = h['polygons'][0][0]
    assert out[0] == out[-1] == [34.0, 49.0] and 4 <= len(out) <= 8          # зубці в 1 м зникли, кути лишились
    assert [34.2, 49.2] in out and [34.0, 49.2] in out

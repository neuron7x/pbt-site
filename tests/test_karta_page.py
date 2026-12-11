"""Сторінка /karta/ (docs/geo/SPEC.md, ітерація 1б): MapLibre під суворою CSP і Trusted Types, клік → поселення, дорога,
маршрут від бази двома профілями; прапорець з одного файла даних; пошук. Рушій і тайли — підставні (порожній PMTiles)."""
import json
import struct

import server.geo as geo
from test_geo_api import PLACES, Engine
from test_leads import srv  # noqa: F401

LINE = [(49.5883, 34.5514), (49.7, 35.0), (49.9935, 36.2304)]


def polyline6(points):
    out, prev = [], (0, 0)
    for lat, lon in points:
        cur = (round(lat * 1e6), round(lon * 1e6))
        for d in (cur[0] - prev[0], cur[1] - prev[1]):
            d = ~(d << 1) if d < 0 else d << 1
            while d >= 0x20:
                out.append(chr((0x20 | (d & 0x1f)) + 63)); d >>= 5
            out.append(chr(d + 63))
        prev = cur
    return ''.join(out)


def empty_pmtiles():
    """Валідний PMTiles v3 без жодного тайла: заголовок 127 байтів, порожній кореневий каталог, метадані {}."""
    root, meta = b'\x00', b'{}'
    e7 = lambda v: int(v * 1e7)   # noqa: E731
    head = b'PMTiles' + struct.pack('<B8Q3Q4B2B4iB2i', 3, 127, len(root), 127 + len(root), len(meta), 0, 0, 127 + len(root) + len(meta), 0,
                                    0, 0, 0, 1, 1, 1, 1, 0, 14, e7(22), e7(44), e7(40.5), e7(52.6), 5, e7(31.4), e7(48.9))
    assert len(head) == 127
    return head + root + meta


def open_map(browser, srv, tmp_path, engine_url, **ctx):
    d = tmp_path / 'geo'; d.mkdir()
    (d / 'places.json').write_text(json.dumps({'places': PLACES}, ensure_ascii=False), encoding='utf-8')
    (d / 'ukraine.pmtiles').write_bytes(empty_pmtiles())
    (d / 'manifest.json').write_text(json.dumps({'osm': {'timestamp': '2026-12-10T21:20:00Z', 'license': 'ODbL'}, 'tools': {},
                                                 'files': {'ukraine.pmtiles': {'sha256': 'cd' * 32}}}), encoding='utf-8')
    s = srv(GEO_DIR=d, GEO_ENGINE_URL=engine_url)
    c = browser.new_context(viewport={'width': 1280, 'height': 800}, **ctx)
    pg = c.new_page(); pg.errors = []
    pg.on('pageerror', lambda e: pg.errors.append(f'pageerror: {e}'))
    pg.on('console', lambda m: pg.errors.append(f'console: {m.text}') if m.type == 'error' else None)
    pg.on('response', lambda r: pg.errors.append(f'{r.status} {r.url}') if r.status >= 400 else None)
    pg.goto(s.base + '/karta/#9/49.6/34.9', wait_until='load')
    pg.wait_for_function("() => window.pbtMap && window.pbtMap.loaded()", timeout=60000)
    return c, pg


def test_map_runs_under_strict_csp_and_a_click_gives_place_road_and_both_routes(browser, srv, tmp_path):
    eng = Engine(shapes=(polyline6(LINE), polyline6(LINE[::2])))
    c, pg = open_map(browser, srv, tmp_path, eng.url)
    try:
        pg.wait_for_function("() => document.getElementById('ktData').textContent === 'Дані OSM станом на 10.12.2026'")   # дата даних — в інтерфейсі
        assert pg.evaluate("document.querySelectorAll('#ktMap canvas').length") == 1
        pg.locator('#ktMap canvas').click(position={'x': 300, 'y': 300})
        pg.wait_for_function("() => document.querySelector('#ktPanel .is-truck')")
        text = pg.locator('#ktPanel').inner_text()
        for part in ('М-03 · Харківське шосе', 'магістральна', 'тверде, рівне', 'міст', 'По прямій (WGS84)',
                     '145 км · 1 год 54 хв', '151,2 км · 2 год 32 хв'):
            assert part in text, (part, text)
        route = pg.evaluate("window.pbtMap.getSource('route').getData().then(d => d.features.map(f => [f.properties.profile, f.geometry.coordinates]))")
        assert route == [['auto', [[lon, lat] for lat, lon in LINE]], ['truck', [[lon, lat] for lat, lon in LINE[::2]]]]   # polyline6 → [lon, lat]
        sent = [req for action, req in eng.seen if action == 'route']
        assert [r['locations'][0] for r in sent] == [{'lat': 49.5883, 'lon': 34.5514}] * 2      # маршрут — від бази
        assert pg.evaluate("location.hash").startswith('#9/')                                     # посилання зберігає вигляд
        assert pg.errors == [], pg.errors                                                         # жодного порушення CSP/TT, жодного 4xx
    finally:
        c.close(); eng.close()


def test_flag_card_comes_from_the_data_file_and_search_flies_to_the_place(browser, srv, tmp_path):
    eng = Engine(shapes=(polyline6(LINE), polyline6(LINE)))
    c, pg = open_map(browser, srv, tmp_path, eng.url)
    try:
        pg.locator('.kt-flag').click()
        panel = pg.locator('#ktPanel')
        assert 'База ПЛЕЙНБУД · Полтава' in panel.inner_text() and 'Трали' in panel.inner_text()
        pg.wait_for_function("() => { const i = document.querySelector('#ktPanel img.kt-photo'); return i && i.complete && i.naturalWidth > 0; }")   # чекаємо завантаження, не вгадуємо час
        assert not [a for a, _ in eng.seen]                                                       # клік по прапорцю — не клік по карті
        pg.locator('#ktQ').fill('яресь')
        pg.locator('#ktHits button').first.click()
        pg.wait_for_function("() => document.querySelector('#ktPanel .kt-h').textContent === 'Яреськи' && document.querySelector('#ktPanel .is-truck')")
        pg.wait_for_function("() => Math.abs(window.pbtMap.getCenter().lat - 49.8567) < .01 && !window.pbtMap.isMoving()", timeout=60000)
        assert pg.errors == [], pg.errors
    finally:
        c.close(); eng.close()


def test_truck_unreachable_point_is_said_plainly_and_only_the_car_line_is_drawn(browser, srv, tmp_path):
    eng = Engine(shapes=(polyline6(LINE), polyline6(LINE)), truck_fail=True)
    c, pg = open_map(browser, srv, tmp_path, eng.url)
    try:
        pg.locator('#ktMap canvas').click(position={'x': 300, 'y': 300})
        pg.wait_for_function("() => document.querySelector('#ktPanel .is-truck')")
        text = pg.locator('#ktPanel').inner_text()
        assert geo.TRUCK['weight'] == 40.0                                   # текст панелі називає ті самі 40 т, що й фасад
        assert '145 км · 1 год 54 хв' in text and 'проїзду немає' in text and 'автопоїзд 40 т за даними карти не доїде' in text
        assert pg.evaluate("window.pbtMap.getSource('route').getData().then(d => d.features.map(f => f.properties.profile))") == ['auto']
        assert not [e for e in pg.errors if '/api/geo/route' not in e], pg.errors
    finally:
        c.close(); eng.close()


def test_without_engine_the_page_says_so_instead_of_inventing_a_distance(browser, srv, tmp_path):
    c, pg = open_map(browser, srv, tmp_path, 'http://127.0.0.1:9')
    try:
        pg.locator('#ktMap canvas').click(position={'x': 300, 'y': 300})
        pg.wait_for_function("() => document.querySelector('#ktPanel .kt-err')")
        text = pg.locator('#ktPanel').inner_text()
        assert 'Маршрути тимчасово недоступні' in text and 'км ·' not in text
    finally:
        c.close()


def test_main_page_links_to_the_map_from_the_geo_section(browser, srv, tmp_path):
    c, pg = open_map(browser, srv, tmp_path, 'http://127.0.0.1:9')
    try:
        pg.goto(pg.url.split('/karta/')[0] + '/', wait_until='load')
        link = pg.locator('#geo a.geo__tool')
        assert link.get_attribute('href') == 'karta/' and 'Робоча карта' in link.inner_text()
        box = link.bounding_box()
        assert box['height'] >= 24                                              # ціль дотику не менша за 24 px (WCAG 2.2, 2.5.8)
        link.click()
        pg.wait_for_function("() => location.pathname === '/karta/' && window.pbtMap && window.pbtMap.loaded()", timeout=60000)
    finally:
        c.close()

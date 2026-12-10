"""«Де працюємо» (09.12.2026, власник: довести до системного рівня якості).

Умови спростування: (1) список областей не впорядковано за дорожньою відстанню від бази; (2) тап у центр області на
карті нічого не обирає (лінія маршруту перехоплює дотик); (3) вибрана область не відрізняється на карті від сусідніх;
(4) результат вибору з'являється не під обраним рядком (на телефоні — поза екраном); (5) тап по області поза зоною
виїзду мовчить; (6) мітка призначення не каже «місто · км» з даних маршрутів.
"""
import math
import re

import pytest

READY = '#geoMap svg[data-ready="1"]'


def _open(page_factory, w=414, h=896, mobile=True):
    pg = page_factory(w, h, mobile=mobile, reduced=True)
    pg.evaluate("document.getElementById('geo').scrollIntoView({behavior:'instant'})")
    pg.locator(READY).wait_for(state='attached')
    return pg


def test_regions_are_listed_by_road_distance_from_the_base(page_factory):
    pg = _open(page_factory)
    got = pg.evaluate("""(() => { const R = PBT.routes.to; return [...document.querySelectorAll('.geo__pick')].map(b => [b.dataset.ua, R[b.dataset.ua] ? R[b.dataset.ua].km : null]) })()""")
    assert got[0] == ['Полтавська', None], got                                  # база — першою
    kms = [k for _, k in got[1:]]
    assert None not in kms and kms == sorted(kms), got                          # далі — від найближчої


@pytest.mark.parametrize('w,h,mobile', [(1440, 900, False), (414, 896, True)])
def test_tap_in_the_middle_of_a_region_selects_it(page_factory, w, h, mobile):
    pg = _open(page_factory, w, h, mobile)
    ua = 'Житомирська'
    pt = pg.evaluate(f"""(() => {{ const r = document.querySelector('.route[data-ua="{ua}"]'), L = r.getTotalLength(), p = r.getPointAtLength(L), m = r.getScreenCTM();
        return [p.x * m.a + p.y * m.c + m.e, p.x * m.b + p.y * m.d + m.f] }})()""")              # кінець лінії = центр області
    pg.mouse.click(pt[0], pt[1])
    pg.wait_for_timeout(200)
    assert pg.locator(f'.geo__pick[data-ua="{ua}"]').get_attribute('aria-pressed') == 'true'


def test_selected_region_stands_out_on_the_map_and_is_labelled(page_factory):
    pg = _open(page_factory, 1440, 900, False)
    pg.locator('.geo__pick[data-ua="Харківська"]').click()
    got = pg.evaluate("""(() => { const s = p => getComputedStyle(p); const sel = document.querySelector('.obl.is-sel[data-ua="Харківська"]');
        const other = document.querySelector('.obl.served[data-ua="Дніпропетровська"]'); const t = document.querySelector('#geoMap .dest text');
        return {self: [s(sel).fill, s(sel).stroke, parseFloat(s(sel).strokeWidth)], other: [s(other).fill, s(other).stroke], label: t && t.textContent,
                top: sel.nextElementSibling && sel.nextElementSibling.classList.contains('routes')} })()""")
    assert got['self'][0] != got['other'][0] and got['self'][1] == 'rgb(255, 255, 255)' and got['self'][2] >= 2, got
    assert got['top'], got                                                      # поверх сусідів — обведення не перекрите
    assert got['label'] == 'Харків · 145 км', got


def test_result_opens_under_the_picked_row_and_stays_on_screen(page_factory):
    pg = _open(page_factory)
    pg.locator('.geo__pick[data-ua="Житомирська"]').scroll_into_view_if_needed()
    pg.locator('.geo__pick[data-ua="Житомирська"]').click()
    pg.wait_for_timeout(300)
    got = pg.evaluate("""(() => { const i = document.getElementById('geoInfo'), li = i.parentElement, b = i.getBoundingClientRect();
        return {inRow: li.tagName === 'LI' && !!li.querySelector('.geo__pick[data-ua="Житомирська"]'), top: b.top, vh: innerHeight, sel: li.classList.contains('is-sel')} })()""")
    assert got['inRow'] and got['sel'], got
    assert got['top'] < got['vh'], got                                          # видно одразу під рядком


def test_region_outside_the_service_area_answers_instead_of_silence(page_factory):
    pg = _open(page_factory, 1440, 900, False)
    pg.evaluate("document.querySelector('#geoMap .obl[data-name=\"Odessa Oblast\"]').dispatchEvent(new MouseEvent('click', {bubbles: true}))")
    info = pg.locator('#geoInfo')
    assert info.is_visible() and 'Одеська область' in info.text_content() and 'Поза основною зоною' in info.text_content()
    assert pg.locator('.geo__pick[aria-pressed="true"]').count() == 0 and pg.locator('#geoMap .dest').count() == 0
    info.locator('.geo__calc').click()
    assert pg.locator('#cPlace').input_value() == 'Одеська область'


def _oklch(hexc):
    rgb = [int(hexc[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    l, m, s = ((0.4122214708 * lin[0] + 0.5363325363 * lin[1] + 0.0514459929 * lin[2]) ** (1 / 3),
               (0.2119034982 * lin[0] + 0.6806995451 * lin[1] + 0.1073969566 * lin[2]) ** (1 / 3),
               (0.0883024619 * lin[0] + 0.2817188376 * lin[1] + 0.6299787005 * lin[2]) ** (1 / 3))
    L = 0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s
    a, b = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s, 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def test_distance_bands_colour_map_list_and_legend_consistently(page_factory):
    """Власник 10.12.2026: «кольори різні, не тільки синій; карта професійніша; вкладки естетичніші, кольори
    асоціативно й логічно вписані». Колір = пояс дорожньої відстані від бази (до 200 / 200–250 / 250–350 / понад 350 км):
    послідовна шкала OKLCH — світлість спадає з відстанню, тон зсувається 178° → 260° (аквамарин → бірюза → блакить →
    синій); база — найсвітліша. Той самий колір у області на карті, у рядку списку й у легенді; золото — ні.
    Того ж дня ввечері: «фіолетовий взагалі ні» — тон жодного поясу не виходить за синій (≤ 262°)."""
    pg = _open(page_factory, 1440, 900, False)
    got = pg.evaluate("""(() => { const v = e => getComputedStyle(e).getPropertyValue('--band').trim(), g = document.querySelector('.geo');
        return {reg: [...document.querySelectorAll('#geoMap .obl.served[data-band]')].map(p => [p.dataset.ua, p.dataset.band, v(p)]),
                rows: [...document.querySelectorAll('#geoList li')].map(li => [li.querySelector('.geo__pick').dataset.ua, li.dataset.band, v(li)]),
                leg: [...document.querySelectorAll('.geo__legend li')].map(li => [li.dataset.band, v(li)]),
                bands: ['--d0', '--d1', '--d2', '--d3', '--d4'].map(k => getComputedStyle(g).getPropertyValue(k).trim().toUpperCase()),
                km: PBT.routes.to} })()""")
    band = lambda ua: '0' if ua == 'Полтавська' else str(1 + sum(got['km'][ua]['km'] > x for x in (200, 250, 350)))
    assert [b for _, b, _ in got['rows']] == [band(ua) for ua, _, _ in got['rows']], got['rows']
    rows = {ua: c for ua, _, c in got['rows']}
    assert len(got['reg']) >= 9 and all(rows[ua] == c for ua, _, c in got['reg']), (got['reg'], rows)
    assert [b for b, _ in got['leg']] == ['0', '1', '2', '3', '4'] and [c.upper() for _, c in got['leg']] == got['bands'], got['leg']
    lch = [_oklch(c) for c in got['bands']]
    assert lch[0][0] > max(x[0] for x in lch[1:]), lch                       # база — найсвітліша
    assert all(lch[i][0] > lch[i + 1][0] + .04 for i in range(1, 4)), lch     # далі — темніше
    hues = [x[2] for x in lch[1:]]
    assert all(hues[i + 1] - hues[i] >= 25 for i in range(3)), hues           # пояси розрізняються тоном, не лише світлістю
    assert not any(c > .1 and 70 <= h <= 105 for _, c, h in lch), lch         # золото логотипа — не для карти
    assert max(hues) <= 262, hues                                             # без фіолетового (власник 10.12)


def test_kilometres_are_one_ice_blue_that_reads_at_aaa_on_every_row(page_factory):
    """Власник 10.12: «цифри кілометражу — колір, що асоціюється з сайтом як одне середовище й чітко читається».
    Кілометраж — один крижано-блакитний тон сайту (не колір поясу: пояс кодують смуга рядка, карта й легенда — колір не
    єдиний носій ознаки, WCAG 1.4.1), контраст із тлом рядка ≥ 7:1 (AAA) на кожному рядку; у вибраному — білий."""
    pg = _open(page_factory, 1440, 900, False)
    got = pg.evaluate("""(() => [...document.querySelectorAll('#geoList li:not(.home)')].map(li => ({
        km: getComputedStyle(li.querySelector('.geo__pick em')).color, bg: getComputedStyle(li).backgroundImage,
        stripe: getComputedStyle(li).boxShadow})))()""")
    assert len(got) >= 8, got
    rgb = lambda s: [tuple(int(v) for v in m) for m in re.findall(r'rgba?\((\d+), (\d+), (\d+)', s)]
    lum = lambda c: sum(w * ((v / 255) / 12.92 if v / 255 <= .04045 else ((v / 255 + .055) / 1.055) ** 2.4) for w, v in zip((.2126, .7152, .0722), c))
    ratio = lambda a, b: (max(lum(a), lum(b)) + .05) / (min(lum(a), lum(b)) + .05)
    assert len({r['km'] for r in got}) == 1, {r['km'] for r in got}              # один тон для всіх поясів
    km = rgb(got[0]['km'])[0]
    L, C, h = _oklch('#%02X%02X%02X' % km)
    assert 215 <= h <= 262 and C >= .03, (km, L, C, h)                           # блакитний сайту, не фіолетовий
    for r in got:
        stops = rgb(r['bg'])
        assert stops and min(ratio(km, s) for s in stops) >= 7, r                # AAA на кожній зупинці тла рядка
        assert rgb(r['stripe']), r                                               # пояс і далі видно смугою

"""Якість кольору (10.12.2026, «слабка якість кольорів»): глибина без зміни палітри замовника.

Умови спростування: (1) фон будь-якої секції зник (недійсний градієнт — background-image: none); (2) кількість шарів
фону секції не збігається з кількістю розмірів — тоді базовий градієнт тайлиться клітинкою 72 px («плед»);
(3) тло секції не є переходом темне → світліше синє, сусідні секції стикуються різними тонами (шов) або світлий
кант шильда губиться на найсвітлішій зупинці;
(4) світіння краю секції росте з її висотою (на телефоні високий каталог заливався синім) — розмір не фіксований.
"""
import re

import pytest

PROBE = """() => [...document.querySelectorAll('main > :is(.on-light,.on-deep)')].map(s => {
  const c = getComputedStyle(s), img = c.backgroundImage;
  const layers = img === 'none' ? 0 : img.replace(/\\([^()]*(\\([^()]*\\)[^()]*)*\\)/g, '()').split(',').length;
  const sizes = c.backgroundSize.split(',').map(v => v.trim());
  // розмір останнього (базового) шару за правилом повтору списку: залежно від версії Chromium computed-список або
  // оголошений, або вже підігнаний під кількість шарів (1200 vs 1255); індекс (layers − 1) mod n однаковий для обох
  return {id: s.id, img, layers, sizes, last: layers ? sizes[(layers - 1) % sizes.length] : null};
})"""


def lum(rgb):
    lin = [(v / 255) / 12.92 if v / 255 <= .04045 else ((v / 255 + .055) / 1.055) ** 2.4 for v in rgb]
    return .2126 * lin[0] + .7152 * lin[1] + .0722 * lin[2]


@pytest.mark.parametrize('width,height,mobile', [(1440, 900, False), (390, 844, True)])
def test_section_backgrounds_are_valid_untiled_and_edge_glow_is_fixed_size(page_factory, width, height, mobile):
    page = page_factory(width, height, mobile=mobile, reduced=True)
    secs = page.evaluate(PROBE)
    assert len(secs) >= 6, secs
    for s in secs:
        assert s['layers'] >= 4, s['id']                                   # (1) градієнти дійсні
        assert len(s['sizes']) == s['layers'], (s['id'], s['sizes'])       # (2) кожен шар має свій розмір
        assert s['last'] == '100% 100%', (s['id'], s['sizes'])             # базове тло не тайлиться
        assert re.search(r'radial-gradient\(14% 560px at (-1|101)% 38%', s['img']), s['id']   # (4) фіксований масштаб
    # контроль: третій шар аврори зсуває розміри — перевірка мусить це побачити
    page.evaluate("document.getElementById('tekhnika').style.setProperty('--a-aurora', "
                  "'radial-gradient(red,blue),radial-gradient(red,blue),radial-gradient(red,blue)')")
    bad = next(s for s in page.evaluate(PROBE) if s['id'] == 'tekhnika')
    assert bad['last'] != '100% 100%', bad['sizes']


def test_section_floor_is_a_dark_to_light_blue_transition_and_cards_stay_outlined(page_factory):
    """Слово власника 10.12: тло — перехід від темного до світлішого синього, багатотоновий; відео й кадри не фарбуються (це стереже test_reference_palette, умова 4).
    Зупинки базового градієнта монотонно світлішають, тон рухається в синьому секторі (індиго → лазур), а на
    найсвітлішій білий текст тримає ≥ 7:1 і другорядний #C6CEE8 ≥ 4,5:1. Світлий кант шильда світліший за будь-яку
    зупинку тла — контур картки читається на всьому переході."""
    page = page_factory(reduced=True)
    got = page.evaluate("""() => ({
      floor: getComputedStyle(document.getElementById('tekhnika')).getPropertyValue('--a-night'),
      rim: getComputedStyle(document.querySelector('#tekhnika .unit')).getPropertyValue('--fr-a').trim()})""")
    hexes = lambda s: [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in re.findall(r'#([0-9A-Fa-f]{6})', s)]
    floor, rim = hexes(got['floor']), hexes(got['rim'])
    assert len(floor) >= 4 and len(rim) == 1, got
    ls = [lum(c) for c in floor]
    assert ls == sorted(ls) and ls[-1] / ls[0] > 8, ls                   # темне → світле, справжній перехід
    contrast = lambda a, b: (max(lum(a), lum(b)) + .05) / (min(lum(a), lum(b)) + .05)
    assert contrast((255, 255, 255), floor[-1]) >= 7 and contrast((198, 206, 232), floor[-1]) >= 4.5, floor[-1]
    assert lum(rim[0]) > max(ls), got
    # хвиля без швів: сусідні секції йдуть у протилежних напрямках (172° ↔ 352°), тож світле сходиться зі світлим
    seq = page.evaluate("""() => [...document.querySelectorAll('main > section')].map(s => s.matches('.on-light,.on-deep') ?
      (getComputedStyle(s).getPropertyValue('--a-night').match(/(\\d+)deg/) || [])[1] : null)""")
    pairs = [(a, b) for a, b in zip(seq, seq[1:]) if a and b]
    assert len(pairs) >= 4 and all({a, b} == {'172', '352'} for a, b in pairs), seq

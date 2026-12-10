"""Якість кольору (10.12.2026, «слабка якість кольорів»): глибина без зміни палітри замовника.

Умови спростування: (1) фон будь-якої секції зник (недійсний градієнт — background-image: none); (2) кількість шарів
фону секції не збігається з кількістю розмірів — тоді базовий градієнт тайлиться клітинкою 72 px («плед»);
(3) шильд техніки темніший за тло секції під ним (картка має підніматися над тлом світлом, а не провалюватися);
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


def test_machine_card_rises_above_the_section_floor(page_factory):
    page = page_factory(reduced=True)
    page.locator('#tekhnika .unit').first.scroll_into_view_if_needed()
    got = page.evaluate("""() => {
      const card = getComputedStyle(document.querySelector('#tekhnika .unit'), '::before').backgroundImage;
      const floor = getComputedStyle(document.getElementById('tekhnika')).getPropertyValue('--a-night');
      return {card, floor};
    }""")
    rgb = lambda s: [tuple(int(v) for v in m) for m in re.findall(r'rgb\((\d+), (\d+), (\d+)\)', s)]
    hexes = lambda s: [tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)) for h in re.findall(r'#([0-9A-Fa-f]{6})', s)]
    card, floor = rgb(got['card']), hexes(got['floor'])
    assert len(card) >= 3 and len(floor) >= 3, got
    assert min(lum(c) for c in card) > max(lum(f) for f in floor), got   # (3) найтемніше картки світліше за найсвітліше тло

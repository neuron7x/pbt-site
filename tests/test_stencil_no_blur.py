"""Трафаретні заголовки без розмитих тіней (10.12.2026, скріншот власника «те що не подобається»).

Механізм дефекту: заголовки секцій, героя й кіносцени мають маску-трафарет (повторювана по рядку смуга з прорізом).
Маска обрізає все, що лежить поза рамкою елемента, тож розмите світіння (text-shadow з blur > 0 або filter:
drop-shadow на нащадку) перетворюється на прямокутник із жорсткими краями та горизонтальні смуги через текст.

Контурний текст (прозора заливка + обведення) не має жодної text-shadow: тінь гліфа малюється під прозорою
заливкою, затемнює літеру зсередини, а проріз трафарету прорізає це затемнення світлою смугою.

Умови спростування: (1) на заголовку з маскою чи будь-якому його нащадку є text-shadow з радіусом розмиття > 0 або
filter, відмінний від none; (2) контурний текст має text-shadow; (3) перевірка не помічає підкинутого світіння (контроль).
"""
import re

import pytest

PROBE = """() => [...document.querySelectorAll('#heroTitle, .sec-head h2, #cineTitle')]
  .flatMap(h => [h, ...h.querySelectorAll('*')].map(e => {
    const c = getComputedStyle(e); return {q: (e.id || e.className || e.tagName) + '', ts: c.textShadow, f: c.filter};
  }))"""


def blurred(row):
    radii = [int(m) for m in re.findall(r'-?\d+px -?\d+px (\d+)px', row['ts'])]
    return any(r > 0 for r in radii) or row['f'] != 'none'


@pytest.mark.parametrize('width,height,mobile', [(1440, 900, False), (390, 844, True)])
def test_display_headings_carry_no_blurred_glow(page_factory, width, height, mobile):
    """§К13: маску-проріз прибрано, але суцільний заголовок поверх відео так само не має розмитого світіння —
    воно мутить край літер. Умови спростування: (1) text-shadow з розмиттям > 0 або filter на заголовку чи нащадку;
    (2) перевірка не помічає підкинутого світіння (контроль)."""
    page = page_factory(width, height, mobile=mobile, reduced=True)
    rows = page.evaluate(PROBE)
    assert len(rows) >= 8, rows
    assert not [r for r in rows if blurred(r)], [r for r in rows if blurred(r)]   # (1)
    page.evaluate("document.querySelector('.sec-head h2 span').style.filter = 'drop-shadow(0 0 12px rgb(40, 120, 255))'")
    assert [r for r in page.evaluate(PROBE) if blurred(r)]                 # (2) контроль

"""09.12.2026 власник: «тих клітинок щоб не було». Фон сайту — суцільний нічний синій без сітки.

Перевіряє обчислені стилі справжньої сторінки: жоден елемент не має видимого шару-лінії
`<колір> 1px, transparent 1px` (сітка, повтор фону). Прозорі шари-заповнювачі дозволені.
"""
import re
from conftest import inject_css

GRID = re.compile(r'(rgba?\([^)]*\)) 1px, (?:transparent|rgba\(0, 0, 0, 0\)) 1px')

SCAN = r"""() => [...document.querySelectorAll('*')].flatMap(e => {
  const bi = getComputedStyle(e).backgroundImage;
  return bi && bi !== 'none' && bi.includes(' 1px') ? [[(e.id || String(e.className)).slice(0, 48), bi]] : [];
})"""


def _visible(color):
    if color.startswith('rgb('):
        return True
    return float(color.rstrip(')').rsplit(',', 1)[1]) > 0


def test_no_visible_grid_cells_anywhere_on_the_page(browser, server):
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    page = ctx.new_page()
    try:
        page.goto(server['base'], wait_until='networkidle')
        found = [(who, m.group(1)) for who, bi in page.evaluate(SCAN)
                 for m in GRID.finditer(bi) if _visible(m.group(1))]
        assert not found, found[:6]
    finally:
        ctx.close()


def test_scanner_sees_a_grid_when_one_is_injected(browser, server):
    """Контроль самого сторожа: впорскнута сітка мусить бути знайдена (інакше зелений нічого не доводить)."""
    ctx = browser.new_context(viewport={'width': 1440, 'height': 900}, reduced_motion='reduce')
    page = ctx.new_page()
    try:
        page.goto(server['base'], wait_until='networkidle')
        inject_css(page, 'main{background-image:linear-gradient(rgba(31,98,214,.07) 1px,transparent 1px)}')
        found = [m.group(1) for _, bi in page.evaluate(SCAN) for m in GRID.finditer(bi) if _visible(m.group(1))]
        assert found
    finally:
        ctx.close()

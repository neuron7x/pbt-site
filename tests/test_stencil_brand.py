"""09.12.2026 «Трафарет»: мова сайту виведена з конструкції словесного знака (tools/logo.py).

Сторож тримає три властивості: заголовки — Tektur 900 з трафаретним прорізом на 40 % висоти великої літери
(як SLOT_Y у знаку); лінії через перший екран немає; кути карток і кнопок зрізані 45°.
"""
import ast
import re
from pathlib import Path
from types import SimpleNamespace


def _constants(path, names):
    """Константи конструкції знака з tools/logo.py без імпорту: генератор тягне cairosvg/ffmpeg, яких у CI немає."""
    env = {}
    for node in ast.parse(path.read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and {t.id for t in ast.walk(node.targets[0]) if isinstance(t, ast.Name)} & names:
            exec(compile(ast.Module([node], []), str(path), 'exec'), {}, env)
    return SimpleNamespace(**env)


logo = _constants(Path(__file__).resolve().parent.parent / 'tools' / 'logo.py', {'CAP', 'SLOT_Y'})

CENTER_EM = .8 - .4 * .7          # Tektur: базова лінія .8em у рядку .9em, проріз на 40 % від cap 700/1000


def test_slot_in_css_matches_the_logo_construction():
    assert logo.SLOT_Y == .40 * logo.CAP
    assert abs(CENTER_EM - .52) < 1e-9
    # межі прорізу в site.css виведені з тієї ж конструкції: рядок .9em, товщина .04em, центр CENTER_EM
    css = (Path(__file__).resolve().parent.parent / 'web' / 'css' / 'site.css').read_text(encoding='utf-8')
    lh, slot = .9, .04
    for name, edge in (('--st-cut-a', CENTER_EM - slot / 2), ('--st-cut-b', CENTER_EM + slot / 2)):
        m = re.search(name + r':([\d.]+)%', css)
        assert m and abs(float(m[1]) - edge / lh * 100) < .01, (name, m and m[1])
    assert re.search(r'--st-lh:' + str(lh) .lstrip('0') + r'\b', css)


def test_headings_carry_the_stencil_slot_and_the_wordmark_face(page_factory):
    page = page_factory(reduced=True)
    h2 = page.evaluate("""(() => { const s = getComputedStyle(document.querySelector('#roboty h2'));
        return [s.fontFamily, s.fontWeight, s.textTransform, s.maskImage || s.webkitMaskImage] })()""")
    assert h2[0].startswith('Tektur') and h2[1] == '900' and h2[2] == 'uppercase', h2
    assert 'rgba(0, 0, 0, 0) 55.56%' in h2[3] and 'rgba(0, 0, 0, 0) 60%' in h2[3], h2[3]


def test_no_laser_line_across_the_hero(page_factory):
    """09.12.2026 власник: «що це за лінія» — лінії через перший екран немає."""
    page = page_factory(reduced=True)
    assert page.evaluate("document.querySelector('.st-laser, #stLaser') === null")


def test_cards_and_buttons_are_chamfered_not_rounded(page_factory):
    page = page_factory(reduced=True)
    shapes = page.evaluate("""[...document.querySelectorAll('.btn, .job')].map(e => {
        const s = getComputedStyle(e); return [s.clipPath.startsWith('polygon('), parseFloat(s.borderTopLeftRadius)] })""")
    assert shapes and all(poly and radius == 0 for poly, radius in shapes), shapes[:4]

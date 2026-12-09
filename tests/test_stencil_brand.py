"""09.12.2026 «Трафарет»: мова сайту виведена з конструкції словесного знака (tools/logo.py).

Сторож тримає три властивості: заголовки — Tektur 900 з трафаретним прорізом на 40 % висоти великої літери
(як SLOT_Y у знаку); лазер першого екрана стоїть рівно в прорізі першого рядка; кути карток і кнопок зрізані 45°.
"""
import tools.logo as logo

CENTER_EM = .8 - .4 * .7          # Tektur: базова лінія .8em у рядку .9em, проріз на 40 % від cap 700/1000


def test_slot_in_css_matches_the_logo_construction():
    assert logo.SLOT_Y == .40 * logo.CAP
    assert abs(CENTER_EM - .52) < 1e-9


def test_headings_carry_the_stencil_slot_and_the_wordmark_face(page_factory):
    page = page_factory(reduced=True)
    h2 = page.evaluate("""(() => { const s = getComputedStyle(document.querySelector('#roboty h2'));
        return [s.fontFamily, s.fontWeight, s.textTransform, s.maskImage || s.webkitMaskImage] })()""")
    assert h2[0].startswith('Tektur') and h2[1] == '900' and h2[2] == 'uppercase', h2
    assert 'rgba(0, 0, 0, 0) 55.56%' in h2[3] and 'rgba(0, 0, 0, 0) 60%' in h2[3], h2[3]


def test_laser_sits_in_the_slot_of_the_first_hero_line(page_factory):
    page = page_factory(reduced=True)
    got = page.evaluate("""(() => {
        const l = document.getElementById('stLaser'), h = document.getElementById('heroTitle');
        const lr = l.getBoundingClientRect(), hr = h.getBoundingClientRect(), fs = parseFloat(getComputedStyle(h).fontSize);
        return [l.getAttribute('aria-hidden'), (lr.top + lr.height / 2 - hr.top) / fs, lr.width >= innerWidth] })()""")
    assert got[0] == 'true' and got[2], got
    assert abs(got[1] - CENTER_EM) < .02, got


def test_cards_and_buttons_are_chamfered_not_rounded(page_factory):
    page = page_factory(reduced=True)
    shapes = page.evaluate("""[...document.querySelectorAll('.btn, .job')].map(e => {
        const s = getComputedStyle(e); return [s.clipPath.startsWith('polygon('), parseFloat(s.borderTopLeftRadius)] })""")
    assert shapes and all(poly and radius == 0 for poly, radius in shapes), shapes[:4]

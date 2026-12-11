"""11.12.2026 власник: «розрізи в тексті — булшит; кнопки — лажа; щоб викликало повагу й довіру» (§К13, site.css).

Сторож тримає мову, що змінила «Трафарет» 09.12: заголовки суцільні (Onest 800, без маски-прорізу й без порожнистого
контуру — друга частина просто акцентним кольором); кнопки — дві висоти (52 / 44 px), одна форма (заокруглення,
без зрізу 45°), один шрифт, стрілка після тексту; рамка фокусу не обрізана; картки заокруглені; підпис-марка внизу
справді велика (правило «.foot p» роками стискало її до 13 px). Лінії через перший екран немає.
"""


def test_headings_are_solid_one_face_without_slot_or_outline(page_factory):
    page = page_factory(reduced=True)
    rows = page.evaluate("""[...document.querySelectorAll('#heroTitle, .sec-head h2, #cineTitle')].flatMap(h => [h, ...h.querySelectorAll('span, .w')]).map(e => {
        const s = getComputedStyle(e); return [e.id || e.className || e.tagName, s.fontFamily.split(',')[0], s.fontWeight, s.maskImage || s.webkitMaskImage || 'none',
        parseFloat(s.webkitTextStrokeWidth) || 0, s.webkitTextFillColor] })""")
    assert len(rows) >= 10, rows
    for name, face, weight, mask, stroke, fill in rows:
        assert face.strip('"').strip("'") == 'Onest' and weight == '800', (name, face, weight)
        assert mask == 'none' and stroke == 0 and fill != 'rgba(0, 0, 0, 0)', (name, mask, stroke, fill)


def test_no_laser_line_across_the_hero(page_factory):
    """09.12.2026 власник: «що це за лінія» — лінії через перший екран немає."""
    page = page_factory(reduced=True)
    assert page.evaluate("document.querySelector('.st-laser, #stLaser') === null")


def test_buttons_speak_one_language_two_heights_one_shape_one_face(page_factory):
    page = page_factory(1440, 900, reduced=True)
    rows = page.evaluate("""[...document.querySelectorAll('.btn, .chip, .job__go, .unit__pass')].filter(e => e.getBoundingClientRect().width > 0).map(e => {
        const s = getComputedStyle(e); return [e.className, Math.round(e.getBoundingClientRect().height), parseFloat(s.borderTopLeftRadius), s.clipPath,
        s.fontFamily.split(',')[0].replace(/"/g, ''), s.fontWeight, s.textTransform] })""")
    assert len(rows) >= 8, rows
    assert {h for _, h, *_ in rows} <= {44, 52}, sorted({(c, h) for c, h, *_ in rows})
    for cls, _, radius, clip, face, weight, case in rows:
        assert radius >= 10 and clip == 'none', (cls, radius, clip)
        assert face == 'Onest' and weight == '600' and case == 'none', (cls, face, weight, case)
    order = page.evaluate("getComputedStyle(document.querySelector('#hero .btn'), '::before').order")
    assert order == '2'                                                   # стрілка після тексту, як на малих кнопках


def test_keyboard_focus_ring_is_not_clipped(page_factory):
    page = page_factory(1440, 900, reduced=True)
    page.focus('#hero .btn')
    s = page.evaluate("(() => { const s = getComputedStyle(document.querySelector('#hero .btn')); return [s.clipPath, s.outlineStyle, s.outlineWidth] })()")
    assert s == ['none', 'solid', '3px'], s


def test_cards_are_rounded_not_chamfered(page_factory):
    page = page_factory(reduced=True)
    shapes = page.evaluate("""[...document.querySelectorAll('.job, .unit, .tile')].slice(0, 12).map(e => {
        const s = getComputedStyle(e); return [s.clipPath, parseFloat(s.borderTopLeftRadius)] })""")
    assert shapes and all(clip == 'none' and radius >= 12 for clip, radius in shapes), shapes[:4]


def test_footer_wordmark_is_large_and_fits(page_factory):
    page = page_factory(1440, 900, reduced=True)
    got = page.evaluate("(() => { const m = document.querySelector('.foot__mark'); return [parseFloat(getComputedStyle(m).fontSize), m.scrollWidth <= m.clientWidth + 1] })()")
    assert got[0] > 120 and got[1], got

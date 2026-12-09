"""«Де працюємо» (09.12.2026, власник: довести до системного рівня якості).

Умови спростування: (1) список областей не впорядковано за дорожньою відстанню від бази; (2) тап у центр області на
карті нічого не обирає (лінія маршруту перехоплює дотик); (3) вибрана область не відрізняється на карті від сусідніх;
(4) результат вибору з'являється не під обраним рядком (на телефоні — поза екраном); (5) тап по області поза зоною
виїзду мовчить; (6) мітка призначення не каже «місто · км» з даних маршрутів.
"""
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

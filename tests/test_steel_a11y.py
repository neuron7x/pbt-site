"""«Сталь і золото»: вади, які пройшли повний гейт і знайшла лише незалежна рецензія (dfdd532).

На CSS до виправлення (bf9a335) червоніють 7 із 15 випадків — по кожному класу вади: натиснута кнопка руху 1,37:1,
фокус «Заявки» 1,6:1 (обидві теми), підпис глибиноміра 2,53:1 на світлих секціях, заповнювач «S .» у CSS.
Оракул контрасту й випадки, що були справні до виправлення (темні секції, панель на телефоні), лишаються зеленими.
"""
import io
import pathlib
import re

import pytest
from conftest import use_theme, inject_css

CSS = pathlib.Path(__file__).resolve().parents[1] / 'web' / 'css' / 'site.css'


def _wake_dormant_crane(pg):
    """Рішення власника 02.12.2026: кран-глибиномір у «Сталі» приховано (display:none), код і генератор лишаються.
    Поведінку сплячого крана перевіряємо, повернувши йому лише display (решта CSS і JS — бойові): повернення крана
    рішенням власника не має зламатися непомітно. Те, що відвідувач крана не бачить, доводить
    test_crane_is_hidden_in_steel_and_takes_no_taps."""
    assert pg.evaluate("getComputedStyle(document.getElementById('gauge')).display") == 'none'
    inject_css(pg, ':root #gauge.gauge{display:block!important}')
    pg.evaluate("window.dispatchEvent(new Event('resize'))")
    pg.wait_for_timeout(200)


def _rgb(value):
    return tuple(int(v) for v in re.findall(r'\d+', value)[:3])


def _lum(rgb):
    v = [c / 255 for c in rgb]
    v = [c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def _ratio(a, b):
    lo, hi = sorted((_lum(a), _lum(b)))
    return (hi + .05) / (lo + .05)


def test_oracle_matches_known_pairs():
    assert round(_ratio((6, 43, 92), (11, 16, 23)), 2) == 1.37
    assert round(_ratio((255, 255, 255), (253, 197, 1)), 1) == 1.6
    assert _ratio((11, 16, 23), (253, 197, 1)) > 11


def test_layer_has_no_unsubstituted_placeholder():
    """Шар генерується з «S» → селектор теми; пропущене «S .x» — мертве правило без помилки."""
    tail = CSS.read_text(encoding='utf-8').split('«СТАЛЬ І ЗОЛОТО»', 1)[1]
    assert not re.search(r'(^|[\s,{}(])S \.', tail, re.M)


@pytest.mark.parametrize('theme', ['sky', 'precision'])
@pytest.mark.parametrize('w,h,mobile', [(1366, 768, False), (390, 844, True)])
def test_pressed_motion_toggle_stays_readable(page_factory, theme, w, h, mobile):
    pg = page_factory(w, h, mobile=mobile)
    use_theme(pg, theme)
    pg.locator('#motionToggle').click()
    s = pg.evaluate("""() => { const t = document.getElementById('motionToggle'), c = getComputedStyle(t);
        return {pressed: t.getAttribute('aria-pressed'), bg: c.backgroundColor, fg: c.color} }""")
    assert s['pressed'] == 'true', s
    assert 'rgba' not in s['bg'], s                                        # непрозорий фон — інакше пара не визначена
    assert _ratio(_rgb(s['fg']), _rgb(s['bg'])) >= 4.5, s


@pytest.mark.parametrize('theme', ['sky', 'precision'])
@pytest.mark.parametrize('sel', ['.dock__call', '.dock__go'])
def test_dock_focus_ring_contrasts_with_its_own_fill(page_factory, theme, sel):
    """Обвідка всередині кнопки (offset < 0) лежить на її фоні; WCAG 1.4.11 / 2.4.11 — ≥ 3:1."""
    pg = page_factory(390, 844, mobile=True)
    use_theme(pg, theme)
    pg.focus(sel)
    pg.keyboard.press('Shift+Tab')
    pg.keyboard.press('Tab')
    s = pg.evaluate(f"""() => {{ const a = document.querySelector('{sel}'), c = getComputedStyle(a);
        let bg = c.backgroundColor;
        if (bg === 'rgba(0, 0, 0, 0)') bg = getComputedStyle(document.getElementById('dock')).backgroundColor;
        return {{focused: document.activeElement === a, visible: a.matches(':focus-visible'), style: c.outlineStyle,
                 ring: c.outlineColor, width: parseFloat(c.outlineWidth), bg}} }}""")
    assert s['focused'] and s['visible'], s
    assert s['style'] != 'none' and s['width'] >= 2, s
    assert _ratio(_rgb(s['ring']), _rgb(s['bg'])) >= 3, s


def test_gauge_depth_label_is_removed_in_steel_theme(page_factory):
    """Слово власника 25.11.2026: підпис глибини під гаком прибрано (до того тут перевірялась читабельність підпису над
    кожною секцією, bf9a335: 3 світлі секції 2,5–2,8:1). Слово власника 02.12.2026: приховано й сам кран-глибиномір.
    Вимога: над жодною секцією не видно ні підпису, ні крана."""
    pg = page_factory(1366, 768, reduced=True)
    use_theme(pg, 'sky')
    for section in ('roboty', 'tekhnika', 'zapyt'):
        pg.evaluate(f"document.getElementById('{section}').scrollIntoView({{behavior:'instant', block:'center'}})")
        pg.wait_for_timeout(300)
        assert not pg.locator('.gauge__m').is_visible(), section
        assert pg.locator('#gauge').is_hidden(), section


@pytest.mark.parametrize('w,h,mobile', [(1440, 900, False), (390, 844, True)])
def test_crane_is_hidden_in_steel_and_takes_no_taps(page_factory, w, h, mobile):
    """Рішення власника 02.12.2026: кран із робітником у «Сталі» не показується й не перехоплює дотиків на жодній
    позиції прокрутки, включно з низом сторінки (де раніше підчіплювався вантаж); розмітка й кадри лишаються в DOM/CSS."""
    pg = page_factory(w, h, mobile=mobile, reduced=True)
    assert pg.evaluate("document.documentElement.dataset.theme") == 'sky'
    assert pg.locator('#gauge').count() == 1 and pg.locator('.gauge__float').count() == 1       # код не видалено
    for fraction in (0, 0.5, 1):
        pg.evaluate(f"window.scrollTo({{top: (document.documentElement.scrollHeight - innerHeight) * {fraction}, behavior: 'instant'}})")
        pg.wait_for_timeout(300)
        state = pg.evaluate("""() => { const g = document.getElementById('gauge'), r = g.getBoundingClientRect();
          const hits = [[innerWidth - 12, innerHeight * .3], [innerWidth - 12, innerHeight * .6], [innerWidth - 12, innerHeight * .85]]
            .map(([x, y]) => document.elementFromPoint(x, y)).filter(e => e && e.closest('#gauge')).length;
          return {display: getComputedStyle(g).display, w: r.width, h: r.height, hits}; }""")
        assert state == {'display': 'none', 'w': 0, 'h': 0, 'hits': 0}, (fraction, state)
    assert not pg.errors, pg.errors


def test_hook_picks_up_the_load_at_page_bottom_and_carries_it_back_up(page_factory):
    """Гак опускається з прокруткою; унизу сторінки підчіплює вантаж і далі несе його. Стан не скидається дорогою вгору."""
    pg = page_factory(1440, 900, reduced=True)
    use_theme(pg, 'sky')
    _wake_dormant_crane(pg)
    state = "({load: document.getElementById('gauge').classList.contains('has-load')," \
            " ground: getComputedStyle(document.getElementById('gauge'), '::after').display," \
            " carried: getComputedStyle(document.querySelector('.gauge__float'), '::after').content," \
            " y: new DOMMatrix(getComputedStyle(document.querySelector('.gauge__float')).transform).m42," \
            " h: document.getElementById('gauge').clientHeight})"
    pg.evaluate("window.scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * 0.5)")
    pg.wait_for_timeout(400)
    mid = pg.evaluate(state)
    assert mid['load'] is False and mid['ground'] == 'block' and mid['carried'] == 'none', mid   # вантаж стоїть унизу, гак порожній
    assert 0.4 * mid['h'] < mid['y'] < 0.6 * mid['h'], mid
    pg.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    pg.wait_for_timeout(400)
    bottom = pg.evaluate(state)
    assert bottom['load'] is True and bottom['ground'] == 'none' and bottom['carried'] != 'none', bottom
    assert bottom['y'] > 0.97 * bottom['h'], bottom
    pg.evaluate("window.scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * 0.1)")
    pg.wait_for_timeout(400)
    up = pg.evaluate(state)
    assert up['load'] is True and up['ground'] == 'none' and up['carried'] != 'none', up            # вантаж їде вгору разом із гаком
    assert up['y'] < 0.2 * up['h'], up


def test_hook_load_is_hidden_on_short_viewports_and_in_graphite(page_factory):
    pg = page_factory(1366, 600, reduced=True)
    use_theme(pg, 'sky')
    assert pg.evaluate("getComputedStyle(document.getElementById('gauge'), '::after').display") == 'none'
    use_theme(pg, 'precision')
    assert pg.evaluate("getComputedStyle(document.getElementById('gauge')).display") == 'none'


@pytest.mark.parametrize('fraction', [0.0, 0.23, 0.5, 0.77, 1.0])
def test_rope_leaves_the_track_and_reaches_the_hook_at_every_scroll_position(page_factory, fraction):
    """Канат і гусениця — одна система: верх каната впритул до нижнього краю гусениці, низ — у підвісці гака; розриву немає."""
    pg = page_factory(1440, 900, reduced=True)
    use_theme(pg, 'sky')
    _wake_dormant_crane(pg)
    pg.evaluate(f"window.scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * {fraction})")
    pg.wait_for_timeout(400)
    m = pg.evaluate("""() => { const r = e => e.getBoundingClientRect(), g = document.getElementById('gauge'), f = document.querySelector('.gauge__float');
      const rope = getComputedStyle(f, '::before'), cs = getComputedStyle(g);
      return {track: r(document.getElementById('track')).bottom, anchorTop: r(document.querySelector('.gauge__scale')).top, gaugeTop: r(g).top, hookTop: r(f).top,
              travel: new DOMMatrix(getComputedStyle(f).transform).m42, h: g.clientHeight, ropeH: parseFloat(rope.height), winch: g.style.getPropertyValue('--gr'),
              anchorRot: getComputedStyle(document.querySelector('.gauge__scale')).transform}; }""")
    assert abs(m['anchorTop'] - m['track']) <= 1.0, m                 # втулка каната сидить на гусениці
    assert abs(m['travel'] - fraction * m['h']) <= 1.0, m             # хід гака = частка прокрутки
    assert m['ropeH'] >= m['travel'] + 8, m                           # каната вистачає від гака до гусениці в найнижчій точці
    assert m['winch'] == '' and m['anchorRot'] == 'none', m           # окремої шестерні-лебідки більше немає


def test_load_waves_and_drops_coins_only_while_being_lifted(page_factory):
    """Махання й монети — лише поки гак іде вгору з вантажем; у спокої й при обмеженні руху кадр статичний."""
    pg = page_factory(1440, 900)
    use_theme(pg, 'sky')
    _wake_dormant_crane(pg)
    anim = "getComputedStyle(document.querySelector('.gauge__float'), '::after').animationName"
    lifting = "document.getElementById('gauge').classList.contains('is-lifting')"
    pg.evaluate("window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")   # плавна прокрутка 18 000 px не встигає за 0,9 с
    pg.locator('#gauge.has-load').wait_for(state='attached', timeout=5000)   # wait_for_function тут не годиться: CSP сайту забороняє eval
    pg.wait_for_timeout(300)
    assert pg.evaluate(lifting) is False and 'load-wave' not in pg.evaluate(anim)
    pg.mouse.move(700, 450)
    pg.mouse.wheel(0, -600)
    pg.wait_for_timeout(250)
    assert pg.evaluate(lifting) is True and 'load-wave' in pg.evaluate(anim)
    pg.wait_for_timeout(1100)                                                     # гак зупинився — вантаж заспокоюється
    assert pg.evaluate(lifting) is False and 'load-wave' not in pg.evaluate(anim)
    calm = page_factory(1440, 900, reduced=True)
    use_theme(calm, 'sky')
    _wake_dormant_crane(calm)
    calm.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    calm.wait_for_timeout(300)
    calm.evaluate("window.scrollTo(0, 400)")
    calm.wait_for_timeout(300)
    assert calm.evaluate(lifting) is False
    assert calm.evaluate(anim) == 'none'


def _hook_load_point(pg):
    box = pg.locator('.gauge__float').bounding_box()
    return box['x'] + box['width'] / 2 - 3, box['y'] + 78          # вантаж висить під гаком: 63…95 px від верху підвіски


@pytest.mark.parametrize('reduced', [False, True])
def test_clicked_load_drops_to_the_ground_and_stays_there(page_factory, reduced):
    """Клік по вантажу: відчіпляється, падає туди, де стояв, лишає знаки долара; гак піднімає їх, а під час руху вони сиплються."""
    pg = page_factory(1440, 900, reduced=reduced)
    use_theme(pg, 'sky')
    _wake_dormant_crane(pg)
    cls = "document.getElementById('gauge').className"
    ground = "getComputedStyle(document.getElementById('gauge'), '::after')"
    pg.evaluate("window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")
    pg.locator('#gauge.has-load').wait_for(state='attached', timeout=5000)
    pg.evaluate("window.scrollTo({top: (document.documentElement.scrollHeight - innerHeight) * 0.3, behavior: 'instant'})")
    pg.wait_for_timeout(900)
    box = pg.locator('.gauge__float').bounding_box()
    pg.mouse.click(box['x'] + box['width'] / 2, box['y'] + 20)        # клік по самому гаку нічого не робить
    pg.wait_for_timeout(150)
    assert 'has-load' in pg.evaluate(cls)
    pg.mouse.click(*_hook_load_point(pg))
    if not reduced:
        pg.wait_for_timeout(120)
        mid = pg.evaluate(cls)
        assert 'is-falling' in mid and 'has-load' not in mid, mid
        assert pg.evaluate(ground + ".animationName") == 'load-drop'
    pg.locator('#gauge.is-splat').wait_for(state='attached', timeout=5000)
    end = pg.evaluate(cls)
    assert 'is-falling' not in end and 'has-load' not in end, end
    assert pg.evaluate(ground + ".backgroundPositionX") == '-416px'      # знаки на землі
    fx = "getComputedStyle(document.querySelector('.gauge__m'), '%s').animationName"
    expected = ('none', 'none', 'none') if reduced else ('crane-jolt', 'impact-ring', 'impact-burst')   # удар: поштовх, кільце, знаки долара
    assert (pg.evaluate("getComputedStyle(document.getElementById('gauge')).animationName"), pg.evaluate(fx % '::before'), pg.evaluate(fx % '::after')) == expected
    assert pg.evaluate(ground + ".display") == 'block'
    assert pg.evaluate("getComputedStyle(document.querySelector('.gauge__float'), '::after').content") == 'none'   # гак порожній
    # гак повертається по знаки долара
    carried = "getComputedStyle(document.querySelector('.gauge__float'), '::after')"
    pg.evaluate("window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")
    pg.locator('#gauge.has-load.is-mush').wait_for(state='attached', timeout=5000)
    again = pg.evaluate(cls)
    assert 'is-splat' not in again, again
    assert pg.evaluate(carried + ".backgroundPositionX") == '-1216px'      # знаки на нерухомому гаку
    assert pg.evaluate(ground + ".display") == 'none'                      # на землі нічого не лишилось
    if not reduced:
        pg.wait_for_timeout(300)
        pg.mouse.move(700, 450)
        pg.mouse.wheel(0, -600)
        pg.wait_for_timeout(250)
        assert 'dollar-rain' in pg.evaluate(carried + ".animationName")
        assert 'load-wave' not in pg.evaluate(carried + ".animationName")
    # знаки теж можна скинути: цикл замкнений
    pg.evaluate("window.scrollTo({top: (document.documentElement.scrollHeight - innerHeight) * 0.4, behavior: 'instant'})")
    pg.wait_for_timeout(900)
    pg.mouse.click(*_hook_load_point(pg))
    pg.locator('#gauge.is-splat').wait_for(state='attached', timeout=5000)
    assert 'has-load' not in pg.evaluate(cls) and 'is-mush' in pg.evaluate(cls)
    assert not pg.errors, pg.errors


def test_crane_works_on_a_phone_without_covering_the_dock_or_stealing_taps(page_factory):
    """Телефон 390×844 (сплячий кран, повернений лише display): у межах екрана, вантаж над нижньою панеллю, кран не ловить
    дотиків, вантаж — ловить."""
    pg = page_factory(390, 844, mobile=True, reduced=True)
    assert pg.evaluate("document.documentElement.dataset.theme") == 'sky'
    _wake_dormant_crane(pg)
    box = """() => { const r = e => { const b = e.getBoundingClientRect(); return {l: b.left, t: b.top, r: b.right, b: b.bottom}; };
      const g = document.getElementById('gauge'), f = document.querySelector('.gauge__float');
      return {gauge: r(g), hook: r(f), dock: r(document.getElementById('dock')), track: r(document.getElementById('track')), vw: innerWidth,
              scroll: document.documentElement.scrollWidth, display: getComputedStyle(g).display, taps: getComputedStyle(g).pointerEvents,
              hookTaps: getComputedStyle(f).pointerEvents, cls: g.className}; }"""
    pg.evaluate("window.scrollTo({top: (document.documentElement.scrollHeight - innerHeight) * 0.4, behavior: 'instant'})")
    pg.wait_for_timeout(500)
    mid = pg.evaluate(box)
    assert mid['display'] == 'block' and 'is-on' in mid['cls'], mid
    assert mid['scroll'] == mid['vw'], mid                                  # горизонтальної прокрутки немає
    assert mid['hook']['r'] <= mid['vw'] and mid['hook']['l'] >= mid['vw'] - 40, mid   # гак — вузька смуга при правому краї
    assert abs(mid['gauge']['t'] - 7 * 0.62 - mid['track']['b']) <= 1.5, mid            # канат виходить із гусениці
    assert mid['taps'] == 'none' and mid['hookTaps'] == 'none', mid         # порожній кран не перехоплює дотики до карток
    pg.evaluate("window.scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")
    pg.locator('#gauge.has-load').wait_for(state='attached', timeout=5000)
    end = pg.evaluate(box)
    load_bottom = end['hook']['t'] + (63 + 44) * 0.62
    assert load_bottom <= end['dock']['t'], (load_bottom, end['dock'])      # вантаж над нижньою панеллю, не під нею
    assert end['hookTaps'] == 'auto', end                                   # вантаж на гаку можна торкнути
    assert not pg.errors, pg.errors


def test_crane_stays_hidden_on_a_phone_in_graphite(page_factory):
    pg = page_factory(390, 844, mobile=True, reduced=True)
    use_theme(pg, 'precision')
    assert pg.evaluate("getComputedStyle(document.getElementById('gauge')).display") == 'none'

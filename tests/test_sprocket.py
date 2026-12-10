"""Зірочка гусениці (tools/sprocket.py): кінематика, відтворюваність, нерухоме світло, видимість, шари-зображення."""
import math
import re
from pathlib import Path

import tools.sprocket as sp

ROOT = Path(__file__).resolve().parent.parent


def test_tooth_count_follows_track_kinematics():
    pitch = float(re.search(r'pitch:\s*([0-9.]+)', (ROOT / 'web/js/physics.js').read_text(encoding='utf-8')).group(1))
    turn = float(re.search(r'beltTx = \(beltTx \+ step\) % (\d+)', (ROOT / 'web/js/site.js').read_text(encoding='utf-8')).group(1))
    assert sp.N == turn / pitch == 9                     # кожен зуб — у свій проміжок траків, без прослизання
    assert sp.tooth_path().count('A') == sp.N            # N гнізд під пальці


def test_markup_is_exactly_the_generator_output():
    html = (ROOT / 'web/index.html').read_text(encoding='utf-8')
    block = re.search(r'<!-- sprocket:begin[^>]*-->(.*?)<!-- sprocket:end -->', html, re.S).group(1)
    layers = re.findall(r'<image[^>]*href="media/track/([a-z-]+\.svg)\?v=[0-9a-f]{12}"', block)
    assert len(set(layers)) == 5, layers                    # геометрія й матеріал — у шарах-зображеннях, не в critical
    assert block == sp.svg()
    for name, content in sp.files().items():                # шари на диску — саме те, що пише генератор
        assert (ROOT / 'web' / sp.DIR / name).read_text(encoding='utf-8') == content, name
        assert sp.href(name, content) in block or name not in block, name


def test_every_layer_is_served_as_svg_and_painted(page_factory):
    """Каркас посилається на шари-зображення: кожен має віддаватися 200 як image/svg+xml, інакше зірочка зникне мовчки."""
    page = page_factory(reduced=True)
    got = page.evaluate("""(async () => {
        const hrefs = [...new Set([...document.querySelectorAll('.track__sprocket image')].map(i => i.getAttribute('href')))];
        return Promise.all(hrefs.map(async h => { const r = await fetch(h); return [h, r.status, r.headers.get('content-type')]; }));
    })()""")
    assert len(got) == 5, got
    assert all(st == 200 and ct.startswith('image/svg+xml') for _, st, ct in got), got


def test_only_teeth_rotate_light_and_round_parts_stay_still(page_factory):
    page = page_factory(reduced=True)
    got = page.evaluate("""(() => {
        document.getElementById('track').style.setProperty('--rot', '33deg');
        const sp = document.querySelector('.track__sprocket'), tr = e => getComputedStyle(e).transform;
        return { svg: tr(sp), rot: [...sp.querySelectorAll('.rot')].map(tr),
                 still: [...sp.querySelectorAll('.spr-light, .spr-bev, .spr-body, .spr-hub')].map(tr) };
    })()""")
    assert got['svg'] == 'none' and got['rot'] and all(t != 'none' for t in got['rot']), got
    assert all(t == 'none' for t in got['still']), got


def test_sprocket_is_whole_inside_the_viewport_at_the_top(page_factory):
    page = page_factory(reduced=True)
    box = page.evaluate("(() => { const r = document.querySelector('.track__sprocket').getBoundingClientRect(); return [r.top, r.height] })()")
    assert box[0] >= 0 and box[1] >= 28, box


def test_sprocket_is_steel_with_bronze_hub_and_no_blue():
    """Рішення власника 09.12.2026: без синього світіння; увечері того ж дня — «сталева, бронзова, реалістична».
    Кожен колір зірочки (каркас у сторінці й усі шари-зображення) — або сіра сталь (хрома OKLab < 0,03), або тепла
    бронза/латунь/золото гусениці (хрома ≥ 0,03, тон 55…100°). Синій сектор (215…295°) — ніде. Бронза справді присутня."""
    layers = sorted((ROOT / 'web/media/track').glob('spr-*.svg'))
    assert len(layers) == 5, layers                          # перевіряємо те, що віддається, а не лише генератор
    html = (ROOT / 'web/index.html').read_text(encoding='utf-8')
    block = re.search(r'<!-- sprocket:begin[^>]*-->(.*?)<!-- sprocket:end -->', html, re.S).group(1)
    colours = re.findall(r'#[0-9A-Fa-f]{6}\b', block + ''.join(p.read_text(encoding='utf-8') for p in layers))
    assert len(colours) > 20, colours

    def chroma(c):
        r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
        lin = lambda v: (v / 255) / 12.92 if v / 255 <= 0.04045 else ((v / 255 + 0.055) / 1.055) ** 2.4
        r, g, b = lin(r), lin(g), lin(b)
        l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
        m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
        s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
        a = 1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s
        bb = 0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
        return (a * a + bb * bb) ** .5, math.degrees(math.atan2(bb, a)) % 360

    warm = [c for c in colours if chroma(c)[0] >= 0.03 and 55 <= chroma(c)[1] <= 100]
    other = [c for c in colours if chroma(c)[0] >= 0.03 and not 55 <= chroma(c)[1] <= 100]
    assert other == [], other
    assert len(set(warm)) >= 5, colours                  # кришка-бронза, побіжалість, латунна маслянка, рефлекс золота
    assert chroma('#3A7BD5')[0] >= 0.03 and not 55 <= chroma('#3A7BD5')[1] <= 100   # контроль: синій справді впіймався б


ROLL = """async () => { const t = document.getElementById('track'), f = () => new Promise(r => requestAnimationFrame(r));
  const st = () => [parseFloat(t.style.getPropertyValue('--tp')), parseFloat(t.style.getPropertyValue('--rot'))];
  const H = document.scrollingElement.scrollHeight - innerHeight, out = {};
  scrollTo(0, H * .3); for (let i = 0; i < 150; i++) await f(); out.a = st();
  scrollTo(0, H * .32); out.fwd = []; for (let i = 0; i < 150; i++) { await f(); out.fwd.push(st()); }
  out.rest = []; for (let i = 0; i < 30; i++) { await f(); out.rest.push(st()); }
  scrollTo(0, H * .30); out.back = []; for (let i = 0; i < 150; i++) { await f(); out.back.push(st()); }
  out.W = t.clientWidth; out.R = t.querySelector('.track__sprocket').clientWidth * .43; return out; }"""


def _unwrap(start, seq):
    out = [start]
    for _, r in seq:
        out.append(out[-1] + (r - out[-1] + 180) % 360 - 180)
    return out


def test_sprocket_rolls_without_slip_stops_and_reverses(page_factory):
    """Власник 10.12: «шестерня рухається нереалістично — наче ковзає сама, прокручується, бракована». Причина: центр
    ставав на місце одразу, а поворот наздоганяв з інерцією текстури траків і завжди вперед (і при прокрутці назад).
    Тепер зірочка котиться: центр і поворот — з тієї самої інерційної маси; кут = шлях центру / радіус ділильного кола
    (без проковзування, допуск 2°); назад — у зворотний бік; маса стала — колесо стоїть (жодного «докручування»)."""
    pg = page_factory(1440, 900)
    o = pg.evaluate(ROLL)
    fwd, back = _unwrap(o['a'][1], o['fwd']), _unwrap(o['fwd'][-1][1], o['back'])
    exp = (o['fwd'][-1][0] - o['a'][0]) * o['W'] / o['R'] * 180 / math.pi
    assert exp > 30 and abs((fwd[-1] - fwd[0]) - exp) < 2, (fwd[-1] - fwd[0], exp)              # без проковзування
    for (tp0, _), (tp1, _), r0, r1 in zip(o['fwd'], o['fwd'][1:], fwd[1:], fwd[2:]):              # кожен кадр: поворот ∝ зсув
        assert abs((r1 - r0) - (tp1 - tp0) * o['W'] / o['R'] * 180 / math.pi) < .6
    assert all(b <= a + 1e-6 for a, b in zip(back, back[1:])) and back[-1] < back[0] - 30, back[::30]   # назад — назад
    assert len({tuple(s) for s in o['rest']}) == 1, o['rest']                                   # стала маса — стоїть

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
    layers = re.findall(r'<img[^>]*src="media/track/([a-z-]+\.svg)\?v=[0-9a-f]{12}"', block)
    assert len(set(layers)) == 4 and '<mask' not in block, layers                    # геометрія й матеріал — у шарах-зображеннях, не в critical
    assert block == sp.svg()
    for name, content in sp.files().items():                # шари на диску — саме те, що пише генератор
        assert (ROOT / 'web' / sp.DIR / name).read_text(encoding='utf-8') == content, name
        assert sp.href(name, content) in block or name not in block, name


def test_every_layer_is_served_as_svg_and_painted(page_factory):
    """Каркас посилається на шари-зображення: кожен має віддаватися 200 як image/svg+xml, інакше зірочка зникне мовчки."""
    page = page_factory(reduced=True)
    got = page.evaluate("""(async () => {
        const hrefs = [...new Set([...document.querySelectorAll('.track__sprocket img')].map(i => i.getAttribute('src')))];
        return Promise.all(hrefs.map(async h => { const r = await fetch(h); return [h, r.status, r.headers.get('content-type')]; }));
    })()""")
    assert len(got) == 4, got
    assert all(st == 200 and ct.startswith('image/svg+xml') for _, st, ct in got), got


def test_only_teeth_rotate_light_and_round_parts_stay_still(page_factory):
    page = page_factory(reduced=True)
    got = page.evaluate("""(() => {
        document.getElementById('track').style.setProperty('--rot', '33deg');
        const sp = document.querySelector('.track__sprocket'), tr = e => getComputedStyle(e).transform;
        return { svg: tr(sp), rot: [...sp.querySelectorAll('.rot')].map(tr),
                 still: [...sp.querySelectorAll('.spr-body, .spr-hub')].map(tr) };
    })()""")
    assert re.fullmatch(r'matrix\(1, 0, 0, 1, [-\d.]+, [-\d.]+\)', got['svg']), got                 # каркас лише їде (без повороту)
    assert len(got['rot']) == 2 and all(t != 'none' for t in got['rot']) and len(got['still']) == 2, got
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
    assert len(layers) == 4, layers                          # перевіряємо те, що віддається, а не лише генератор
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



def test_teeth_mesh_with_the_track_and_rotation_is_a_compositor_transform(page_factory):
    """Власник 10.12 (iPhone XR): «пливе, а не крутиться — має крутитись як шестерні в коробці передач». Кут зірочки
    зачеплений із траками: 9 зубів × 16 px = 144 px шляху ланцюга на оберт, тож зсув траків --tx і кут --rot узгоджені
    до частки зуба (40°); обертаються цілі зображення transform-ом (шар GPU), без SVG-масок і фільтрів, які Safari
    перемальовує щокадру."""
    pg = page_factory(1440, 900)
    pg.mouse.wheel(0, 2600)
    got = pg.evaluate("""async () => { const t = document.getElementById('track'), f = () => new Promise(r => requestAnimationFrame(r));
        for (let i = 0; i < 240 && t.style.getPropertyValue('--smear') !== '0'; i++) await f();
        for (let i = 0; i < 90; i++) await f();
        const sp = t.querySelector('.track__sprocket');
        return { tx: parseFloat(t.style.getPropertyValue('--tx')), rot: parseFloat(t.style.getPropertyValue('--rot')),
                 masks: sp.querySelectorAll('mask, svg, [mask], [filter]').length, filter: getComputedStyle(sp).filter,
                 tags: [...sp.querySelectorAll('.rot')].map(e => e.tagName) }; }""")
    assert got['masks'] == 0 and got['filter'] == 'none' and got['tags'] == ['IMG', 'IMG'], got
    tooth = (-got['tx']) / 16 * 40                                        # частка кроку траку → частка кута між зубами
    assert got['rot'] != 0 and abs(((got['rot'] - tooth) + 20) % 40 - 20) < .3, got

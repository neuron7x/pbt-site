"""Зірочка гусениці (tools/sprocket.py): кінематика, відтворюваність, нерухоме світло, видимість."""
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
    assert block == sp.svg()


def test_only_teeth_rotate_light_and_round_parts_stay_still(page_factory):
    page = page_factory(reduced=True)
    got = page.evaluate("""(() => {
        document.getElementById('track').style.setProperty('--rot', '33deg');
        const sp = document.querySelector('.track__sprocket'), tr = e => getComputedStyle(e).transform;
        return { svg: tr(sp), rot: [...sp.querySelectorAll('.rot')].map(tr),
                 still: [...sp.querySelectorAll('.spr-light, .spr-bev, .spr-ao, .spr-rim, .spr-web, .spr-hub, .spr-cap, .spr-nip')].map(tr) };
    })()""")
    assert got['svg'] == 'none' and got['rot'] and all(t != 'none' for t in got['rot']), got
    assert all(t == 'none' for t in got['still']), got


def test_sprocket_is_whole_inside_the_viewport_at_the_top(page_factory):
    page = page_factory(reduced=True)
    box = page.evaluate("(() => { const r = document.querySelector('.track__sprocket').getBoundingClientRect(); return [r.top, r.height] })()")
    assert box[0] >= 0 and box[1] >= 28, box


def test_sprocket_is_steel_with_bronze_hub_and_no_blue(page_factory):
    """Рішення власника 09.12.2026: без синього світіння; увечері того ж дня — «сталева, бронзова, реалістична».
    Кожен колір зірочки (заливки, обведення, зупинки градієнтів, тінь) — або сіра сталь (хрома OKLab < 0,03),
    або тепла бронза/латунь (хрома ≥ 0,03, тон 55…100°). Синій сектор (215…295°) — ніде. Бронза справді присутня."""
    page = page_factory(reduced=True)
    colours = page.evaluate("""(() => {
        const sp = document.querySelector('.track__sprocket'), out = [];
        for (const el of [sp, ...sp.querySelectorAll('*')]) {
            const s = getComputedStyle(el);
            for (const v of [s.fill, s.stroke, s.stopColor, s.filter]) for (const m of (v || '').matchAll(/rgba?\\([^)]*\\)/g)) out.push(m[0]);
        }
        return out;
    })()""")
    assert len(colours) > 10, colours

    def chroma(c):
        r, g, b = (float(x) for x in re.findall(r'[\d.]+', c)[:3])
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
    assert len(warm) >= 3, colours                       # кришка-бронза (3 зупинки) і латунна маслянка

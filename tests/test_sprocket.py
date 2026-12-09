"""Зірочка гусениці (tools/sprocket.py): кінематика, відтворюваність, нерухоме світло, видимість."""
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
                 still: [...sp.querySelectorAll('.spr-light, .spr-ao, .spr-rim, .spr-web, .spr-hub, .spr-cap')].map(tr) };
    })()""")
    assert got['svg'] == 'none' and got['rot'] and all(t != 'none' for t in got['rot']), got
    assert all(t == 'none' for t in got['still']), got


def test_sprocket_is_whole_inside_the_viewport_at_the_top(page_factory):
    page = page_factory(reduced=True)
    box = page.evaluate("(() => { const r = document.querySelector('.track__sprocket').getBoundingClientRect(); return [r.top, r.height] })()")
    assert box[0] >= 0 and box[1] >= 28, box

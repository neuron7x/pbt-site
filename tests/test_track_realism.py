"""Гусениця, зірочка й рамки вибору техніки — реалістичніше й преміальніше (10.12.2026, вечір).

Умови спростування:
(1) трак не є зображенням-кроком із tools/track_tile.py (файли відстали або CSS їх не підвантажує для сталі й золота);
(2) крок траку не 10 px або палець не на 7,9…8,9 px кроку — тоді зачеплення з 9-зубою зірочкою (90 px на оберт,
    ділильне коло ≈ 29 px — на самій зірочці) зміститься;
(3) на золотому траку немає стертої до сталі фарби на робочій кромці гребеня (на сталевому — є);
(4) зуби зірочки обведені чорним (#05070B) — у металу немає чорних контурів;
(5) неактивні кнопки категорій — порожня рамка без скляної заливки й без світлої кромки згори.
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TRACK = ROOT / 'web' / 'media' / 'track'


def test_track_tiles_are_generated_and_keep_the_pitch_phase():
    r = subprocess.run([sys.executable, str(ROOT / 'tools' / 'track_tile.py'), '--check'], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr                                          # (1)
    gold, steel = (TRACK / 'shoe-gold.svg').read_text(), (TRACK / 'shoe-steel.svg').read_text()
    for t in (gold, steel):
        assert 'viewBox="0 0 10 12"' in t and '<rect x="7.9" y="1.2" width="1.0"' in t, t[:200]   # (2)
    assert '#B4BBC1' in gold and '#B4BBC1' not in steel                                   # (3)
    assert '#FDC501' in gold
    assert '#05070B' not in (TRACK / 'spr-teeth.svg').read_text()                          # (4)


@pytest.mark.parametrize('width,height,mobile', [(1440, 900, False), (390, 844, True)])
def test_track_and_category_buttons_in_the_page(page_factory, width, height, mobile):
    page = page_factory(width, height, mobile=mobile, reduced=True)
    got = page.evaluate("""() => { const t = document.getElementById('track'), c = document.querySelector('.chip:not([aria-pressed=true])');
      const s = getComputedStyle(c);
      return {steel: getComputedStyle(t.querySelector('.track__shoes')).backgroundImage,
              gold: getComputedStyle(t.querySelector('.track__gold')).backgroundImage,
              size: getComputedStyle(t.querySelector('.track__shoes')).backgroundSize, chipBg: s.backgroundImage, chipSh: s.boxShadow}; }""")
    assert 'media/track/shoe-steel.svg?v=' in got['steel'] and 'media/track/shoe-gold.svg?v=' in got['gold'], got    # (1)
    assert got['size'] == '10px 100%', got                                                 # (2) крок 10 px
    assert got['chipBg'].startswith('linear-gradient'), got                                # (5) скляна заливка
    assert re.search(r'rgba\(214, 228, 255, [\d.]+\) 0px 1px 0px 0px inset', got['chipSh']), got   # світла кромка згори

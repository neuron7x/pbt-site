"""Тема «Еталон» (02.12.2026): кольори інтерфейсу взято з docs/design/blue-reference-20261202.jpeg.

Умови спростування: (1) еталон підмінено або блок CSS не збігається з генератором; (2) найтемніше не підняте або
підйом зламав порядок світлості; (3) будь-яка поверхня інтерфейсу теми «Сталь» має колір поза синім сектором OKLab
(крім білого відблиску й золота дії); (4) відео чи кадри перефарбовано; (5) перевірка не ловить підкинутий червоний.
"""
import hashlib
import math
import subprocess
import sys
from pathlib import Path

import pytest

import tools.reference_palette as ref

ROOT = Path(__file__).resolve().parent.parent


def test_reference_image_is_pinned():
    assert hashlib.sha256(ref.REF.read_bytes()).hexdigest() == ref.REF_SHA256


def test_samples_are_the_reference_colours_and_dark_side_is_lifted_slightly():
    p = ref.palette()
    r = p['roles']
    assert ref.audit(p) == []
    # сирі зразки еталона (контроль семплера: ліва темна сторона, королівський синій, світіння кута)
    assert r['void']['raw'] == '#02102D' and r['royal']['raw'] == '#1E2989' and r['glow']['raw'] == '#7CD0F5'
    # «трішки світліше»: найтемніше піднято, але не більше ніж на LIFT_MAX і без зміни відтінку
    assert 0.02 < r['void']['L'] - r['void']['raw_L'] <= ref.LIFT_MAX
    assert r['night']['L'] - r['night']['raw_L'] < r['void']['L'] - r['void']['raw_L']
    assert all(v['L'] == v['raw_L'] for k, v in r.items() if v['raw_L'] >= ref.LIFT_TO)
    order = sorted(r, key=lambda k: r[k]['raw_L'])
    assert order == sorted(r, key=lambda k: r[k]['L'])          # порядок світлостей еталона збережено


def test_audit_catches_a_broken_palette():
    p = ref.palette()
    p['roles']['void']['hue'] = 30.0
    assert any('синім сектором' in b for b in ref.audit(p))
    q = ref.palette()
    q['day']['day-0'] = '#5A6B80'
    assert any('день' in b for b in ref.audit(q))
    z = ref.palette()
    z['roles']['void']['L'] = z['roles']['void']['raw_L']
    assert any('не підняте' in b for b in ref.audit(z))


def test_css_block_is_exactly_what_the_generator_writes():
    css = (ROOT / 'web' / 'css' / 'site.css').read_text(encoding='utf-8')
    assert css.count(ref.BEGIN) == 1 and css.count(ref.END) == 1
    assert css[css.index(ref.BEGIN):css.index(ref.END) + len(ref.END)] == ref.css_block(ref.palette())
    assert css.index(ref.BEGIN) > css.index('/* sky:end */')        # шар еталона стоїть після моделі неба й «Атмосфери»
    assert subprocess.run([sys.executable, 'tools/reference_palette.py', '--check'], cwd=ROOT, capture_output=True).returncode == 0


# кадри, гусениця, кран, лого й темна підкладка відео — зміст, не інтерфейс; #website — прихована пастка ботів;
# текст на кадрах (герой, «Масштаб», ролики) — золото лого, щоб не зливався з водою й синім інтерфейсом (слово 02.12)
SKIP = ('#website,.hero__sky,video,img,picture,canvas,source,.track,.track *,.gauge,.gauge *,.brand,.brand *,'
        '.logo-hero,.logo-hero *,.hero,.hero *,.s-cine,.s-cine *,.reel figcaption,.reel figcaption *,.reel i')

PROBE = r"""(skip) => {
  const lin = v => { v /= 255; return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
  const lab = (r, g, b) => { [r, g, b] = [r, g, b].map(lin);
    const l = Math.cbrt(0.4122214708*r + 0.5363325363*g + 0.0514459929*b), m = Math.cbrt(0.2119034982*r + 0.6806995451*g + 0.1073969566*b),
          s = Math.cbrt(0.0883024619*r + 0.2817188376*g + 0.6299787005*b);
    return [0.2104542553*l + 0.7936177850*m - 0.0040720468*s, 1.9779984951*l - 2.4285922050*m + 0.4505937099*s, 0.0259040371*l + 0.7827717662*m - 0.8086757660*s]; };
  const props = ['color', 'backgroundColor', 'backgroundImage', 'borderTopColor', 'borderLeftColor', 'boxShadow', 'outlineColor', 'fill', 'stroke'];
  const bad = []; let n = 0;
  for (const el of document.querySelectorAll('body *')) {
    if (el.matches(skip) || !el.getBoundingClientRect().width) continue;
    for (const pseudo of [null, '::before', '::after']) {
      const s = getComputedStyle(el, pseudo);
      if ((pseudo && /^(none|normal)$/.test(s.content)) || s.display === 'none' || s.visibility === 'hidden') continue;
      for (const p of props) {
        if (p.startsWith('border') && parseFloat(s[p.replace('Color', 'Width')]) === 0) continue;
        for (const m of (s[p] || '').replace(/url\([^)]*\)/g, '').matchAll(/rgba?\(([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:[ ,/]+([\d.]+))?\)/g)) {
          if ((m[4] === undefined ? 1 : +m[4]) < 0.05) continue;
          n++;
          const [L, A, B] = lab(+m[1], +m[2], +m[3]), C = Math.hypot(A, B), h = (Math.atan2(B, A) * 180 / Math.PI + 360) % 360;
          if (!(C < 0.03 && (L > 0.9 || L < 0.12)) && !(C >= 0.015 && h >= 215 && h <= 295))
            bad.push(`${el.tagName.toLowerCase()}.${el.className}${pseudo || ''} ${p} ${m[0]}`);
        }
      }
    }
  }
  return {n, bad};
}"""


@pytest.mark.parametrize('width,height,mobile', [(1440, 900, False), (390, 844, True)])
def test_no_colour_outside_the_blue_reference_on_any_interface_element(page_factory, width, height, mobile):
    page = page_factory(width, height, mobile=mobile, reduced=True)
    assert page.evaluate('document.documentElement.dataset.theme') == 'sky'
    out = page.evaluate(PROBE, SKIP)
    assert out['n'] > 400, out['n']                               # перевірка справді бачить інтерфейс
    assert out['bad'] == [], out['bad'][:12]
    # контроль чутливості: підкинуті червоний, сірий і золото мусять бути спіймані
    page.evaluate("document.querySelector('#cina').style.backgroundColor = 'rgb(200, 30, 30)'")
    page.evaluate("document.querySelector('.foot').style.backgroundImage = 'linear-gradient(rgb(90,90,90),rgb(60,60,60))'")
    page.evaluate("document.querySelector('#roboty h2').style.color = 'rgb(253, 197, 1)'")
    caught = ' '.join(page.evaluate(PROBE, SKIP)['bad'])
    assert all(c in caught for c in ('rgb(200, 30, 30)', 'rgb(90, 90, 90)', 'rgb(253, 197, 1)'))


def test_video_and_footage_are_not_retinted(page_factory):
    page = page_factory(reduced=True)
    media = page.evaluate("""() => [...document.querySelectorAll('video, .unit figure img, .tile img, .job img')].map(el => {
        const s = getComputedStyle(el); return [el.tagName, s.mixBlendMode, s.filter];
    })""")
    assert media, 'немає медіа для перевірки'
    assert all(blend == 'normal' for _, blend, _ in media), media
    hero = page.evaluate("getComputedStyle(document.querySelector('#hero video')).filter")
    css = (ROOT / 'web' / 'css' / 'site.css').read_text(encoding='utf-8')
    layer = css[css.index(ref.BEGIN):]
    assert 'mix-blend' not in layer and 'filter:' not in layer and '.track' not in layer and '.gauge' not in layer   # шар не тонує кадри
    assert hero != 'none' and 'hue-rotate' not in hero and 'sepia' not in hero


def test_darkest_reference_surface_is_lifted_in_the_rendered_page(page_factory):
    page = page_factory(reduced=True)
    bg = page.evaluate("getComputedStyle(document.querySelector('.foot')).backgroundImage")
    lifted = ref.palette()['roles']['void']['hex']
    r, g, b = (int(lifted[i:i + 2], 16) for i in (1, 3, 5))
    assert f'rgb({r}, {g}, {b})' in bg and 'rgb(2, 16, 45)' not in bg
    assert math.isclose(sum((r, g, b)), 6 + 24 + 54)


BREATH = "document.getAnimations().filter(a => a.animationName === 'ref-breath')"


def test_glow_breath_is_compositor_only_and_stays_inside_sections(page_factory):
    page = page_factory()
    assert page.evaluate(f"{BREATH}.length") == page.evaluate("document.querySelectorAll('main > :is(.on-deep,.on-light)').length") > 0
    keys = page.evaluate(f"[...new Set({BREATH}.flatMap(a => a.effect.getKeyframes().flatMap(Object.keys)))]")
    assert set(keys) - {'offset', 'computedOffset', 'easing', 'composite'} == {'transform', 'opacity'}
    page.evaluate(f"{BREATH}.forEach(a => {{ a.pause(); a.currentTime = 32000; }})")
    assert page.evaluate("document.scrollingElement.scrollWidth") == page.evaluate("innerWidth")


@pytest.mark.parametrize('reduced,static', [(True, False), (False, True)])
def test_glow_breath_off_for_reduced_motion_and_static(page_factory, reduced, static):
    page = page_factory(reduced=reduced)
    if static:
        page.evaluate("document.documentElement.dataset.quality = 'static'")
    assert page.evaluate(f"{BREATH}.length") == 0

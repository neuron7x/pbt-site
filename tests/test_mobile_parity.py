"""Паритет телефон ↔ ПК: два дефекти, відтворені на справжніх рушіях і закриті 30.11.2026.

1. WebKit (Safari, iOS) обрізав будівельника на гаку до 19,5 px з 88: композитний шар анімованого
   `.gauge__float::after` WebKit кадрує межами предка з `filter:drop-shadow`, а рамка гака мала лише 82,5 px.
   Міра — площа пікселів будівельника в обох крайніх фазах розгойдування проти кадру без анімації.
   До виправлення: 0,38–0,39 у WebKit (iPhone 13, iPad, ПК), 1,0 у Chromium і Firefox.
2. Android Chrome / Samsung Internet з Auto Dark перефарбовували світлі секції в темно-бірюзові:
   `color-scheme:light` від цього не захищає, `only light` — захищає. Міра — середня різниця кадру
   звичайного й примусово-темного рендера; до виправлення 81,6 на картках матеріалів.
"""
import io

import pytest
from PIL import Image, ImageChops, ImageStat

DEVICES = {'webkit': 'iPhone 13', 'chromium': 'Pixel 7'}
HIDE_RESTING_LOAD = '.gauge::after{visibility:hidden!important}'


def _shot(page, clip):
    return Image.open(io.BytesIO(page.screenshot(clip=clip))).convert('RGB')


def _ink(image, empty):
    mask = ImageChops.difference(image, empty).convert('L').point(lambda v: 255 if v > 24 else 0)
    return sum(1 for v in mask.get_flattened_data() if v)


@pytest.mark.parametrize('engine', ('webkit', 'chromium'))
def test_builder_on_hook_is_whole_in_both_sway_extremes(pw, server, engine):
    browser = getattr(pw, engine).launch()
    try:
        page = browser.new_page(**pw.devices[DEVICES[engine]])
        page.goto(server['base'] + '/', wait_until='networkidle')
        page.add_style_tag(content=HIDE_RESTING_LOAD)
        page.evaluate("() => scrollTo({top: document.documentElement.scrollHeight, behavior: 'instant'})")
        page.wait_for_function("() => document.querySelector('#gauge').classList.contains('has-load')", timeout=10000)
        page.wait_for_timeout(800)
        x, y = page.evaluate("() => { const r = document.querySelector('.gauge__float').getBoundingClientRect(); return [r.x, r.y]; }")
        width = page.viewport_size['width']
        clip = {'x': max(0, x - 40), 'y': max(0, y - 5), 'height': 200}
        clip['width'] = min(120, width - clip['x'])
        frames = {}
        for phase, at in (('left', 500), ('right', 3099)):
            page.evaluate("""at => { for (const a of document.getAnimations()) {
                if (a.animationName === 'load-sway') { a.pause(); a.currentTime = at; }
                else if (a.animationName === 'load-catch') a.finish(); } }""", at)
            page.wait_for_timeout(250)
            frames[phase] = _shot(page, clip)
        page.add_style_tag(content='.gauge.has-load .gauge__float::after{animation:none!important}')
        page.wait_for_timeout(250)
        still = _shot(page, clip)
        page.evaluate("() => document.querySelector('#gauge').classList.remove('has-load')")
        page.wait_for_timeout(250)
        empty = _shot(page, clip)
        reference = _ink(still, empty)
        assert reference > 300, (engine, reference)          # будівельник справді намальований
        for phase, frame in frames.items():
            ratio = _ink(frame, empty) / reference
            assert ratio >= .9, f'{engine}: будівельник у фазі {phase} обрізано, площа {ratio:.3f} від повної'
    finally:
        browser.close()


def _render(pw, server, force_dark, at):
    args = ['--blink-settings=forceDarkModeEnabled=true'] if force_dark else []
    browser = pw.chromium.launch(args=args)
    try:
        page = browser.new_context(**pw.devices['Pixel 7'], color_scheme='dark').new_page()
        page.goto(server['base'] + '/', wait_until='networkidle')
        page.add_style_tag(content='*,*::before,*::after{animation:none!important;transition:none!important}video,canvas{visibility:hidden!important}')
        page.evaluate("f => scrollTo({top: (document.documentElement.scrollHeight - innerHeight) * f, behavior: 'instant'})", at)
        page.wait_for_timeout(1000)
        return Image.open(io.BytesIO(page.screenshot())).convert('RGB')
    finally:
        browser.close()


@pytest.mark.parametrize('at', (0.0, 0.35, 0.7))
def test_android_auto_dark_does_not_repaint_the_page(pw, server, at):
    plain, forced = _render(pw, server, False, at), _render(pw, server, True, at)
    mean = sum(ImageStat.Stat(ImageChops.difference(plain, forced)).mean) / 3
    assert mean < 3, f'Auto Dark перефарбував сторінку на {at:.0%} прокрутки: середня різниця {mean:.2f}'

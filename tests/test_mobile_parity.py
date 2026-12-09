"""Паритет телефон ↔ ПК (перенесено з #88, 09.12.2026).

Android Chrome / Samsung Internet з Auto Dark перефарбовували світлі секції в темно-бірюзові:
   `color-scheme:light` від цього не захищає, `only light` — захищає. Міра — середня різниця кадру
   звичайного й примусово-темного рендера; до виправлення 81,6 на картках матеріалів.
"""
import io

import pytest
from PIL import Image, ImageChops, ImageStat

from conftest import inject_css


def _render(pw, server, force_dark, at):
    args = ['--blink-settings=forceDarkModeEnabled=true'] if force_dark else []
    browser = pw.chromium.launch(args=args)
    try:
        page = browser.new_context(**pw.devices['Pixel 7'], color_scheme='dark').new_page()
        page.goto(server['base'] + '/', wait_until='networkidle')
        inject_css(page, '*,*::before,*::after{animation:none!important;transition:none!important}video,canvas{visibility:hidden!important}')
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

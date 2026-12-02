"""Політика економії трафіку й пріоритетів завантаження шрифтів."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_preload_covers_selected_and_alternate_theme_without_late_font_swaps():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    faces = (ROOT / "web" / "css" / "fonts.css").read_text(encoding="utf-8")
    assert html.count('href="fonts/IBMPlexSans-400-cyrillic.woff2"') == 1
    assert 'id="themeFontPreload"' in html
    # Regression: from precision into sky, uncached Tektur triggered delayed
    # layout shifts (unprompted sum 0.04977 on mobile 4x CPU, 2026-10-29).
    for subset in ("Tektur-var-cyrillic.woff2", "Tektur-var-latin.woff2"):
        assert f'href="fonts/{subset}" as="font"' in html
    assert html.index('href="fonts/Tektur-var-latin.woff2"') < html.index('rel="stylesheet"')
    # Regression (CI run 46889935859, 1364cf2): precision → sky, uncached Onest 700 (кнопки) і 800-latin (цифри
    # показників героя) дали відкладений зсув 0.00688 через ~1,1 с після перемикання — понад поріг 0.001.
    for subset in ("Onest-800-cyrillic.woff2", "Onest-400-cyrillic.woff2", "Onest-700-cyrillic.woff2", "Onest-800-latin.woff2"):
        assert f'href="fonts/{subset}" as="font"' in html, subset
        assert html.index(f'href="fonts/{subset}"') < html.index('rel="stylesheet"'), subset
        assert (ROOT / "web" / "fonts" / subset).is_file() and subset in faces, subset
    assert "theme==='precision'?'IBMPlexSans-600-cyrillic.woff2':'Tektur-var-cyrillic.woff2'" in html
    for variant in ("IBMPlexSans-600-cyrillic.woff2", "IBMPlexSans-400-cyrillic.woff2",
                    "Tektur-var-cyrillic.woff2"):
        assert variant in faces
        assert (ROOT / "web" / "fonts" / variant).is_file()


def test_save_data_does_not_fetch_autoplay_videos(browser, server):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        pg = ctx.new_page()
        pg.add_init_script("""Object.defineProperty(navigator, 'connection', {
          configurable: true, value: {saveData: true, effectiveType: '4g'}
        })""")
        pg.goto(server["base"] + "/", wait_until="networkidle")
        pg.wait_for_timeout(1250)
        assert pg.evaluate("document.documentElement.dataset.quality") == "reduced"
        assert pg.evaluate("document.getElementById('heroVideo').currentSrc") == ""
        assert pg.evaluate("document.getElementById('logoAnim').currentSrc") == ""
        assert pg.evaluate("!document.querySelector('#masshtab').classList.contains('is-pinned')")
        assert pg.locator("#cine figure img").count() == 6
        pg.evaluate("document.getElementById('jobs').scrollIntoView({behavior: 'instant'})")
        pg.wait_for_timeout(700)
        assert pg.evaluate("[...document.querySelectorAll('#jobs video')].every(v => !v.currentSrc)")
        pg.evaluate("document.getElementById('reel').scrollIntoView({behavior: 'instant'})")
        pg.wait_for_timeout(700)
        assert pg.evaluate("[...document.querySelectorAll('#reel video')].every(v => !v.currentSrc)")
        assert pg.locator("#park .unit").count() == 32
    finally:
        ctx.close()


def test_two_logical_cores_use_posters_and_never_fetch_autoplay_media(browser, server):
    """Low-core profile is a real production budget, not a CI inconvenience."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    try:
        page = ctx.new_page()
        requests = []
        page.on("request", lambda req: requests.append(req.url) if req.resource_type == "media" else None)
        page.add_init_script("""Object.defineProperty(navigator, 'hardwareConcurrency', {
          configurable: true, value: 2
        });""")
        page.goto(server["base"] + "/", wait_until="networkidle")
        page.wait_for_timeout(1250)
        assert page.evaluate("document.documentElement.dataset.quality") == "reduced"
        assert page.evaluate("!document.getElementById('heroVideo').currentSrc")
        assert page.evaluate("!document.getElementById('logoAnim').currentSrc")
        assert page.evaluate("!document.getElementById('masshtab').classList.contains('is-pinned')")
        assert not requests, requests
        assert page.locator("#park .unit").count() == 32
        assert page.locator("#cine .cine__ch").count() == 6
    finally:
        ctx.close()

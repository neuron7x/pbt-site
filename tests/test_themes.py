"""Issue #4: дві теми, збереження вибору й відсутність FOUC. Рішення власника 02.12.2026: публічного перемикача
«Сталь/Графіт» немає (шапка й меню). Публічна тема одна — «Сталь»: старий ключ 'pbt-theme' (вибір через колишній
перемикач) ігнорується й видаляється до першого кадру; «Графіт» живий лише як службовий перегляд 'pbt-theme-preview'."""
import json
from pathlib import Path

import pytest
from conftest import use_theme

ROOT = Path(__file__).resolve().parent.parent


def test_restore_precedes_stylesheets_and_csp_stays_hash_based(server):
    for file in ("index.html", "404.html"):
        html = (ROOT / "web" / file).read_text(encoding="utf-8")
        assert "localStorage.getItem('pbt-theme-preview')" in html
        assert html.index("dataset.theme") < html.index('rel="stylesheet"')
        assert "css/precision.css" not in html
    import urllib.request
    with urllib.request.urlopen(server["base"] + "/") as response:
        csp = response.headers["Content-Security-Policy"]
    assert "script-src 'self' " in csp and "'sha256-" in csp
    assert "script-src 'self' 'unsafe-inline'" not in csp
    assert "unsafe-eval" not in csp


@pytest.mark.parametrize("width,height,mobile", [
    (1440, 900, False),
    (1024, 768, False),
    (820, 1180, True),
    (390, 844, True),
    (360, 640, True),
    (320, 568, True),
])
def test_no_public_theme_switch_and_storage_restores_theme(page_factory, width, height, mobile):
    """Замість перевірки клавіатурного перемикача (його прибрано рішенням власника): перемикача немає ні в DOM, ні серед
    видимих керувань шапки й мобільного меню; збережений вибір і далі відновлюється разом із кольором рядка браузера."""
    page = page_factory(width, height, mobile=mobile, reduced=True)
    absent = "!document.querySelector('[data-theme-choice], .theme-switch') && ![...document.querySelectorAll('button, a')].some(b => /Графіт|Сталь/.test(b.textContent))"
    assert page.evaluate(absent)
    if page.locator(".burger").is_visible():
        page.locator(".burger").click()
        assert page.locator("#menu").is_visible()
        assert page.evaluate(absent)
        page.keyboard.press("Escape")
    assert page.evaluate("document.documentElement.dataset.theme") == "sky"
    assert page.evaluate("document.querySelector('meta[name=theme-color]').content") == "#040A16"

    use_theme(page, "precision")
    assert page.evaluate("localStorage.getItem('pbt-theme-preview')") == "precision"
    assert page.evaluate("document.querySelector('meta[name=theme-color]').content") == "#101820"
    assert page.evaluate(absent)
    page.reload(wait_until="networkidle")
    assert page.evaluate("document.documentElement.dataset.theme") == "precision"

    use_theme(page, "sky")
    assert page.evaluate("localStorage.getItem('pbt-theme-preview')") == "sky"
    assert page.evaluate("document.querySelector('meta[name=theme-color]').content") == "#040A16"


def test_no_cross_theme_media_fetches_or_dom_rebuild(page_factory):
    page = page_factory(reduced=True)
    before = page.evaluate("""() => ({
      images: [...document.querySelectorAll('img')].map(x => x.getAttribute('src')),
      videos: [...document.querySelectorAll('video')].map(x => x.getAttribute('src')),
      fleet: [...document.querySelectorAll('#park .unit')].map(x => x.dataset.id)
    })""")
    use_theme(page, "precision")
    use_theme(page, "sky")
    after = page.evaluate("""() => ({
      images: [...document.querySelectorAll('img')].map(x => x.getAttribute('src')),
      videos: [...document.querySelectorAll('video')].map(x => x.getAttribute('src')),
      fleet: [...document.querySelectorAll('#park .unit')].map(x => x.dataset.id)
    })""")
    assert before == after


def test_storage_denied_falls_back_to_sky_without_errors(browser, server):
    """Сховище заблоковане: сторінка в «Сталі», каталог повний, жодної помилки JS. (Вибір теми в пам'яті без сховища
    був можливий лише через публічний перемикач, який прибрано рішенням власника 02.12.2026.)"""
    context = browser.new_context()
    try:
        context.add_init_script("""Object.defineProperty(window, 'localStorage', {
          configurable: true, get() { throw new Error('Storage disabled') }
        });""")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(server["base"] + "/", wait_until="networkidle")
        assert page.evaluate("document.documentElement.dataset.theme") == "sky"
        assert page.evaluate("document.querySelector('meta[name=theme-color]').content") == "#040A16"
        assert page.locator("#park .unit").count() == 32
        assert not errors, errors
    finally:
        context.close()


@pytest.mark.parametrize("theme", ["sky", "precision"])
@pytest.mark.parametrize("width,height,mobile", [
    (1440, 900, False),
    (1024, 768, False),
    (820, 1180, True),
    (390, 844, True),
    (360, 640, True),
    (320, 568, True),
], ids=["desktop", "small-desktop", "tablet", "phone", "small-phone", "minimum-phone"])
def test_axe_wcag22aa_zero_violations_in_each_theme(page_factory, theme, width, height, mobile):
    page = page_factory(width, height, mobile=mobile, reduced=True, bypass_csp=True)
    use_theme(page, theme)
    page.add_script_tag(path=str(ROOT / "tests" / "vendor" / "axe.min.js"))
    page.add_style_tag(content="*,*::before,*::after{transition:none!important;animation:none!important}")
    page.evaluate("document.querySelectorAll('.rv').forEach(el => el.classList.add('is-in'))")
    result = page.evaluate("""async () => axe.run(document, {
      runOnly: {type: 'tag', values: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}
    })""")
    bad = [(v["id"], v.get("impact"), [n["target"] for n in v["nodes"]][:3]) for v in result["violations"]]
    assert not bad, bad


@pytest.mark.parametrize("width,height,mobile", [
    (1440, 900, False),
    (1024, 768, False),
    (820, 1180, True),
    (390, 844, True),
    (360, 640, True),
    (320, 568, True),
], ids=["desktop", "small-desktop", "tablet", "phone", "small-phone", "minimum-phone"])
def test_restored_theme_has_no_delayed_unprompted_cls(page_factory, width, height, mobile):
    """Публічного перемикання немає; тема приходить зі сховища. Після завантаження в кожній темі — жодного
    непровокованого зсуву протягом 1,4 с (той самий поріг 0,001, що й для колишнього перемикання)."""
    page = page_factory(width, height, mobile=mobile, reduced=True)
    observe = """() => {
      window.__unexpectedShifts = [];
      new PerformanceObserver(list => {
        for (const entry of list.getEntries())
          if (!entry.hadRecentInput) window.__unexpectedShifts.push(entry.value);
      }).observe({type: 'layout-shift'});
    }"""
    for theme in ("precision", "sky"):
        use_theme(page, theme)
        page.evaluate(observe)
        page.wait_for_timeout(1400)
        assert page.evaluate("window.__unexpectedShifts.reduce((a,b)=>a+b,0)") <= 0.001, theme


def test_csp_no_inline_script_weakening_in_backend_source():
    server = (ROOT / "server" / "app.py").read_text(encoding="utf-8")
    assert "_inline_script_hashes()" in server
    assert "script-src 'self'" in server
    assert "script-src 'self' 'unsafe-inline'" not in server


@pytest.mark.parametrize("theme", ["sky", "precision"])
@pytest.mark.parametrize("path", ["/", "/missing-page"])
def test_prepaint_restores_storage_under_enforced_browser_csp(browser, server, theme, path):
    """Real browser must execute the allowlisted prepaint code while blocking unknown inline scripts."""
    import json
    context = browser.new_context()
    try:
        context.add_init_script("localStorage.setItem('pbt-theme-preview', " + json.dumps(theme) + ");")
        page = context.new_page()
        response = page.goto(server["base"] + path, wait_until="load")
        assert response.status == (200 if path == "/" else 404)
        assert page.evaluate("document.documentElement.dataset.theme") == theme
        assert page.evaluate("document.querySelector('meta[name=theme-color]').content") == (
            "#101820" if theme == "precision" else "#040A16"
        )
        executed = page.evaluate("""() => {
          const el = document.createElement('script');
          // Два незалежні шари: Trusted Types забороняє сам рядок скрипта (TypeError), хеш-CSP — його виконання.
          try { el.textContent = 'window.__pbtUnexpectedInline = true'; } catch (e) { if (e.name === 'TypeError') return false; throw e; }
          document.head.appendChild(el);
          el.remove();
          return window.__pbtUnexpectedInline === true;
        }""")
        assert not executed, "unknown inline script bypassed Content-Security-Policy"
    finally:
        context.close()


def test_default_browser_chrome_color_agrees_with_sky_before_prepaint():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert '<html lang="uk" data-theme="sky">' in html
    assert '<meta name="theme-color" content="#040A16">' in html



@pytest.mark.parametrize("theme", ["sky", "precision"])
@pytest.mark.parametrize("state", ["modal-menu", "invalid-form"])
def test_axe_wcag22aa_checks_dynamic_interaction_states(page_factory, theme, state):
    """Rendered state changes are in-scope WCAG 2.2 AA, not only initial page."""
    page = page_factory(390, 844, mobile=True, reduced=True, bypass_csp=True)
    use_theme(page, theme)
    if state == "modal-menu":
        page.locator(".burger").click()
        assert page.locator("#menu").is_visible()
    else:
        page.locator("#contact").fill("invalid")
        page.locator("#hours").fill("0")
        page.locator("#send").click()
        assert page.locator("#contact").get_attribute("aria-invalid") == "true"
    page.add_script_tag(path=str(ROOT / "tests" / "vendor" / "axe.min.js"))
    page.add_style_tag(content="*,*::before,*::after{transition:none!important;animation:none!important}")
    page.evaluate("document.querySelectorAll('.rv').forEach(el => el.classList.add('is-in'))")
    result = page.evaluate("""async () => axe.run(document, {
      runOnly: {type: 'tag', values:
        ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}
    })""")
    bad = [(v["id"], v["impact"], [n["target"] for n in v["nodes"]][:3])
           for v in result["violations"]]
    assert not bad, bad



def test_accessible_names_include_actual_visible_control_labels(page_factory):
    """WCAG 2.1 SC 2.5.3: visible button/link text must occur in its accessible name."""
    pg = page_factory(reduced=True)
    for control in pg.locator("button:visible").all():                     # колишня пара «Сталь/Графіт» — тепер усі видимі кнопки
        text, label = control.inner_text().strip().casefold(), (control.get_attribute("aria-label") or "").casefold()
        if text and label:
            assert text in label, (text, label)
    brand = json.loads((ROOT / "config/business.json").read_text(encoding="utf-8"))["brand"]["nameUk"].casefold()
    assert brand
    for control in pg.locator("a.brand").all():
        assert brand in (control.get_attribute("aria-label") or "").casefold()
    assert "onsubmit=" not in (ROOT / "web" / "index.html").read_text(encoding="utf-8")


@pytest.mark.parametrize('engine', ['chromium', 'webkit'])
@pytest.mark.parametrize('initial,changed', [('sky', 'precision'), ('precision', 'sky')])
def test_other_tab_selection_does_not_shift_page_and_reload_restores_choice(pw, server, engine, initial, changed):
    """Тема вкладки стабільна; наступне завантаження читає спільне сховище."""
    browser = getattr(pw, engine).launch()
    context = browser.new_context(viewport={'width': 390, 'height': 844}, reduced_motion='reduce')
    first, second = context.new_page(), context.new_page()
    try:
        response = first.goto(server['base'] + '/', wait_until='networkidle')
        assert response.status == 200
        csp = response.headers['content-security-policy']
        assert "script-src 'self' " in csp and "'sha256-" in csp
        assert "script-src 'self' 'unsafe-inline'" not in csp
        first.evaluate("t => localStorage.setItem('pbt-theme-preview', t)", initial)
        first.reload(wait_until='networkidle')
        second.goto(server['base'] + '/', wait_until='networkidle')
        assert second.evaluate('document.documentElement.dataset.theme') == initial
        first.wait_for_timeout(700)  # HadRecentInput в першій вкладці має минути.
        first.evaluate("""() => {
          window.__storageSeen = false;
          window.__crossTabShifts = [];
          window.addEventListener('storage', e => {
            if (e.key === 'pbt-theme-preview') window.__storageSeen = true;
          });
          window.__hasLayoutShift = PerformanceObserver.supportedEntryTypes.includes('layout-shift');
          if (window.__hasLayoutShift) new PerformanceObserver(list => {
            for (const e of list.getEntries()) if (!e.hadRecentInput) window.__crossTabShifts.push(e.value);
          }).observe({type: 'layout-shift'});
        }""")
        second.evaluate("t => localStorage.setItem('pbt-theme-preview', t)", changed)   # інша вкладка змінює спільний вибір
        first.wait_for_function('() => window.__storageSeen === true')
        first.wait_for_timeout(700)
        if engine == 'chromium':
            assert first.evaluate('window.__hasLayoutShift'), 'Chromium layout-shift observer unavailable'
        if first.evaluate('window.__hasLayoutShift'):
            shifts = first.evaluate('window.__crossTabShifts')
            assert not shifts, shifts
        assert first.evaluate('document.documentElement.dataset.theme') == initial
        assert first.evaluate("localStorage.getItem('pbt-theme-preview')") == changed
        first.reload(wait_until='networkidle')
        assert first.evaluate('document.documentElement.dataset.theme') == changed
        assert first.evaluate("document.querySelector('meta[name=theme-color]').content") == (
            "#101820" if changed == "precision" else "#040A16")
        executed = first.evaluate("""() => {
          const script = document.createElement('script');
          try { script.textContent = 'window.__unexpectedInline = true'; } catch (e) { if (e.name === 'TypeError') return false; throw e; }   // Trusted Types
          document.head.appendChild(script); script.remove();
          return window.__unexpectedInline === true;
        }""")
        assert not executed
    finally:
        context.close()
        browser.close()


@pytest.mark.parametrize("path", ["/", "/missing-page"])
def test_legacy_stored_graphite_renders_sky_and_forgets_the_old_key(browser, server, path):
    """Дефект після прибирання перемикача: відвідувач зі збереженим 'pbt-theme'='precision' застрягав у «Графіті» без
    шляху назад. Передмалювальний скрипт ігнорує старий ключ і видаляє його — тема «Сталь» уже на першому кадрі
    (dataset і колір рядка браузера до таблиць стилів), без перемикання після завантаження."""
    context = browser.new_context()
    try:
        context.add_init_script("if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1'); "
                                "localStorage.setItem('pbt-theme', 'precision'); }")
        page = context.new_page()
        seen = []
        page.on("console", lambda m: seen.append(m.text) if m.text.startswith("theme@dcl:") else None)
        page.add_init_script("document.addEventListener('DOMContentLoaded', () => console.log('theme@dcl:' + document.documentElement.dataset.theme))")
        response = page.goto(server["base"] + path, wait_until="load")
        assert response.status == (200 if path == "/" else 404)
        assert page.evaluate("document.documentElement.dataset.theme") == "sky"
        assert page.evaluate("document.querySelector('meta[name=theme-color]').content") == "#040A16"
        assert page.evaluate("localStorage.getItem('pbt-theme')") is None
        assert seen == ["theme@dcl:sky"], seen
        page.reload(wait_until="load")
        assert page.evaluate("document.documentElement.dataset.theme") == "sky"
    finally:
        context.close()

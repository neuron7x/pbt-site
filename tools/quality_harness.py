#!/usr/bin/env python3
"""Детермінований стенд двигуна якості: стан сторінки з tests/states.yaml → заморожений кадр.

Спільний для tools/visual_regress.py і tests/test_state_matrix.py. Детермінізм:
  * page.clock: Date, performance.now, setTimeout і requestAnimationFrame стоять; час рухається лише run_for;
  * Math.random — mulberry32 з фіксованим зерном; navigator.hardwareConcurrency/deviceMemory — сталі;
  * відео не вантажиться (route abort) → лишається poster; зовнішня мережа заборонена;
  * анімації й transitions — тривалість 0 (кінцевий стан), screenshot(animations='disabled');
  * deviceScaleFactor 1, locale uk-UA, timezone UTC; шрифти — лише локальні woff2, document.fonts.ready.
Дефекти для негативних контролів (INJECT) вписуються лише тут, у тестовий стенд, а не в код сайту.
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
STATES = ROOT / 'tests' / 'states.yaml'
AXE = ROOT / 'tests' / 'vendor' / 'axe.min.js'
AXE_SHA256 = 'b511cd9dec01c76f4b2ad1723b66b6db37d4c2eb4ed199076e1829d9ee7b75e3'   # tests/vendor/PROVENANCE.md
ACTION_KEYS = {'set', 'click', 'wait_for', 'scroll_to', 'offline'}

FREEZE_CSS = ('*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;'
              'animation-iteration-count:1!important;transition-duration:0s!important;transition-delay:0s!important;'
              'caret-color:transparent!important;scroll-behavior:auto!important}')

# Негативні контроли: кожен — один навмисний дефект, який відповідний гейт мусить побачити.
INJECT = {
    'shift2px': {'css': 'html{translate:2px 0!important}'},
    'color': {'css': 'h1,h2,h3,.btn{color:#ff00a8!important}'},
    'contrast': {'css': 'h1,h2{color:rgba(128,128,128,.22)!important}'},
    'edge': {'css': 'h1,h2{translate:-30px 0!important}'},
    'overlap': {'css': 'h1 + *, h2 + *{translate:0 -2em!important}'},
    'axe': {'js': "document.body.insertAdjacentHTML('afterbegin', '<img src=\"data:,\" width=\"40\" height=\"40\"><button type=\"button\"></button>')"},
}

INIT_JS = """(() => {
  let s = %d >>> 0;
  Math.random = function () {               // mulberry32
    s = (s + 0x6D2B79F5) >>> 0; let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
  Object.defineProperty(navigator, 'hardwareConcurrency', {configurable: true, value: 8});
  Object.defineProperty(navigator, 'deviceMemory', {configurable: true, value: 8});
})();"""


def load_states(path=STATES):
    """Розбір і перевірка матриці fail-closed: невідомий ключ чи дубль id — помилка, а не мовчазний пропуск."""
    spec = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    if not isinstance(spec, dict) or spec.get('version') != 1:
        raise ValueError('states: version 1 required')
    for key in ('fixed_time', 'random_seed', 'settle_ms', 'viewports', 'states'):
        if key not in spec:
            raise ValueError(f'states: missing {key}')
    ids = [s.get('id') for s in spec['states']]
    if len(ids) != len(set(ids)) or not all(isinstance(i, str) and i for i in ids):
        raise ValueError('states: ids must be unique non-empty strings')
    for st in spec['states']:
        extra = set(st) - {'id', 'path', 'actions', 'reduced_motion', 'lead_response'}
        if extra or not str(st.get('path', '')).startswith('/'):
            raise ValueError(f'states: bad state {st.get("id")}: {sorted(extra)}')
        for act in st.get('actions') or []:
            if not isinstance(act, dict) or len(act) != 1 or not set(act) <= ACTION_KEYS:
                raise ValueError(f'states: bad action in {st["id"]}: {act}')
    names = [v['name'] for v in spec['viewports']]
    if len(names) != len(set(names)):
        raise ValueError('states: viewport names must be unique')
    return spec


def axe_source():
    raw = AXE.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != AXE_SHA256:
        raise RuntimeError(f'axe vendor copy sha256 {digest} != PROVENANCE {AXE_SHA256}')
    return raw.decode('utf-8')


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


@contextmanager
def serve():
    """Незмінений server/app.py в окремому процесі: тимчасова БД і каталог стану, зовнішні канали вимкнено."""
    tmp = Path(tempfile.mkdtemp(prefix='pbt-quality-'))
    port = _free_port()
    env = {**os.environ, 'HOST': '127.0.0.1', 'PORT': str(port), 'LEAD_DB': str(tmp / 'leads.db'),
           'PBT_DATA_DIR': str(tmp), 'RATE_ANY_10MIN': '10000', 'RATE_LEAD_10MIN': '10000', 'RATE_LEAD_DAY': '10000',
           'TELEGRAM_BOT_TOKEN': '', 'LEAD_WEBHOOK_URL': '', 'DELIVERY_WORKER': '0', 'TZ': 'UTC'}
    proc = subprocess.Popen([sys.executable, str(ROOT / 'server' / 'app.py')], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f'http://127.0.0.1:{port}'
    try:
        for _ in range(100):
            try:
                urllib.request.urlopen(base + '/api/health', timeout=.5)
                break
            except Exception:  # noqa: BLE001 — сервер ще піднімається
                time.sleep(.1)
        else:
            raise RuntimeError('server did not become healthy')
        yield base
    finally:
        proc.terminate()
        proc.wait(5)


def new_page(browser, spec, viewport, base, reduced=False, inject=None):
    """Контекст із замороженими джерелами недетермінізму. inject — назва дефекту з INJECT або None."""
    ctx = browser.new_context(
        viewport={'width': viewport['width'], 'height': viewport['height']},
        device_scale_factor=1, is_mobile=bool(viewport.get('mobile')), has_touch=bool(viewport.get('mobile')),
        locale='uk-UA', timezone_id='UTC', color_scheme='light', bypass_csp=True,
        reduced_motion='reduce' if reduced else 'no-preference', service_workers='block')
    ctx.add_init_script(INIT_JS % int(spec['random_seed']))

    def guard(route):
        url = route.request.url
        if not url.startswith(base) or url.split('?')[0].endswith(('.webm', '.mp4', '.m3u8')):
            return route.abort()
        return route.continue_()
    ctx.route('**/*', guard)
    page = ctx.new_page()
    page.errors = []
    page.on('pageerror', lambda e: page.errors.append(f'pageerror: {e}'))
    t0 = datetime.fromisoformat(spec['fixed_time'].replace('Z', '+00:00'))
    page.clock.install(time=t0)
    page.clock.pause_at(t0.timestamp() * 1000 + 1000)   # порожня сторінка: стрибок нічого не запускає
    page.quality_inject = inject
    if inject is not None and inject not in INJECT:
        raise ValueError(f'unknown inject {inject}')
    return ctx, page


IMAGES_READY = """() => [...document.images].filter(i => { const r = i.getBoundingClientRect();
  return r.width > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth; })
  .every(i => i.complete)"""


def _settle(page, ms):
    page.clock.run_for(ms)
    page.evaluate('document.fonts.ready.then(() => true)')
    for _ in range(200):                       # зображення у в'юпорті: мережа й декодування — реальний час
        if page.evaluate(IMAGES_READY):
            return
        time.sleep(.05)
    raise TimeoutError('viewport images not complete')


def _wait_for(page, selector, budget_ms=20000):
    step = 100
    for _ in range(budget_ms // step):
        if page.evaluate('s => !!document.querySelector(s)', selector):
            return
        page.clock.run_for(step)
        time.sleep(.02)          # мережеві відповіді (fetch) — реальний час, не годинник сторінки
    raise TimeoutError(f'wait_for {selector!r}: not reached')


def apply_state(page, spec, state, base):
    """Перехід у стан: завантаження → заморожування → дії → кінцеве заморожування. Без дії = без змін."""
    if state.get('lead_response'):
        resp = state['lead_response']
        page.route('**/api/lead', lambda route: route.fulfill(
            status=int(resp['status']), content_type='application/json; charset=utf-8',
            body=json.dumps(resp['body'], ensure_ascii=False)))
    page.goto(base + state['path'], wait_until='networkidle')
    page.add_style_tag(content=FREEZE_CSS)
    page.evaluate("document.querySelectorAll('.rv').forEach(el => el.classList.add('is-in'))")
    _settle(page, int(spec['settle_ms']))
    for act in state.get('actions') or []:
        (kind, arg), = act.items()
        if kind == 'set':
            for sel, value in arg.items():
                page.evaluate("""([s, v]) => { const el = document.querySelector(s); if (!el) throw new Error('no ' + s);
                  el.value = v; el.dispatchEvent(new Event('input', {bubbles: true})); el.dispatchEvent(new Event('change', {bubbles: true})); }""",
                              [sel, value])
        elif kind == 'click':
            page.evaluate("s => { const el = document.querySelector(s); if (!el) throw new Error('no ' + s); el.click(); }", arg)
        elif kind == 'wait_for':
            _wait_for(page, arg)
        elif kind == 'scroll_to':
            page.evaluate("s => { const el = document.querySelector(s); if (!el) throw new Error('no ' + s); el.scrollIntoView({block: 'start'}); }", arg)
        elif kind == 'offline':
            page.context.set_offline(bool(arg))
        _settle(page, 300)
    inj = INJECT.get(page.quality_inject) if page.quality_inject else None
    if inj and 'css' in inj:
        page.add_style_tag(content=inj['css'])
    if inj and 'js' in inj:
        page.evaluate(inj['js'])
    _settle(page, int(spec['settle_ms']))
    return page


# Прапорці Chromium проти асинхронного растру: без часткового растру й «шахового» декодування зображень,
# усі стадії композитора — до кадру; анімації й прокрутка — не в окремому потоці.
CHROMIUM_ARGS = ['--font-render-hinting=none', '--force-color-profile=srgb', '--disable-gpu', '--disable-skia-runtime-opts',
                 '--disable-partial-raster', '--disable-checker-imaging', '--run-all-compositor-stages-before-draw',
                 '--disable-threaded-animation', '--disable-threaded-scrolling', '--disable-image-animation-resync']


def screenshot(page, attempts=12):
    """Кадр, що не змінюється між двома послідовними зніманнями з кроком годинника 500 мс (асинхронні observer-и,
    декодування зображень). Не стабілізувався — помилка стенду, а не випадковий кадр."""
    prev = None
    for _ in range(attempts):
        raw = page.screenshot(animations='disabled', caret='hide', scale='css', full_page=False)
        if raw == prev:
            return raw
        prev = raw
        _settle(page, 500)
    raise RuntimeError('frame did not stabilise')


def matrix(spec):
    return [(st, vp) for st in spec['states'] for vp in spec['viewports']]

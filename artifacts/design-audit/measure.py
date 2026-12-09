#!/usr/bin/env python3
"""Вимірювач дизайн-аудиту 09.12.2026 (сім масштабів) — лабораторні цифри, не польові Core Web Vitals.

Запуск: сервер на BASE (PBT_DATA_DIR=$(mktemp -d) PORT=4193 python3 server/app.py), далі
  python3 artifacts/design-audit/measure.py http://127.0.0.1:4193 <мітка> [--shots NN-назва]
Пише artifacts/design-audit/metrics-<мітка>.json; з --shots — знімки 1440×900 і 390×844 (reduced motion).
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
CARDS = ['.unit', '.tile', '.job', '.reel .proof-card', '.fact', '.geo__info', '.geo__base', '.form', '.calc',
         '.mats__note', '.request-faq details', '.channels a']

PROBE = r"""(CARDS) => {
  const vis = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0; };
  const H = innerHeight, W = innerWidth, out = {};
  const top = el => el.getBoundingClientRect().top + scrollY;
  // 1. сторінка
  const secs = [...document.querySelectorAll('main > section[id], main > .sec[id], header.hero, #top')].filter(vis);
  out.sections = [...new Set(secs)].map(s => ({ id: s.id || s.className.split(' ')[0], screens: +(s.offsetHeight / H).toFixed(2),
    pad: [parseFloat(getComputedStyle(s).paddingTop), parseFloat(getComputedStyle(s).paddingBottom)] }));
  const z = document.querySelector('#zapyt');
  out.path_to_form_screens = z ? +(top(z) / H).toFixed(2) : null;
  out.form_ctas = [...document.querySelectorAll('a[href="#zapyt"], [data-req]')].filter(vis).length;
  out.page_screens = +(document.documentElement.scrollHeight / H).toFixed(2);
  // найбільший порожній вертикальний проміжок між сусідніми видимими блоками всередині main
  const blocks = [...document.querySelectorAll('main h2, main h3, main p, main li, main figure, main form, main .btn, main img, main video, main dl, main details, main .unit, main .tile, main .job, main .fact, main .chip, main .geo__map, main .seg, main .field, main .cine__stage, main .reel')]
    .filter(vis).map(e => { const r = e.getBoundingClientRect(); return [r.top + scrollY, r.bottom + scrollY]; }).sort((a, b) => a[0] - b[0]);
  let maxGap = 0, reach = blocks.length ? blocks[0][1] : 0;
  for (const [t, b] of blocks) { if (t > reach) maxGap = Math.max(maxGap, t - reach); reach = Math.max(reach, b); }
  out.max_empty_gap_px = Math.round(maxGap);
  // 2. секція: надзаголовок→H2→лід→зміст
  out.heads = [...document.querySelectorAll('.sec-head')].filter(vis).map(h => {
    const k = h.querySelector('.kicker, .eyebrow, .sec-head__k, p:first-child'), h2 = h.querySelector('h2'), lead = h.querySelector('h2 ~ p');
    const next = h.nextElementSibling;
    const b = e => e && e.getBoundingClientRect();
    const g = (a, c) => a && c ? Math.round(b(c).top - b(a).bottom) : null;
    let perLine = null;
    if (lead && lead.firstChild) {
      const lines = {}; const walker = document.createTreeWalker(lead, NodeFilter.SHOW_TEXT);
      let n; while ((n = walker.nextNode())) for (let i = 0; i < n.length; i++) {
        const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 1); const rr = r.getClientRects()[0];
        if (rr) { const key = Math.round(rr.top); lines[key] = (lines[key] || 0) + 1; } }
      perLine = Math.max(0, ...Object.values(lines));
    }
    return { sec: (h.closest('section') || {}).id, kicker_h2: k && k !== h2 && k !== lead ? g(k, h2) : null, h2_lead: g(h2, lead),
             head_content: next ? Math.round(b(next).top - b(h).bottom) : null, lead_chars_per_line: perLine };
  });
  // 3. картки
  out.cards = {};
  for (const sel of CARDS) {
    const els = [...document.querySelectorAll(sel)].filter(vis); if (!els.length) continue;
    const s = getComputedStyle(els[0]);
    const img = els[0].querySelector('img'); const fig = img && img.parentElement;
    out.cards[sel] = { n: els.length, radius: s.borderTopLeftRadius, chamfer: s.clipPath !== 'none',
      shadow: s.boxShadow !== 'none', photo_plate: fig ? getComputedStyle(fig).backgroundColor : null };
  }
  out.card_radii = [...new Set(Object.values(out.cards).map(c => c.radius + (c.chamfer ? '+зріз' : '')))];
  out.job_icons = [...document.querySelectorAll('.job svg, .job__ic, .job i')].filter(vis).map(e => getComputedStyle(e).color + '|' + getComputedStyle(e).fill).slice(0, 4);
  // 4. кнопки
  const btns = [...document.querySelectorAll('a.btn, button.btn, .btn, button[type=submit], .job__go, .unit__estimate, .unit__pass, .chip')].filter(vis);
  out.buttons = btns.map(b => ({ c: b.className.split(' ').slice(0, 2).join('.'), h: Math.round(b.getBoundingClientRect().height), w: Math.round(b.getBoundingClientRect().width) }));
  out.button_heights = [...new Set(out.buttons.map(b => b.h))].sort((a, b) => a - b);
  out.buttons_below_44 = out.buttons.filter(b => b.h < 44 && !/chip|estimate|pass/.test(b.c)).length;
  out.targets_below_24 = out.buttons.filter(b => b.h < 24 || b.w < 24).map(b => b.c + ':' + b.h);
  const hb = [...document.querySelectorAll('.hero .row .btn')].filter(vis).map(b => Math.round(b.getBoundingClientRect().width));
  out.hero_cta_widths = hb;
  // 5. типографіка + 6. токени
  const sizes = new Set(), colors = new Set(), shadows = new Set(), spaces = new Set(); let small = [];
  for (const el of document.querySelectorAll('body *')) {
    if (!vis(el)) continue; const s = getComputedStyle(el);
    const ownText = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (ownText) { sizes.add(s.fontSize); if (parseFloat(s.fontSize) < 12) small.push((el.className && el.className.baseVal === undefined ? el.className : el.tagName).toString().split(' ')[0] + ' ' + s.fontSize); }
    for (const p of ['color', 'backgroundColor', 'borderTopColor']) if (!/rgba\([^)]*, 0\)/.test(s[p])) colors.add(s[p]);
    if (s.boxShadow !== 'none') shadows.add(s.boxShadow);
    for (const p of ['paddingTop', 'paddingLeft', 'marginTop', 'marginBottom', 'rowGap', 'columnGap']) if (parseFloat(s[p]) > 0) spaces.add(Math.round(parseFloat(s[p])));
  }
  out.font_sizes = [...sizes].map(parseFloat).sort((a, b) => a - b);
  out.min_font_px = out.font_sizes[0];
  out.text_below_12 = [...new Set(small)];
  out.unique_colors = colors.size; out.unique_shadows = shadows.size; out.unique_spacings = spaces.size;
  // 7. переповнення
  out.h_overflow = document.documentElement.scrollWidth > innerWidth;
  out.overflowing = [...document.querySelectorAll('body *')].filter(e => { if (!vis(e) || e.closest('.track, .gauge, [aria-hidden=true]')) return false; const r = e.getBoundingClientRect(); return r.right > W + 1 || r.left < -1; })
    .slice(0, 8).map(e => e.tagName.toLowerCase() + '.' + String(e.className).split(' ')[0]);
  out.style_attrs_in_html = null;
  return out;
}"""

COVER = r"""async () => {
  // частка позицій прокрутки (крок — пів екрана), де у в'юпорті видно дію, що веде до заявки
  const H = innerHeight, max = document.documentElement.scrollHeight - H; let hit = 0, n = 0;
  for (let y = 0; y <= max; y += H / 2) {
    window.scrollTo(0, y); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r))); n++;
    const ok = [...document.querySelectorAll('a[href="#zapyt"], [data-req], a[href^="tel:"]')].some(e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
      return r.width > 0 && r.bottom > 0 && r.top < H && s.visibility !== 'hidden' && +s.opacity > .5; });
    if (ok) hit++;
  }
  window.scrollTo(0, 0); return +(hit / n).toFixed(2);
}"""

PERF = r"""() => new Promise(res => {
  let lcp = 0, lcpEl = '', tbt = 0;
  new PerformanceObserver(l => { for (const e of l.getEntries()) { lcp = e.startTime; lcpEl = e.element ? e.element.tagName + '#' + (e.element.id || '') + '.' + String(e.element.className).split(' ')[0] : ''; } }).observe({ type: 'largest-contentful-paint', buffered: true });
  new PerformanceObserver(l => { for (const e of l.getEntries()) tbt += Math.max(0, e.duration - 50); }).observe({ type: 'longtask', buffered: true });
  setTimeout(() => res({ lcp_ms: Math.round(lcp), lcp_el: lcpEl, tbt_ms: Math.round(tbt) }), 6000);
})"""


def contrast_min(page):
    """Мінімальний контраст тексту від axe (правило color-contrast; ті самі дані, що в тестах WCAG)."""
    axe = Path(__file__).resolve().parents[2] / 'tests' / 'vendor'
    for p in [*axe.glob('axe*.js'), *Path(__file__).resolve().parents[2].glob('tools/js/node_modules/axe-core/axe.min.js')]:
        page.add_script_tag(path=str(p))
        break
    else:
        return None
    return page.evaluate("""async () => { const r = await axe.run(document, { runOnly: ['color-contrast'], resultTypes: ['violations', 'passes'] });
      let min = 99; for (const g of [...r.passes, ...r.violations]) for (const n of g.nodes) for (const c of [...n.any, ...n.all]) if (c.data && c.data.contrastRatio) min = Math.min(min, c.data.contrastRatio);
      return { min_contrast: min === 99 ? null : +min.toFixed(2), contrast_violations: r.violations.reduce((a, g) => a + g.nodes.length, 0) }; }""")


def main():
    base, label = sys.argv[1], sys.argv[2]
    shots = sys.argv[sys.argv.index('--shots') + 1] if '--shots' in sys.argv else None
    res = {}
    html = (Path(__file__).resolve().parents[2] / 'web' / 'index.html').read_text(encoding='utf-8')
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for name, w, h, mob in (('1440', 1440, 900, False), ('390', 390, 844, True), ('320', 320, 640, True)):
            ctx = b.new_context(viewport={'width': w, 'height': h}, is_mobile=mob, has_touch=mob, reduced_motion='reduce', device_scale_factor=1, bypass_csp=True)
            pg = ctx.new_page(); pg.goto(base + '/', wait_until='networkidle'); pg.wait_for_timeout(600)
            pg.evaluate("document.fonts.ready")
            r = pg.evaluate(PROBE, CARDS)
            r['cta_coverage'] = pg.evaluate(COVER)
            r.update(contrast_min(pg) or {})
            if shots and name != '320':
                pg.screenshot(path=str(OUT / f'{shots}-{name}.png'), full_page=False)
                pg.evaluate("document.querySelector('#tekhnika') && document.querySelector('#tekhnika').scrollIntoView()"); pg.wait_for_timeout(300)
                pg.screenshot(path=str(OUT / f'{shots}-{name}-tekhnika.png'))
            res[name] = r
            ctx.close()
        # продуктивність: телефон, CPU ×4, мережа ≈ 4G (лабораторний проксі Lighthouse, не поле)
        ctx = b.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, has_touch=True)
        pg = ctx.new_page(); cdp = ctx.new_cdp_session(pg)
        cdp.send('Emulation.setCPUThrottlingRate', {'rate': 4})
        cdp.send('Network.enable'); cdp.send('Network.emulateNetworkConditions', {'offline': False, 'latency': 150, 'downloadThroughput': 1.6e6 / 8 * 1.0 * 1, 'uploadThroughput': 750e3 / 8})
        pg.goto(base + '/', wait_until='commit')
        res['perf_mobile_4g_cpu4'] = pg.evaluate(PERF)
        ctx.close(); b.close()
    res['style_attrs_in_html'] = html.count(' style="')
    (OUT / f'metrics-{label}.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
    s = res['390']; d = res['1440']
    print(json.dumps({'label': label, 'page_screens_1440': d['page_screens'], 'path_to_form_1440': d['path_to_form_screens'],
                      'max_gap_1440': d['max_empty_gap_px'], 'card_radii': d['card_radii'], 'btn_heights_390': s['button_heights'],
                      'hero_cta_w_390': s['hero_cta_widths'], 'min_font': min(d['min_font_px'], s['min_font_px']),
                      'below12': d['text_below_12'][:6], 'fonts_n': len(d['font_sizes']), 'colors': d['unique_colors'], 'shadows': d['unique_shadows'],
                      'spaces': d['unique_spacings'], 'min_contrast': d.get('min_contrast'), 'overflow_390': s['h_overflow'], 'overflow_320': res['320']['h_overflow'],
                      'perf': res['perf_mobile_4g_cpu4'], 'style_attrs': res['style_attrs_in_html']}, ensure_ascii=False))


if __name__ == '__main__':
    main()

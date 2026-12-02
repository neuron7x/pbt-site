/* Двигун якості: геометричні й колірні інваріанти видимого тексту (tests/test_state_matrix.py).
 * Вхід — нічого; вихід — {contrast, edge, overlap, stats}. Оцінюються лише текстові вузли, які реально намальовані:
 * checkVisibility (display/visibility/opacity), ненульова площа після обрізання предками з overflow ≠ visible.
 *  contrast — WCAG 2.x: колір тексту з альфою, накладений на ЕФЕКТИВНЕ тло: обхід предків від тексту вгору,
 *             композиція напівпрозорих background-color і градієнтів до непрозорого шару. Вертикальний linear-gradient
 *             береться в точці середини рядка; інші градієнти — найгірша з усіх зупинок. Шум feTurbulence (svg) —
 *             прозорий. Растрове зображення на шляху = тло невідоме (stats.image_bg, не оцінюється; без медіани пікселів).
 *  edge     — кожен рядок тексту, не обрізаний контейнером прокрутки, стоїть ≥ 12 px від лівого й правого краю в'юпорта.
 *  overlap  — рядки тексту різних елементів одного шару (fixed/sticky/top-layer — окремі шари) не перетинаються;
 *             рядок звужено по вертикалі на 20 % висоти з кожного боку (внутрішній інтерліньяж шрифту — не перекриття).
 */
(() => {
  const EDGE = 12;
  const vw = document.documentElement.clientWidth;
  const cv = document.createElement('canvas'); cv.width = cv.height = 1;
  const cx = cv.getContext('2d', {willReadFrequently: true});
  const rgba = (css) => {          // будь-який обчислений колір (rgb/oklch/color()) → sRGB 8 біт + альфа
    cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = css; cx.fillRect(0, 0, 1, 1);
    const d = cx.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255];
  };
  const over = (top, bottom) => {  // top з альфою над непрозорим bottom
    const a = top[3]; return [0, 1, 2].map(i => top[i] * a + bottom[i] * (1 - a)).concat(1);
  };
  const lum = (c) => {
    const f = (v) => { v /= 255; return v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]);
  };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const label = (el) => {
    let s = el.tagName.toLowerCase(); if (el.id) s += '#' + el.id;
    if (el.classList.length) s += '.' + [...el.classList].slice(0, 2).join('.'); return s;
  };

  const splitTop = (s) => {        // розбити за комами верхнього рівня
    const out = []; let depth = 0, cur = '';
    for (const ch of s) { if (ch === '(') depth++; if (ch === ')') depth--; if (ch === ',' && depth === 0) { out.push(cur.trim()); cur = ''; } else cur += ch; }
    if (cur.trim()) out.push(cur.trim()); return out;
  };
  const NOISE = /^url\("data:image\/svg\+xml[^"]*feTurbulence/;
  function gradientColors(layer, el, y) {   // кольори градієнта в точці y тексту (вертикальний) або всі зупинки (інший)
    const m = layer.match(/^(repeating-)?(linear|radial|conic)-gradient\((.*)\)$/s); if (!m) return null;
    let args = splitTop(m[3]), t = null;
    const first = args[0];
    const isColor = (a) => /^(rgba?|hsla?|color|oklab|oklch|lab|lch|hwb)\(|^#|^[a-z]+(\s|$)/i.test(a) && !/^(to |at |from |in |circle|ellipse|closest|farthest|[-\d.]+(deg|turn|rad|grad))/i.test(a);
    if (!isColor(first)) args = args.slice(1);
    if (m[2] === 'linear' && !m[1]) {
      const r = el.getBoundingClientRect(), f = Math.min(1, Math.max(0, (y - r.top) / Math.max(1, r.height)));
      if (isColor(first) || /^(to bottom|180deg)$/.test(first)) t = f; else if (/^(to top|0deg)$/.test(first)) t = 1 - f;
    }
    const stops = args.map((a, i) => {
      const fn = a.match(/^((?:rgba?|hsla?|color|oklab|oklch|lab|lch|hwb)\([^)]*\)|#[0-9a-f]+|[a-z]+)\s*([-\d.]+%)?/i);
      if (!fn) return null;
      return {c: rgba(fn[1]), p: fn[2] ? parseFloat(fn[2]) / 100 : (args.length > 1 ? i / (args.length - 1) : 0)};
    });
    if (stops.some(x => !x)) return null;
    if (t === null) return stops.map(x => x.c);
    for (let i = 1; i < stops.length; i++) stops[i].p = Math.max(stops[i].p, stops[i - 1].p);
    if (t <= stops[0].p) return [stops[0].c];
    for (let i = 1; i < stops.length; i++) if (t <= stops[i].p) {
      const a = stops[i - 1], b = stops[i], k = (t - a.p) / Math.max(1e-6, b.p - a.p);
      return [[0, 1, 2, 3].map(j => a.c[j] + (b.c[j] - a.c[j]) * k)];
    }
    return [stops[stops.length - 1].c];
  }
  function background(el, y) {     // ефективне тло: шари від тексту вниз до першого непрозорого; кілька кандидатів = найгірший
    const layers = [];
    for (let n = el; n; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.backgroundImage && cs.backgroundImage !== 'none') {
        for (const layer of splitTop(cs.backgroundImage)) {
          if (NOISE.test(layer)) continue;                       // шум-текстура feTurbulence: вважається прозорою
          const cols = gradientColors(layer, n, y);
          if (!cols) return null;                                // растрове зображення: тло невідоме
          layers.push(cols);
        }
      }
      const c = rgba(cs.backgroundColor);
      if (c[3] > 0) layers.push([c]);
      if (layers.length && layers[layers.length - 1].every(x => x[3] >= 0.999)) break;
    }
    let acc = [[255, 255, 255, 1]];  // полотно браузера
    for (let i = layers.length - 1; i >= 0; i--) {
      const next = new Map();
      for (const top of layers[i]) for (const below of acc) { const v = over(top, below); next.set(v.map(Math.round).join(','), v); }
      acc = [...next.values()].slice(0, 64);
    }
    return acc;
  }
  function layerOf(el) {           // шар композиції: найближчий fixed/sticky предок або діалог верхнього шару
    for (let n = el; n; n = n.parentElement) {
      if (n.matches('dialog[open]')) return n;
      const p = getComputedStyle(n).position; if (p === 'fixed' || p === 'sticky') return n;
    }
    return document.documentElement;
  }
  function clipOf(el) {            // перетин прямокутників предків, що обрізають вміст
    let box = {l: -Infinity, t: -Infinity, r: Infinity, b: Infinity}, narrowed = false;
    for (let n = el.parentElement; n && n !== document.documentElement; n = n.parentElement) {
      const cs = getComputedStyle(n);
      if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible' || cs.contain.includes('paint')) {
        const r = n.getBoundingClientRect();
        box = {l: Math.max(box.l, r.left), t: Math.max(box.t, r.top), r: Math.min(box.r, r.right), b: Math.min(box.b, r.bottom)};
        if (/auto|scroll/.test(cs.overflowX) && n.scrollWidth > n.clientWidth + 1) narrowed = true;   // горизонтальний скролер: краї в'юпорта його тексту не стосуються
      }
    }
    return {box, narrowed};
  }

  const out = {contrast: [], edge: [], overlap: [], stats: {text_nodes: 0, contrast_checked: 0, gradient_worst_case: 0, image_bg: 0, invisible: 0, clipped: 0}};
  const lines = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = walker.nextNode(); t; t = walker.nextNode()) {
    if (!t.data.trim()) continue;
    const el = t.parentElement; if (!el || el.closest('script,style,noscript,template')) continue;
    if (!el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) continue;
    const range = document.createRange(); range.selectNodeContents(t);
    const {box, narrowed} = clipOf(el);
    const rects = [...range.getClientRects()].map(r => {
      const v = {l: Math.max(r.left, box.l), t: Math.max(r.top, box.t), r: Math.min(r.right, box.r), b: Math.min(r.bottom, box.b)};
      return {full: r, v, cut: v.l > r.left + 0.5 || v.r < r.right - 0.5};
    }).filter(x => x.full.width > 1 && x.full.height > 1 && x.v.r - x.v.l > 1 && x.v.b - x.v.t > 1);
    if (!rects.length) { out.stats.clipped++; continue; }
    out.stats.text_nodes++;
    const text = t.data.trim().slice(0, 40);
    const layer = layerOf(el);
    for (const x of rects) {
      if (x.v.r <= 0 || x.v.l >= vw) continue;                      // поза в'юпортом (skip-посилання тощо)
      if (!narrowed && (x.v.l < EDGE - 0.5 || x.v.r > vw - EDGE + 0.5))
        out.edge.push({el: label(el), text, left: +x.v.l.toFixed(1), right: +(vw - x.v.r).toFixed(1)});
      const h = x.v.b - x.v.t;
      lines.push({el, layer, text, l: x.v.l, r: x.v.r, t: x.v.t + h * 0.2, b: x.v.b - h * 0.2});
    }
    if (el.closest('[aria-hidden="true"]')) continue;                 // декоративний текст: WCAG 1.4.3 виняток
    const mid = rects[0].v.t + (rects[0].v.b - rects[0].v.t) / 2;
    const cs = getComputedStyle(el);
    // Колір фарбування гліфів: -webkit-text-fill-color (перекриває color). background-clip:text — гліфи фарбує
    // власне тло елемента, тож воно стає кольором тексту, а тло шукається від батька.
    let fgs = [rgba(cs.webkitTextFillColor || cs.color)], from = el;
    if (/text/.test(cs.backgroundClip) || /text/.test(cs.webkitBackgroundClip || '')) {
      const own = cs.backgroundImage !== 'none' ? gradientColors(splitTop(cs.backgroundImage)[0], el, mid) : null;
      const base = rgba(cs.backgroundColor);
      fgs = own ? own.map(c => (c[3] < 1 && base[3] > 0) ? over(c, base) : c) : (base[3] > 0 ? [base] : null);
      if (!fgs) { out.stats.image_bg++; continue; }
      from = el.parentElement;
    }
    if (fgs.every(c => c[3] === 0)) { out.stats.invisible++; continue; }
    const bgs = background(from, mid);
    if (!bgs) { out.stats.image_bg++; continue; }
    let op = 1; for (let n = el; n; n = n.parentElement) op *= parseFloat(getComputedStyle(n).opacity);
    const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight, 10) >= 700;
    const need = (size >= 24 || (bold && size >= 18.66)) ? 3 : 4.5;
    let worst = null;
    for (const raw of fgs) for (const bg of bgs) {
      const got = ratio(over([raw[0], raw[1], raw[2], raw[3] * op], bg), bg);
      if (!worst || got < worst.got) worst = {got, bg};
    }
    out.stats.contrast_checked++;
    if (bgs.length > 1) out.stats.gradient_worst_case++;
    if (worst.got + 1e-6 < need) out.contrast.push({el: label(el), text, ratio: +worst.got.toFixed(2), need, fg: cs.webkitTextFillColor || cs.color, bg: `rgb(${worst.bg.slice(0, 3).map(Math.round)})`});
  }
  lines.sort((a, b) => a.t - b.t);
  for (let i = 0; i < lines.length; i++) {
    const a = lines[i];
    for (let j = i + 1; j < lines.length && lines[j].t < a.b; j++) {
      const b = lines[j];
      if (a.el === b.el || a.layer !== b.layer) continue;
      const w = Math.min(a.r, b.r) - Math.max(a.l, b.l), h = Math.min(a.b, b.b) - Math.max(a.t, b.t);
      if (w > 1 && h > 1) out.overlap.push({a: label(a.el), at: a.text, b: label(b.el), bt: b.text, w: +w.toFixed(1), h: +h.toFixed(1)});
      if (out.overlap.length > 50) break;
    }
  }
  return out;
})()

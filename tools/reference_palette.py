#!/usr/bin/env python3
"""Синя тема «Еталон» — кольори інтерфейсу беруться прямо з еталонного зображення власника (02.12.2026).

Еталон: docs/design/blue-reference-20261202.jpeg (sha256 закріплено нижче). Модель:
  1. Кожна роль — середній колір квадрата 49×49 px навколо закріпленої точки (частка ширини, частка висоти) еталона.
  2. Слово власника 02.12: «там де темніший відтінок темної сторони зображення зроби трішки світліше» —
     ролі зі світлістю OKLab L < LIFT_TO отримують ΔL = LIFT_MAX·(1 − L/LIFT_TO); відтінок і хрома лишаються з еталона.
  3. Світлі поверхні (день) — розбілення ролі «промінь» в OKLab до заданої світлості з тим самим відтінком.
Результат — блок CSS між маркерами в web/css/site.css (тема «Сталь», тобто sky); він іде ПІСЛЯ шару «Атмосфера»
й перевизначає лише токени поверхонь і кольори інтерфейсу. Відео, «Масштаб», фото, гусениця, кран, лого — не зачіпаються.
Запуск: python3 tools/reference_palette.py [--write|--check]
"""
from __future__ import annotations

import hashlib
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from sky import contrast, enc, hexc, lin_to_oklab, oklab_to_lin  # noqa: E402

REF = ROOT / 'docs' / 'design' / 'blue-reference-20261202.jpeg'
REF_SHA256 = '31fd0c80ef6a33278b34e3fa6d83b301c37d100e74b9e780d02012d9cb089b39'
CSS = ROOT / 'web' / 'css' / 'site.css'
BEGIN, END = '/* ref:begin — згенеровано tools/reference_palette.py, руками не правити */', '/* ref:end */'
P = ':is(:root[data-theme="sky"],:root:not([data-theme]))'

# роль → (x, y) частки еталона; порядок — від темної сторони до світла
POINTS = {
    'void':   (0.08, 0.50),   # найтемніша ліва сторона
    'night':  (0.30, 0.50),
    'indigo': (0.47, 0.50),
    'royal':  (0.60, 0.62),
    'cobalt': (0.47, 0.95),
    'rim':    (0.995, 0.45),
    'azure':  (0.70, 0.95),
    'ray':    (0.78, 0.32),
    'glow':   (0.84, 0.15),   # блакитне світіння правого верхнього кута
}
HALF = 24                    # квадрат 49×49 px оригіналу
LIFT_TO, LIFT_MAX = 0.50, 0.12   # 02.12 власник: «синій світліший»
HUE_MAX = 246       # ° OKLab: на дисплеї власника синій зсувається у фіолет (рендер #16266A → знімок #2A0F6E); 02.12: «синіший»
DAY = [('day-0', 0.968, 0.030), ('day-1', 0.945, 0.048), ('day-2', 0.918, 0.064), ('day-3', 0.890, 0.078)]   # (роль, L, хрома)
TEXT_LIGHT = {'ink': '#08142A', 'ink-2': '#2A3A55', 'ink-3': '#3A4B6B'}    # текст на дні (чинні токени, не змінюються)
TEXT_DEEP = {'white': '#FFFFFF', 'lead': '#E6EEFB'}                         # текст на ночі


def dec(v):
    v /= 255
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def sample():
    data = REF.read_bytes()
    if hashlib.sha256(data).hexdigest() != REF_SHA256:
        sys.exit(f'еталон {REF} змінено: sha256 не збігається')
    from PIL import Image
    im = Image.open(REF).convert('RGB')
    w, h = im.size
    out = {}
    for role, (fx, fy) in POINTS.items():
        cx, cy = min(max(round(fx * w), HALF), w - HALF - 1), min(max(round(fy * h), HALF), h - HALF - 1)
        raw = im.crop((cx - HALF, cy - HALF, cx + HALF + 1, cy + HALF + 1)).tobytes()
        n = len(raw) // 3
        lin = tuple(sum(dec(v) for v in raw[i::3]) / n for i in range(3))   # усереднення в лінійному світлі
        out[role] = lin
    return out, (w, h)


def lab_of(lin):
    return lin_to_oklab(lin)


def to_hex(lab):
    return hexc(tuple(enc(v) for v in oklab_to_lin(lab)))


def lift(lab):
    L, a, b = lab
    h, c = math.radians(min(math.degrees(math.atan2(b, a)) % 360, HUE_MAX)), math.hypot(a, b)
    return (L + LIFT_MAX * max(0.0, 1 - L / LIFT_TO), c * math.cos(h), c * math.sin(h))


def palette():
    raw, size = sample()
    roles = {}
    for role, lin in raw.items():
        lab = lab_of(lin)
        out = lift(lab)
        roles[role] = {'raw': to_hex(lab), 'raw_L': lab[0], 'hex': to_hex(out), 'L': out[0],
                       'hue': math.degrees(math.atan2(out[2], out[1])) % 360, 'c': math.hypot(out[1], out[2])}
    g = lab_of(raw['ray'])         # відтінок дня — «промінь» еталона: блакитний без зсуву в бірюзу
    hue = math.atan2(g[2], g[1])
    day = {}
    for role, L, c in DAY:
        day[role] = to_hex((L, c * math.cos(hue), c * math.sin(hue)))
    return {'size': size, 'roles': roles, 'day': day}


def rgba(hexs, a):
    r, g, b = (int(hexs[i:i + 2], 16) for i in (1, 3, 5))
    return f'rgba({r},{g},{b},{a:g})'


def css_block(p):
    r = {k: v['hex'] for k, v in p['roles'].items()}
    d = p['day']
    tok = [
        f"--r-void:{r['void']}", f"--r-night:{r['night']}", f"--r-indigo:{r['indigo']}", f"--r-royal:{r['royal']}",
        f"--r-cobalt:{r['cobalt']}", f"--r-rim:{r['rim']}", f"--r-azure:{r['azure']}", f"--r-ray:{r['ray']}", f"--r-glow:{r['glow']}",
        *(f'--r-{k}:{v}' for k, v in d.items()),
        # ніч = композиція еталона: темна ліва сторона → індиго → королівський синій, світіння в правому верхньому полі
        f"--a-night:linear-gradient(100deg,{r['void']} 0%,{r['night']} 30%,{r['indigo']} 54%,{r['royal']} 78%,{r['cobalt']} 100%)",
        f"--a-royal:linear-gradient(100deg,{r['night']} 0%,{r['indigo']} 40%,{r['royal']} 72%,{r['cobalt']} 100%)",
        f"--a-aurora:radial-gradient(38% 46% at 100% 0%,{rgba(r['glow'], .55)},{rgba(r['ray'], .28)} 42%,{rgba(r['azure'], 0)} 78%),"
        f"radial-gradient(46% 34% at 74% 100%,{rgba(r['azure'], .42)},{rgba(r['azure'], 0)} 74%)",
        f"--a-vignette:linear-gradient(90deg,{rgba(r['void'], .35)},{rgba(r['void'], 0)} 30%)",
        f"--a-limb-cap:linear-gradient(180deg,{r['night']} 0%,{rgba(r['indigo'], .3)} 32%,transparent 100%)",
        f"--a-grid-d:linear-gradient({rgba(r['glow'], .035)} 1px,transparent 1px),linear-gradient(90deg,{rgba(r['glow'], .035)} 1px,transparent 1px)",
        f"--a-grid-l:linear-gradient({rgba(r['royal'], .07)} 1px,transparent 1px),linear-gradient(90deg,{rgba(r['royal'], .07)} 1px,transparent 1px)",
        f"--a-sun:radial-gradient(44% 40% at 100% 0%,{rgba(r['glow'], .5)},{rgba(r['glow'], 0)} 72%),radial-gradient(40% 30% at 0% 70%,{rgba(r['azure'], .12)},{rgba(r['azure'], 0)} 70%)",
        f"--a-dusk:linear-gradient(0deg,{rgba(r['royal'], .12)},{rgba(r['royal'], 0)})",
        f"--a-rise:{d['day-1']}",
        # «вода» (поля, сегменти, список областей) — ті самі розбілення світіння еталона
        f"--w-ice-0:{d['day-0']}", f"--w-ice:{d['day-1']}", f"--w-ice-2:{d['day-2']}", f"--w-pool:{d['day-3']}",
        f"--w-deep:{r['night']}", f"--w-abyss:{r['void']}",
    ]
    sky = f"linear-gradient(180deg,{d['day-2']} 0,{d['day-2']} var(--a-limb-h),{d['day-1']} 24%,{d['day-0']} 50%,{d['day-1']} 74%,{d['day-3']} 100%)"
    lines = [BEGIN,
             f"/* еталон {REF.name} {p['size'][0]}×{p['size'][1]}, sha256 {REF_SHA256[:16]}…; підйом темного: ΔL ≤ {LIFT_MAX} при L < {LIFT_TO} */"]
    lines += [f"/* {k:6} еталон {v['raw']} → {v['hex']} (L {v['raw_L']:.3f} → {v['L']:.3f}, h {v['hue']:.0f}°) */" for k, v in p['roles'].items()]
    lines.append(P + '{' + ';'.join(tok) + '}')
    lines.append(f"{P} :is(#roboty,#cina,#materialy,#geo){{--a-sky:{sky};--a-zenith:{d['day-2']}}}")
    lines.append(END)
    return '\n'.join(lines)


def audit(p):
    bad = []
    roles = p['roles']
    order = list(POINTS)
    for k, v in roles.items():
        if not 225 <= v['hue'] <= HUE_MAX + 1e-6:
            bad.append(f'{k}: відтінок {v["hue"]:.0f}° поза синім сектором OKLab 225…{HUE_MAX}')
        if v['L'] < v['raw_L'] - 1e-9:
            bad.append(f'{k}: підйом затемнив колір')
    if not roles['void']['L'] > roles['void']['raw_L'] + 0.02:
        bad.append('void: найтемніше не підняте')
    if min(roles, key=lambda k: roles[k]['L']) != 'void':
        bad.append('void перестав бути найтемнішим — підйом зламав порядок')
    if roles['glow']['L'] != max(v['L'] for v in roles.values()):
        bad.append('glow не найсвітліше')
    for s in p['day'].values():
        for name, col in TEXT_LIGHT.items():
            if contrast(col, s) < 4.5:
                bad.append(f'день {s}: {name} {contrast(col, s):.2f} < 4.5')
        if contrast(roles['royal']['hex'], s) < 4.5:
            bad.append(f'день {s}: акцент royal < 4.5')
    for k in ('void', 'night', 'indigo', 'royal', 'cobalt'):
        for name, col in TEXT_DEEP.items():
            if contrast(col, roles[k]['hex']) < 4.5:
                bad.append(f'ніч {k} {roles[k]["hex"]}: {name} {contrast(col, roles[k]["hex"]):.2f} < 4.5')
    assert order[0] == 'void'
    return bad


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    p = palette(); block = css_block(p); bad = audit(p)
    for k, v in p['roles'].items():
        print(f"{k:7} {v['raw']} → {v['hex']}  L {v['raw_L']:.3f}→{v['L']:.3f}  h{v['hue']:.0f} c{v['c']:.3f}")
    print('день  ' + '  '.join(f'{k} {v}' for k, v in p['day'].items()))
    for b in bad:
        print('ПОРУШЕННЯ:', b)
    if '--write' in sys.argv or '--check' in sys.argv:
        s = CSS.read_text(encoding='utf-8')
        if s.count(BEGIN) != 1 or s.count(END) != 1:
            sys.exit('у site.css немає рівно однієї пари маркерів ref')
        a, b = s.index(BEGIN), s.index(END) + len(END)
        if '--check' in sys.argv:
            if s[a:b] != block or bad:
                sys.exit('блок ref у site.css не відповідає tools/reference_palette.py — запустіть --write')
        else:
            if bad:
                sys.exit('палітра не пройшла перевірку — не записано')
            CSS.write_text(s[:a] + block + s[b:], encoding='utf-8')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()

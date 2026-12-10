#!/usr/bin/env python3
"""Шкала вильоту стріли — дуга секцій як діаграма робочої зони екскаватора (10.12.2026).

Технічна документація екскаватора містить діаграму робочої зони: концентричні дуги вильоту з поділками. Дуга праворуч
угорі кожної секції (раніше — гладке кільце radial-gradient у CSS) стає такою шкалою: лінія вильоту, поділки
через 2,5° і довгі — через 15°, пунктир межі зони всередині. Тон — той самий синій контур (#96AAEB) і ореол
(#0F46CE), що й у колишнього кільця; білого немає (власник: «білі лінії — ляпи»).

Геометрія: viewBox −100…100, центр (0, 0) = центр кола в CSS (calc(100% + 140px), −140px), радіус 100 =
min(36vw, 520px). Лінія вильоту на r = 96,6 — там, де стояла лінія старого кільця (96,2–98,4 % радіуса).
Видима частина — нижня ліва чверть (центр поза секцією праворуч угорі), тож поділки лише на 84°…186°.
Лінії — vector-effect: non-scaling-stroke: товщина 1 px за будь-якого розміру дуги, без розмитих півпікселів.

Файл — зображення (бюджет image, не critical): у CSS лише url(…).
  python3 tools/reach.py --write   — записати web/media/deco/reach.svg
  python3 tools/reach.py --check   — вихід 1, якщо файл відстав від генератора
"""
import sys
from math import cos, sin, radians
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / 'web' / 'media' / 'deco' / 'reach.svg'
R_LINE, R_HALO, R_ZONE = 96.6, 97.6, 88.0
STEP, MAJOR = 2.5, 15                 # поділки, градуси
TICK, TICK_MAJOR = 1.8, 5.4           # довжина поділки в одиницях радіуса (від лінії всередину)
SPAN = (82.5, 187.5)                  # видимий сектор, кут від +x за годинниковою (y донизу); кратний STEP


def ticks():
    out = []
    for k in range(round(SPAN[0] / STEP), round(SPAN[1] / STEP) + 1):   # цілий індекс: без накопичення похибки
        a = k * STEP
        major = a % MAJOR == 0
        r0 = R_LINE - (TICK_MAJOR if major else TICK)
        c, s = cos(radians(a)), sin(radians(a))
        out.append((major, f'M{r0 * c:.2f} {r0 * s:.2f}L{R_LINE * c:.2f} {R_LINE * s:.2f}'))
    return out


def svg():
    t = ticks()
    minor = ''.join(d for m, d in t if not m)
    major = ''.join(d for m, d in t if m)
    ns = ' vector-effect="non-scaling-stroke"'
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-100 -100 200 200" fill="none">'
            f'<circle r="{R_HALO}" stroke="#0F46CE" stroke-opacity=".18" stroke-width="1.8"/>'
            f'<circle r="{R_ZONE}" stroke="#96AAEB" stroke-opacity=".28" stroke-width=".25" stroke-dasharray=".6 1.8"/>'
            f'<circle r="{R_LINE}" stroke="#96AAEB" stroke-opacity=".55"{ns}/>'
            f'<path d="{minor}" stroke="#96AAEB" stroke-opacity=".42"{ns}/>'
            f'<path d="{major}" stroke="#AFC2F5" stroke-opacity=".85"{ns}/>'
            '</svg>\n')


def main(argv):
    body = svg()
    if '--write' in argv:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(body, encoding='utf-8')
        return 0
    if '--check' in argv:
        ok = OUT.is_file() and OUT.read_text(encoding='utf-8') == body
        print('reach: OK' if ok else 'reach: файл відстав від генератора (python3 tools/reach.py --write)')
        return 0 if ok else 1
    sys.stdout.write(body)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

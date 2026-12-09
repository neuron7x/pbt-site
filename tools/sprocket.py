#!/usr/bin/env python3
"""Зірочка гусениці (провідне колесо) — геометрія з кінематики, а не з картинки.

Крок траків PITCH = 16 px (web/js/physics.js), повний оберт = 144 px шляху стрічки (web/js/site.js) →
зубів N = 144 / 16 = 9: кожен зуб входить рівно в один проміжок між пальцями траків, без прослизання.
Профіль: плаский зрізаний верх зуба, бокові грані, між зубами — кругле гніздо під втулку пальця.
Тіло литої сталі: обід, заглиблене полотно, 9 болтів маточини (сегментна зірочка кріпиться до бортового
редуктора), купол маточини. Обертається лише геометрія (<g class="rot">); світло — нерухоме
(ключове зверху-зліва), тому відблиск не крутиться разом із колесом, як у справжнього металу.
Матеріали (рішення власника 09.12.2026, вечір — «сталева, бронзова, реалістична»): зуби, обід і полотно — гартована
сталь (темна, з відполірованими контактом вершинами); кришка підшипникового вузла маточини — бронза, у центрі —
латунна маслянка: так зроблено справжні бортові вузли, і тепла бронза в'яже зірочку з золотою гусеницею.
Вивід: python3 tools/sprocket.py → SVG-розмітка для web/index.html (між маркерами sprocket:begin/end).
"""
from math import cos, sin, pi, radians

N = 9                     # 144 / PITCH(16)
C = 50                    # центр у viewBox 0 0 100 100
R_TIP, R_ROOT = 48, 35    # радіус вершин зубів і дна гнізд (глибокі гнізда — масивний «рубаний» зуб)
R_SEAT = 7.8              # радіус гнізда під втулку пальця
TIP_HALF = 6.5            # півширина вершини зуба, градуси
BASE_HALF = 17.5          # півширина основи зуба, градуси
CH = 2.2                  # фаска вершини, одиниці viewBox
BULGE = -1.4              # увігнута бокова грань (робочий профіль зуба зірочки), одиниці viewBox


def pol(r, a):
    a = radians(a - 90)
    return C + r * cos(a), C + r * sin(a)


def n(v):
    """Координата з кроком 0,1 одиниці viewBox: при 30 px на екрані це ≤ 0,015 px — менше за субпіксель,
    а розмітка коротша (бюджет critical, tests/test_web_assurance.py)."""
    t = f'{v:.1f}'.rstrip('0').rstrip('.')
    return '0' if t in ('', '-0') else t


def f(p):
    return f'{n(p[0])},{n(p[1])}'


def tooth_path():
    step = 360 / N
    d = []
    for i in range(N):
        a = i * step
        b0, b1 = pol(R_ROOT + 3, a - BASE_HALF), pol(R_ROOT + 3, a + BASE_HALF)
        t0, t1 = pol(R_TIP - CH, a - TIP_HALF), pol(R_TIP - CH, a + TIP_HALF)
        c0, c1 = pol(R_TIP, a - TIP_HALF + 2.2), pol(R_TIP, a + TIP_HALF - 2.2)
        nxt = pol(R_ROOT + 3, a + step - BASE_HALF)
        m0, m1 = pol((R_ROOT + 3 + R_TIP - CH) / 2 + BULGE, a - (BASE_HALF + TIP_HALF) / 2), \
                 pol((R_ROOT + 3 + R_TIP - CH) / 2 + BULGE, a + (BASE_HALF + TIP_HALF) / 2)
        d.append(('M' if i == 0 else 'L') + f(b0))
        d += ['Q' + f(m0) + ' ' + f(t0), 'L' + f(c0), 'L' + f(c1), 'L' + f(t1), 'Q' + f(m1) + ' ' + f(b1)]
        d.append(f'A{R_SEAT},{R_SEAT} 0 0 0 {f(nxt)}')          # кругле гніздо під палець траку
    return ''.join(d) + 'Z'


def bolt(size=2.5):
    """Один болт (шестигранна головка + гніздо під ключ) з центром у (0,0); орієнтація граней однакова для всіх болтів."""
    hexp = ' '.join(f(pol_at(0, 0, size, k * 60 + 30)) for k in range(6))
    return f'<g id="sprB"><polygon class="spr-bolt" points="{hexp}"/><circle class="spr-socket" r="{n(size * .42)}"/></g>'


def bolts(r=23):
    out = []
    for i in range(N):
        x, y = pol(r, i * 360 / N)                    # болт під зубом: сегмент кріпиться по осі зуба
        out.append(f'<use href="#sprB" x="{n(x)}" y="{n(y)}"/>')
    return ''.join(out)


def joints():
    """Сегментна зірочка: 3 сегменти по 3 зуби, стики — радіальні лінії через обід і полотно між болтами."""
    out = []
    for k in range(3):
        a = k * 120 + 360 / N / 2                    # стик — у гнізді між зубами, посередині між болтами
        out.append('M' + f(pol(15.5, a)) + 'L' + f(pol(R_ROOT + 1.5, a)))
    return f'<path class="spr-joint" vector-effect="non-scaling-stroke" d="{"".join(out)}"/>'


def tips():
    """Вершини зубів, відполіровані контактом із траками: світла фаска по колу, незалежна від світла сцени."""
    out = []
    for i in range(N):
        a = i * 360 / N
        out.append('M' + f(pol(R_TIP, a - TIP_HALF + 2.2)) + 'L' + f(pol(R_TIP, a + TIP_HALF - 2.2)))
    return ''.join(out)


def pol_at(x, y, r, a):
    a = radians(a)
    return x + r * cos(a), y + r * sin(a)


def _lin(id_, a, b):
    return (f'<linearGradient id="{id_}" x1="0" y1="0" x2="1" y2="1">'
            f'<stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>')


def svg():
    """Кругле (обід, полотно, маточина, купол) інваріантне до повороту — лежить ПОЗА обертанням і має нерухоме
    світло: опуклі поверхні світлі зверху-зліва, заглиблене полотно — навпаки. Обертаються лише зуби й болти."""
    return (
        '<svg class="track__sprocket" viewBox="0 0 100 100" aria-hidden="true">'
        '<defs>'
        + _lin('sprRim', '#CDD3D8', '#30363C')       # опуклий обід
        + _lin('sprWeb', '#1E2328', '#535A61')       # заглиблене полотно (світло з протилежного боку)
        + _lin('sprHub', '#B2BAC2', '#3F464E')       # фланець маточини
        + '<radialGradient id="sprCap" cx="36%" cy="32%" r="70%"><stop offset="0" stop-color="#F3DDAE"/>'
          '<stop offset=".5" stop-color="#B08A4E"/><stop offset="1" stop-color="#4E3519"/></radialGradient>'
        '<radialGradient id="sprKey" cx="30%" cy="24%" r="80%">'
        '<stop offset="0" stop-color="#FFFFFF" stop-opacity=".38"/><stop offset=".5" stop-color="#FFFFFF" stop-opacity="0"/>'
        '<stop offset="1" stop-color="#000000" stop-opacity=".48"/></radialGradient>'
        # наліт мастила й бруду біля основи зубів: кільце — інваріантне до повороту, тому теж нерухоме
        f'<radialGradient id="sprAO" cx="50%" cy="50%" r="50%">'
        f'<stop offset="{(R_ROOT - 2) / 50:.3f}" stop-color="#000000" stop-opacity="0"/>'
        f'<stop offset="{(R_ROOT + 2.5) / 50:.3f}" stop-color="#1E1407" stop-opacity=".6"/>'      # тепла кірка мастила
        f'<stop offset="{(R_ROOT + 7) / 50:.3f}" stop-color="#000000" stop-opacity="0"/></radialGradient>'
        f'<path id="sprShape" d="{tooth_path()}"/>{bolt()}'
        '<mask id="sprMask" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100">'
        '<g class="rot"><use href="#sprShape" fill="#FFFFFF"/></g></mask>'
        '</defs>'
        '<g class="rot"><use class="spr-teeth" href="#sprShape" vector-effect="non-scaling-stroke"/>'
        f'<path class="spr-tips" vector-effect="non-scaling-stroke" d="{tips()}"/></g>'
        f'<rect class="spr-ao" x="0" y="0" width="100" height="100" fill="url(#sprAO)" mask="url(#sprMask)"/>'
        f'<rect class="spr-light" x="0" y="0" width="100" height="100" fill="url(#sprKey)" mask="url(#sprMask)"/>'
        f'<circle class="spr-rim" vector-effect="non-scaling-stroke" cx="{C}" cy="{C}" r="{R_ROOT - 1}" fill="url(#sprRim)"/>'
        f'<circle class="spr-web" vector-effect="non-scaling-stroke" cx="{C}" cy="{C}" r="29.5" fill="url(#sprWeb)"/>'
        f'<g class="rot">{joints()}{bolts()}</g>'
        f'<circle class="spr-hub" vector-effect="non-scaling-stroke" cx="{C}" cy="{C}" r="15" fill="url(#sprHub)"/>'
        f'<circle class="spr-cap" vector-effect="non-scaling-stroke" cx="{C}" cy="{C}" r="8" fill="url(#sprCap)"/>'
        # нерухомий відблиск на ободі зверху-зліва (дуга 100° з 2π·(R_ROOT−1)) і латунна маслянка в центрі кришки
        f'<circle class="spr-spec" cx="{C}" cy="{C}" r="{R_ROOT - 2.5}" pathLength="360" stroke-dasharray="100 260" '
        f'transform="rotate(-160 {C} {C})"/>'
        f'<circle class="spr-nip" cx="{C}" cy="{C}" r="2.4"/>'
        '</svg>')


if __name__ == '__main__':
    print(svg())

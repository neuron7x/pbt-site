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
Шари (10.12.2026, «ефектніше»): геометрія й матеріал — у файлах web/media/track/*.svg (зображення, не critical-бюджет
сторінки); у web/index.html лишається тонкий каркас: нерухоме світло, маски й порядок шарів. Обертаються зуби й болти
(<g class="rot">), нерухомі — обід, полотно з радіальною шліфовкою (анізотропні «метелики» відблиску стоять, поки
колесо крутиться, — так поводиться справжня точена сталь), маточина й бронзова кришка. Зліва на ободі — теплий рефлекс
пройденої золотої гусениці. Вершини зубів — індукційне гартування: тонка солом'яна побіжалість (тепла, не синя).
Вивід: python3 tools/sprocket.py --write → файли web/media/track/ і каркас між маркерами sprocket:begin/end у web/index.html;
--check — вихід 1, якщо файли чи каркас відстали від генератора.
"""
import hashlib
import re
import sys
from pathlib import Path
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


def wear_path():
    """Робоча (ведуча) грань кожного зуба й гніздо під палець — поверхні, що труться об втулки траків: на справжній
    зірочці вони відполіровані до світлої сталі, а неробоча грань лишається темною литою. Той самий контур, що
    tooth_path(), лише ведучий бік; малюється обведенням, обрізаним формою зуба (видно тільки внутрішню половину)."""
    step = 360 / N
    d = []
    for i in range(N):
        a = i * step
        t1, b1 = pol(R_TIP - CH, a + TIP_HALF), pol(R_ROOT + 3, a + BASE_HALF)
        m1 = pol((R_ROOT + 3 + R_TIP - CH) / 2 + BULGE, a + (BASE_HALF + TIP_HALF) / 2)
        nxt = pol(R_ROOT + 3, a + step - BASE_HALF)
        d.append('M' + f(t1) + 'Q' + f(m1) + ' ' + f(b1) + f'A{R_SEAT},{R_SEAT} 0 0 0 {f(nxt)}')
    return ''.join(d)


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


ROOT = Path(__file__).resolve().parent.parent
DIR = 'media/track'
HTML = ROOT / 'web' / 'index.html'
BLOCK = re.compile(r'(<!-- sprocket:begin[^>]*-->)(.*?)(<!-- sprocket:end -->)', re.S)
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'


def _stops(stops):
    return ''.join(f'<stop offset="{o}" stop-color="{c}"' + (f' stop-opacity="{a}"' if a is not None else '') + '/>'
                   for o, c, a in stops)


def _env(id_, stops, x2=1):
    """Дзеркальне відбиття оточення на металі: світле «небо» зверху-зліва, різкий темний «горизонт» посередині,
    відбита земля внизу. Саме різкий перехід світло→темне, а не плавний градієнт, читається оком як полірована сталь."""
    return f'<linearGradient id="{id_}" x1="0" y1="0" x2="{x2}" y2="1">{_stops(stops)}</linearGradient>'


def _ring(id_, stops):
    """Радіальний градієнт від центру колеса: інваріантний до повороту, тож може жити і в шарі, що обертається."""
    return f'<radialGradient id="{id_}" cx="50" cy="50" r="50" gradientUnits="userSpaceOnUse">{_stops(stops)}</radialGradient>'


def _wedge(r0, r1, a0, a1):
    p = [pol(r1, a0), pol(r1, a1), pol(r0, a1), pol(r0, a0)]
    return (f'M{f(p[0])}A{n(r1)},{n(r1)} 0 0 1 {f(p[1])}L{f(p[2])}' + (f'A{n(r0)},{n(r0)} 0 0 0 {f(p[3])}' if r0 else '') + 'Z')


def brushed(r0, r1, light, dark, k=48, gain=.34):
    """Радіальна шліфовка токарного виробу: відблиск — два протилежні «пелюстки» вздовж осі світла (зверху-зліва ↔
    знизу-справа), тінь — поперек. Яскравість сектора ∝ cos²(2·(θ − 135°)): нерухома, поки колесо обертається."""
    from math import cos as c_
    out = []
    for i in range(k):
        a = i * 360 / k
        v = c_(radians(2 * (a + 360 / k / 2 + 45)))           # +45: вісь світла 315° (зверху-зліва) у системі pol()
        col, op = (light, v * v * gain) if v > 0 else (dark, v * v * gain * .8)
        if op > .02:
            out.append(f'<path d="{_wedge(r0, r1, a, a + 360 / k)}" fill="{col}" fill-opacity="{op:.2f}"/>')
    return ''.join(out)


def teeth_svg():
    """Зуби (обертаються): лита сталь, полірована ведуча грань і гніздо, світлі вершини, солом'яна побіжалість гартування
    біля вершин і кірка мастила біля основи — усе радіальне або прив'язане до зуба, тож коректне при обертанні."""
    return (SVG + '<defs><path id="s" d="' + tooth_path() + '"/><clipPath id="c"><use href="#s"/></clipPath>'
            + _ring('t', [(f'{(R_ROOT + 6) / 50:.2f}', '#B08A4E', '0'), (f'{(R_TIP - 3.5) / 50:.2f}', '#B48C52', '.42'),
                          (f'{R_TIP / 50:.2f}', '#E8CC94', '.6')])
            + _ring('o', [(f'{(R_ROOT - 2) / 50:.3f}', '#000000', '0'), (f'{(R_ROOT + 2.5) / 50:.3f}', '#1E1407', '.7'),
                          (f'{(R_ROOT + 8) / 50:.3f}', '#000000', '0')])
            + '</defs><use href="#s" fill="#4F575F" stroke="#05070B" stroke-width=".9"/>'
            '<g clip-path="url(#c)"><rect width="100" height="100" fill="url(#t)"/><rect width="100" height="100" fill="url(#o)"/>'
            f'<path d="{wear_path()}" fill="none" stroke="#CDD3D8" stroke-opacity=".9" stroke-width="2.6" stroke-linejoin="round"/></g>'
            f'<path d="{tips()}" fill="none" stroke="#F2F4F5" stroke-width="1.5" stroke-linecap="round"/></svg>')


def edge_svg():
    """Смуга вздовж контуру зуба: маска фаски (альфа), обертається разом із зубами."""
    return SVG + f'<path d="{tooth_path()}" fill="none" stroke="#FFFFFF" stroke-width="3.4"/></svg>'


def body_svg():
    """Обід і полотно (нерухомі): опуклий полірований обід, заглиблене шліфоване полотно, рефлекс золотої гусениці."""
    return (SVG + '<defs>'
            + _env('r', [(0, '#F6F7F8', None), ('.3', '#B4BBC1', None), ('.47', '#5A6168', None), ('.5', '#1C2125', None),
                         ('.62', '#454C53', None), ('.85', '#7E858C', None), (1, '#262B30', None)])
            + _env('w', [(0, '#121519', None), ('.5', '#2A3036', None), ('.54', '#434A51', None), (1, '#666D74', None)])
            + '</defs>'
            f'<circle cx="{C}" cy="{C}" r="{R_ROOT - 1}" fill="url(#r)" stroke="#0B0F13" stroke-width=".8"/>'
            # теплий рефлекс пройденої (золотої) гусениці — ліворуч, звідки вона підходить
            f'<circle cx="{C}" cy="{C}" r="{R_ROOT - 2.2}" fill="none" stroke="#FDC501" stroke-opacity=".42" stroke-width="2.2" '
            f'pathLength="360" stroke-dasharray="70 290" transform="rotate(145 {C} {C})"/>'
            f'<circle cx="{C}" cy="{C}" r="29.5" fill="url(#w)" stroke="#0B0F13" stroke-width=".8"/>'
            + brushed(15, 29.5, '#FFFFFF', '#000000') +
            f'<circle cx="{C}" cy="{C}" r="{R_ROOT - 2.6}" fill="none" stroke="#FFFFFF" stroke-opacity=".62" stroke-width="1.6" '
            f'stroke-linecap="round" pathLength="360" stroke-dasharray="90 270" transform="rotate(-158 {C} {C})"/></svg>')


def bolts_svg():
    """Стики сегментів і болти маточини з шайбами (обертаються)."""
    hexp = ' '.join(f(pol_at(0, 0, 2.5, k * 60 + 30)) for k in range(6))
    out = []
    for k in range(3):
        a = k * 120 + 360 / N / 2
        out.append('M' + f(pol(15.5, a)) + 'L' + f(pol(R_ROOT + 1.5, a)))
    b = []
    for i in range(N):
        x, y = pol(23, i * 360 / N)
        b.append(f'<use href="#b" x="{n(x)}" y="{n(y)}"/>')
    return (SVG + f'<defs><g id="b"><circle r="3.3" fill="#1D2227"/><polygon points="{hexp}" fill="#A3ACB4" stroke="#0B0F13" '
            'stroke-width=".4"/><circle r="1.05" fill="#14181D"/></g></defs>'
            f'<path d="{"".join(out)}" fill="none" stroke="#07090C" stroke-width=".8"/>{"".join(b)}</svg>')


def hub_svg():
    """Маточина (нерухома): точений фланець з уступами, бронзова кришка підшипникового вузла з радіальною шліфовкою
    й латунна маслянка з бліком."""
    return (SVG + '<defs>'
            + _env('h', [(0, '#D3D8DC', None), ('.45', '#80888F', None), ('.5', '#30363C', None), ('.7', '#555C63', None), (1, '#24292E', None)])
            + '<radialGradient id="k" cx="36%" cy="32%" r="72%"><stop offset="0" stop-color="#FFF8E8"/><stop offset=".18" stop-color="#F2DAA8"/>'
            '<stop offset=".52" stop-color="#B08A4E"/><stop offset="1" stop-color="#4A3217"/></radialGradient></defs>'
            f'<circle cx="{C}" cy="{C}" r="15" fill="url(#h)" stroke="#0B0F13" stroke-width=".8"/>'
            f'<circle cx="{C}" cy="{C}" r="12.6" fill="none" stroke="#000000" stroke-opacity=".4" stroke-width=".7"/>'
            f'<circle cx="{C}" cy="{C}" r="10.2" fill="none" stroke="#000000" stroke-opacity=".4" stroke-width=".7"/>'
            f'<circle cx="{C}" cy="{C}" r="8.4" fill="#2A1C0C"/><circle cx="{C}" cy="{C}" r="8" fill="url(#k)"/>'
            + brushed(2.6, 8, '#FFF4DA', '#3A2810', k=32, gain=.3) +
            f'<circle cx="{C}" cy="{C}" r="2.5" fill="#D9B266" stroke="#3A2810" stroke-width=".5"/>'
            f'<circle cx="{C - .8}" cy="{C - .9}" r=".8" fill="#FFF6DA"/></svg>')


FILES = {'spr-teeth.svg': teeth_svg, 'spr-edge.svg': edge_svg, 'spr-body.svg': body_svg,
         'spr-bolts.svg': bolts_svg, 'spr-hub.svg': hub_svg}


def files():
    return {k: v() + '\n' for k, v in FILES.items()}


def href(name, content):
    """Те саме ?v=, що ставить tools/asset_version.py: каркас збігається з генератором і після --write версій."""
    return f'{DIR}/{name}?v={hashlib.sha256(content.encode()).hexdigest()[:12]}'


def svg():
    """Каркас у сторінці: нерухоме ключове світло й фаска поверх зубів — крізь маски з альфи зображення зубів, що
    обертається; порядок шарів: зуби → світло → обід/полотно → болти → маточина."""
    h = {k: href(k, v) for k, v in files().items()}
    img = lambda k, cls='': f'<image{f" class=\"{cls}\"" if cls else ""} href="{h[k]}" width="100" height="100"/>'
    return (
        '<svg class="track__sprocket" viewBox="0 0 100 100" aria-hidden="true"><defs>'
        + _env('sprKey', [(0, '#FFFFFF', '.55'), ('.4', '#FFFFFF', '.06'), ('.5', '#000000', '.42'), ('.58', '#FFFFFF', '.05'),
                          (1, '#000000', '.6')], x2='.8')
        + _env('sprBev', [(0, '#FFFFFF', '1'), ('.45', '#FFFFFF', '0'), ('.55', '#000000', '0'), (1, '#000000', '.9')])
        + '<mask id="sprMask" mask-type="alpha" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100">'
        f'<g class="rot">{img("spr-teeth.svg")}</g></mask>'
        '<mask id="sprEdge" mask-type="alpha" maskUnits="userSpaceOnUse" x="0" y="0" width="100" height="100">'
        f'<g class="rot">{img("spr-edge.svg")}</g></mask></defs>'
        f'<g class="rot">{img("spr-teeth.svg", "spr-teeth")}</g>'
        '<rect class="spr-light" width="100" height="100" fill="url(#sprKey)" mask="url(#sprMask)"/>'
        '<g mask="url(#sprMask)"><rect class="spr-bev" width="100" height="100" fill="url(#sprBev)" mask="url(#sprEdge)"/></g>'
        f'{img("spr-body.svg", "spr-body")}<g class="rot">{img("spr-bolts.svg")}</g>{img("spr-hub.svg", "spr-hub")}</svg>')


def main():
    out, web = files(), ROOT / 'web' / DIR
    html = HTML.read_text(encoding='utf-8')
    new = BLOCK.sub(lambda m: m.group(1) + svg() + m.group(3), html, count=1)
    stale = [k for k, v in out.items() if not (web / k).is_file() or (web / k).read_text(encoding='utf-8') != v]
    if '--check' in sys.argv:
        sys.exit(1 if stale or new != html else 0)
    if '--write' in sys.argv:
        web.mkdir(parents=True, exist_ok=True)
        for k in stale:
            (web / k).write_text(out[k], encoding='utf-8')
        HTML.write_text(new, encoding='utf-8')
    else:
        print(svg())


if __name__ == '__main__':
    main()

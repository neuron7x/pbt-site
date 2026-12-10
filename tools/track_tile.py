#!/usr/bin/env python3
"""Ланка гусениці — один крок траку як зображення (10.12.2026, «гусениця реалістичніша»).

Раніше трак був зібраний із CSS-градієнтів: пласка пластина, дві крапки болтів, смужка пальця. Тепер один крок
(PITCH = 10 px, web/js/physics.js; зірочка — 9 зубів × 10 px = 90 px ділильного кола, tools/sprocket.py) намальовано як справжній трак,
видимий згори, зі світлом зверху-зліва (те саме ключове світло, що в зірочки):
  • башмак: опукла плита — світла фаска вгорі, затінення внизу, темна кромка;
  • ґрунтозачіп (гребінь поперек траку): освітлена ліва грань, верх, тіньова права грань і падаюча тінь на плиту;
  • два болти кріплення башмака до ланки — темне гніздо, головка, відблиск;
  • між башмаками: проміжок, щоки ланок угорі й унизу, палець-втулка — циліндр (відблиск зміщений до світла).
Золото (пройдене) — фарба логотипа #FDC501, стерта до сталі на робочій кромці гребеня й на кутах плити: так виглядає
фарбований трак після першої ж зміни. Сталь (попереду) — сира, без фарби. Фаза кроку збігається з колишнім
CSS-малюнком. 10.12 (вечір): крок 16 → 10 px — ділильне коло намальованої 9-зубої зірочки ≈ 29 px (крок 10 px);
з кроком 16 зуби котилися на ~40 % повільніше за ланцюг — «пливе». Плита 0,2…7,4 px, палець 7,9…8,9 px.

Файли — зображення (бюджет image, не critical); у CSS лише url(…).
  python3 tools/track_tile.py --write   — записати web/media/track/shoe-steel.svg і shoe-gold.svg
  python3 tools/track_tile.py --check   — вихід 1, якщо файли відстали від генератора
"""
import re
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / 'web' / 'media' / 'track'
W, H = 10, 12                 # крок траку × висота стрічки, px (viewBox у тих самих одиницях)
PAD = (0.2, 7.4)              # плита башмака по x
GROUSER = (3.6, 4.0, 5.1, 5.5)   # ліва грань, верх, права грань (межі) гребеня
PIN = (7.9, 8.9)              # палець-втулка
BOLT_X, BOLT_R = 1.9, .8      # болти кріплення башмака

STEEL = dict(hi='#9AA1A8', top='#6A7178', mid='#444B52', low='#22272C', bounce='#33393F', edge='#0C0F12',
             lit='#8D949B', face='#575E65', shade='#15191D', bolt='#1A1E22', head='#8C939A', link='#2A2F34')
GOLD = dict(hi='#FFF0B8', top='#FFE38A', mid='#FDC501', low='#B88C00', bounce='#C99A00', edge='#3A2C00',
            lit='#FFEDA6', face='#F2BC00', shade='#6E5200', bolt='#2C3034', head='#80878E', link='#2A2F34')
WORN = '#B4BBC1'              # сталь під стертою фарбою


def tile(c, worn):
    x0, x1 = PAD
    gl, gt, gr, ge = GROUSER
    p0, p1 = PIN
    pc = (p0 + p1) / 2
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="none">',
         '<defs>',
         f'<linearGradient id="p" x2="0" y2="1"><stop offset="0" stop-color="{c["top"]}"/><stop offset=".38" stop-color="{c["mid"]}"/>'
         f'<stop offset=".64" stop-color="{c["low"]}"/><stop offset="1" stop-color="{c["bounce"]}"/></linearGradient>',
         f'<linearGradient id="g" x2="0" y2="1"><stop offset="0" stop-color="{c["lit"]}"/><stop offset="1" stop-color="{c["face"]}"/></linearGradient>',
         f'<linearGradient id="n"><stop offset="0" stop-color="#05070A"/><stop offset=".3" stop-color="{c["head"]}"/>'
         f'<stop offset=".55" stop-color="{c["link"]}"/><stop offset="1" stop-color="#05070A"/></linearGradient>',
         '<linearGradient id="d"><stop offset="0" stop-color="#000" stop-opacity=".42"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient>',
         '</defs>',
         # проміжок між башмаками, щоки ланок і палець-втулка
         f'<rect width="{W}" height="{H}" fill="#07090C"/>',
         f'<rect x="{x1}" width="{W - x1 + x0}" height="1.7" fill="{c["link"]}"/>',
         f'<rect x="{x1}" y="{H - 1.7}" width="{W - x1 + x0}" height="1.7" fill="{c["link"]}"/>',
         f'<rect x="{p0}" y="1.2" width="{p1 - p0}" height="{H - 2.4}" fill="url(#n)"/>',
         f'<rect x="{pc - .1}" y="1.2" width=".2" height="{H - 2.4}" fill="#FFFFFF" fill-opacity=".18"/>',
         # башмак: плита, фаска згори, кромка знизу
         f'<rect x="{x0}" y=".3" width="{x1 - x0}" height="{H - .6}" rx=".7" fill="url(#p)"/>',
         f'<rect x="{x0 + .5}" y=".45" width="{x1 - x0 - 1}" height=".4" rx=".2" fill="{c["hi"]}" fill-opacity=".75"/>',
         f'<rect x="{x0 + .3}" y="{H - .9}" width="{x1 - x0 - .6}" height=".6" fill="{c["edge"]}" fill-opacity=".55"/>',
         # ґрунтозачіп: падаюча тінь, ліва (освітлена) грань, верх, права (тіньова) грань
         f'<rect x="{ge}" y=".8" width="1.0" height="{H - 1.6}" fill="url(#d)"/>',
         f'<rect x="{gl}" y=".6" width="{gt - gl}" height="{H - 1.2}" fill="{c["hi"]}"/>',
         f'<rect x="{gt}" y=".6" width="{gr - gt}" height="{H - 1.2}" fill="url(#g)"/>',
         f'<rect x="{gr}" y=".6" width="{ge - gr}" height="{H - 1.2}" fill="{c["shade"]}"/>']
    # болти кріплення башмака: гніздо, головка, відблиск
    for y in (3.1, H - 3.1):
        s.append(f'<circle cx="{BOLT_X}" cy="{y}" r="{BOLT_R}" fill="{c["bolt"]}"/><circle cx="{BOLT_X}" cy="{y}" r="{BOLT_R * .65}" fill="{c["head"]}"/>'
                 f'<circle cx="{BOLT_X - .2}" cy="{y - .2}" r=".17" fill="#F2F4F6" fill-opacity=".85"/>')
    if worn:   # фарба стерта до сталі там, де трак труться об ґрунт: робоча кромка гребеня й кути плити
        s += [f'<rect x="{gl}" y=".6" width=".25" height="{H - 1.2}" fill="{WORN}" fill-opacity=".8"/>',
              f'<path d="M{x0 + .2} 1.6V.9Q{x0 + .2} .4 {x0 + .8} .4H1.2" fill="none" stroke="{WORN}" stroke-width=".3" stroke-opacity=".7"/>',
              f'<path d="M{x1 - 1.0} {H - .4}H{x1 - .6}Q{x1 - .2} {H - .4} {x1 - .2} {H - 1.0}V{H - 1.7}" fill="none" stroke="{WORN}" stroke-width=".3" stroke-opacity=".55"/>']
    s.append('</svg>\n')
    # двійкові хвости float (1.5999999999999996) → 3 знаки: та сама геометрія, стабільний і короткий файл
    return re.sub(r'\d+\.\d{5,}', lambda m: f'{float(m.group()):.3f}'.rstrip('0').rstrip('.'), ''.join(s))


FILES = {'shoe-steel.svg': lambda: tile(STEEL, False), 'shoe-gold.svg': lambda: tile(GOLD, True)}


def main(argv):
    out = {k: f() for k, f in FILES.items()}
    if '--write' in argv:
        for k, v in out.items():
            (DIR / k).write_text(v, encoding='utf-8')
        return 0
    if '--check' in argv:
        bad = [k for k, v in out.items() if not (DIR / k).is_file() or (DIR / k).read_text(encoding='utf-8') != v]
        print('track_tile: OK' if not bad else f'track_tile: відстали {bad} (python3 tools/track_tile.py --write)')
        return 1 if bad else 0
    sys.stdout.write(out['shoe-gold.svg'])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

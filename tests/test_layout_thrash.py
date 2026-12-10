"""Синхронні перерахунки стилів/розкладки (10.12.2026): кадри й старт не змушують браузер рахувати двічі.

Діагноз (трасування devtools.timeline зі стеками, телефон, CPU ×4, Chromium 1200): старт мав чотири примусові
перерахунки (scrollY на верхньому рівні, innerWidth у mobileLayout, getComputedStyle у sparkSize, clientWidth в oilSize
після запису змінної кореня), кадри прокрутки — по два (scrollY у beltStep/oilFeed, innerHeight у gaugeRender).
Після виправлення на старті — один, у measure. Лічильники Performance.getMetrics: перерахунків стилю за старт
121 → 103, розкладок 70 → 61 (Chromium 1255); у прокрутці 192 → 143 і 75 → 52 (Chromium 1200).

Перевірка статична, бо формат трасування між версіями Chromium змінюється (1255 уже не дає stackTrace у подіях
UpdateLayoutTree), а інваріант — властивість коду: функції кадру не читають геометрію; measure читає все до
першого запису; розміри вікна — через MediaQueryList.

Умови спростування: (1) функція кадру rAF читає властивість, що змушує розкладку; (2) measure пише в DOM раніше,
ніж закінчує читати; (3) mobileLayout/profile/prof читають innerWidth/innerHeight; (4) перевірка не помічає
підкинутого читання scrollY у beltStep.
"""
import re
from pathlib import Path

SRC = (Path(__file__).resolve().parent.parent / 'web/js/site.js').read_text(encoding='utf-8')
FORCING = re.compile(r'(?<![.\w])(?:scrollY|scrollX|pageYOffset|innerHeight|innerWidth)\b|'
                     r'\.(?:offset(?:Top|Left|Width|Height)|client(?:Top|Left|Width|Height)|scroll(?:Top|Height|Width))\b|'
                     r'getComputedStyle\(|getBoundingClientRect\(|getClientRects\(')
WRITE = re.compile(r'\.style\.|\.setProperty\(|classList\.|\.dataset\.\w+\s*=|replaceChildren\(')
FRAME = ('beltStep', 'oilFeed', 'trackRender', 'gaugeRender', 'render', 'heroRender', 'heroInView')


def body(name, src=SRC):
    m = re.search(r'\n\s*function ' + name + r'\(', src) or re.search(r'\n\s*const ' + name + r' = ', src)
    assert m, name
    arrow = re.match(r'[^\n]*?=>\s*', src[m.end():])
    if arrow and not src[m.end() + arrow.end():].startswith('{'):              # стрілка без тіла-блоку — один рядок
        return src[m.start():src.index('\n', m.end())]
    i, depth = src.index('{', m.end() - 1), 0
    for j in range(i, len(src)):
        depth += {'{': 1, '}': -1}.get(src[j], 0)
        if depth == 0:
            return src[m.start():j + 1]
    raise AssertionError(name)


def code(s):
    return re.sub(r'//[^\n]*|/\*.*?\*/', '', s, flags=re.S)


def frame_reads(src=SRC):
    out = {}
    for n in FRAME:
        hits = FORCING.findall(code(body(n, src)))
        if hits:
            out[n] = hits
    return out


def test_frame_functions_never_read_layout():
    assert frame_reads() == {}                                                                   # (1)
    # (4) контроль: підкинуте читання scrollY у beltStep мусить бути спіймане
    bad = SRC.replace('const target = sy,', 'const target = scrollY,', 1)
    assert bad != SRC and 'beltStep' in frame_reads(bad)


def test_measure_reads_everything_before_its_first_write():
    b = code(body('measure'))
    reads = [m.start() for m in FORCING.finditer(b)] + [m.start() for m in re.finditer(r'\bsparkSize\(\)', b)]
    writes = [m.start() for m in WRITE.finditer(b)] + [m.start() for m in re.finditer(r'\btrackStations\(\)|\boilSize\(', b)]
    assert reads and writes and max(reads) < min(writes), (max(reads), min(writes))                  # (2)


def test_viewport_size_comes_from_media_queries():
    for n in ('mobileLayout', 'profile', 'prof'):
        assert not re.search(r'\binner(?:Width|Height)\b', code(body(n))), n                          # (3)
    assert "matchMedia('(min-width:1024px)')" in SRC and 'portraitMQ.matches' in body('prof')

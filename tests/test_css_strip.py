"""Коментарі CSS не їдуть до браузера (server/app.py::css_strip): ≈ 6,6 КБ gzip з критичного шляху.

Умови спростування: (1) «/*» усередині рядка в лапках вирізано; (2) два токени, розділені лише коментарем, злились;
(3) віддана таблиця має інший набір правил, ніж джерело без коментарів; (4) у відданій таблиці лишились коментарі.
"""
import ast
import gzip
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _strip():
    tree = ast.parse((ROOT / 'server' / 'app.py').read_text(encoding='utf-8'))
    fns = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'css_strip']
    assert fns, 'server/app.py не має css_strip'
    fn = fns[0]
    ns = {}
    exec(compile(ast.Module([fn], []), 'css_strip', 'exec'), ns)       # чиста функція без побічних ефектів імпорту сервера
    return ns['css_strip']


def test_strip_keeps_strings_and_token_boundaries():
    f = _strip()
    assert f(b'a{b:c}/* x */\nd{e:f}') == b'a{b:c}\nd{e:f}'
    assert f(b'a{content:"/* \xd0\xbd\xd1\x96 */"}') == b'a{content:"/* \xd0\xbd\xd1\x96 */"}'
    assert f(b"a{content:'x\\'/*'}") == b"a{content:'x\\'/*'}"
    assert f(b'a/**/b') == b'a b'
    assert f(b'p{} /* \xd1\x96 */\n') == b'p{} \n'


def test_served_stylesheet_is_the_source_without_comments(server):
    req = urllib.request.Request(server['base'] + '/css/site.css', headers={'Accept-Encoding': 'gzip'})
    with urllib.request.urlopen(req) as r:
        served = gzip.decompress(r.read())
    src = (ROOT / 'web' / 'css' / 'site.css').read_bytes()
    assert b'/*' not in served and len(served) < len(src) - 10_000
    rules = lambda b: re.findall(rb'[^{}]+\{', b)
    assert [x.strip() for x in rules(served)] == [x.strip() for x in rules(_strip()(src))]
    assert served.count(b'{') == re.sub(rb'/\*.*?\*/', b'', src, flags=re.S).count(b'{')

"""Аудит 2 (D9): версії ресурсів за вмістом — tools/asset_version.py.

Умови спростування: (1) живе дерево має застарілу версію; (2) зміна байта у файлі не робить --check червоним;
(3) посилання на неіснуючий файл проходить; (4) og:image у content= (слот contacts_build) версіонується.
"""
import hashlib
from pathlib import Path

import tools.asset_version as av

ROOT = Path(__file__).resolve().parent.parent


def _web(tmp_path):
    web = tmp_path / 'web'
    (web / 'css').mkdir(parents=True); (web / 'media').mkdir(); (web / 'fonts').mkdir()
    (web / 'media' / 'a.webp').write_bytes(b'image-1')
    (web / 'fonts' / 'b.woff2').write_bytes(b'font-1')
    (web / 'index.html').write_text('<img src="media/a.webp" srcset="media/a.webp 1x, media/a.webp 2x">'
                                    '<link rel="preload" href="fonts/b.woff2" as="font">'
                                    '<meta property="og:image" content="media/a.webp">', encoding='utf-8')
    (web / '404.html').write_text('<link rel="icon" href="/media/a.webp">', encoding='utf-8')
    (web / 'css' / 'fonts.css').write_text('@font-face{src:url(../fonts/b.woff2) format("woff2")}', encoding='utf-8')
    (web / 'css' / 'site.css').write_text('a{background:url("data:image/svg+xml,x")}', encoding='utf-8')
    return web


def test_live_tree_versions_match_file_contents():
    assert av.main(['--check']) == 0


def test_versions_follow_content_and_fail_closed(tmp_path):
    web = _web(tmp_path)
    assert av.main(['--check'], web=web) == 1                     # без версій — відстало
    assert av.main(['--write'], web=web) == 0 and av.main(['--check'], web=web) == 0
    v1 = hashlib.sha256(b'image-1').hexdigest()[:12]
    page = (web / 'index.html').read_text(encoding='utf-8')
    assert page.count(f'media/a.webp?v={v1}') == 3                 # src і обидва кандидати srcset
    assert 'content="media/a.webp"' in page                        # og:image — слот contacts_build, не чіпаємо
    assert f'/media/a.webp?v={v1}' in (web / '404.html').read_text(encoding='utf-8')
    assert '?v=' in (web / 'css' / 'fonts.css').read_text(encoding='utf-8')
    (web / 'media' / 'a.webp').write_bytes(b'image-2')             # деплой нового файла під тим самим іменем
    assert av.main(['--check'], web=web) == 1
    assert av.main(['--write'], web=web) == 0
    assert hashlib.sha256(b'image-2').hexdigest()[:12] in (web / 'index.html').read_text(encoding='utf-8')
    (web / 'index.html').write_text('<img src="media/nemaye.webp">', encoding='utf-8')
    assert av.main(['--check'], web=web) == 1                     # посилання в нікуди — помилка

"""Аудит 2 (D12): провенанс шрифтів до хешу й ліцензія OFL поруч із кожною гарнітурою.

Умови спростування: (1) будь-який woff2 у web/fonts без свого sha256 у docs/PROVENANCE.md; (2) у документі заявлено
інші кількість файлів чи байти, ніж на диску; (3) гарнітура без тексту OFL поруч (OFL §2) або з чужим рядком copyright.
"""
import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / 'web' / 'fonts'
DOC = (ROOT / 'docs' / 'PROVENANCE.md').read_text(encoding='utf-8')
LICENSES = {
    'Onest': ('OFL-Onest.txt', 'Copyright 2021 The Onest Project Authors (https://github.com/simpals/onest)'),
    'Tektur': ('OFL-Tektur.txt', 'Copyright 2023 The Tektur Project Authors (https://www.github.com/hyvyys/Tektur)'),
    'IBMPlex': ('OFL-IBMPlex.txt', 'Copyright © 2017 IBM Corp. with Reserved Font Name "Plex"'),
}


def test_every_font_file_is_pinned_by_sha256_in_provenance():
    files = sorted(FONTS.glob('*.woff2'))
    assert files
    for f in files:
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        assert f'| `{f.name}` |' in DOC and f'`{digest}`' in DOC, f.name
    m = re.search(r'Разом (\d+) файлів woff2, (\d+) байтів', DOC)
    assert m and (int(m[1]), int(m[2])) == (len(files), sum(f.stat().st_size for f in files)), m and m.groups()


def test_every_family_ships_with_its_ofl_text():
    missing = [name for name, _ in LICENSES.values() if not (FONTS / name).is_file()]
    assert not missing, missing                          # відсутній текст OFL — збій твердження, а не FileNotFoundError
    onest = (FONTS / 'OFL-Onest.txt').read_text(encoding='utf-8').split('\n', 1)[1]
    families = {re.match(r'(Onest|Tektur|IBMPlex)', f.name)[1] for f in FONTS.glob('*.woff2')}
    assert families == set(LICENSES)
    for family in families:
        name, copyright_line = LICENSES[family]
        text = (FONTS / name).read_text(encoding='utf-8')
        assert text.startswith(copyright_line + '\n'), name
        assert 'SIL OPEN FONT LICENSE Version 1.1' in text and text.split('\n', 1)[1] == onest, name

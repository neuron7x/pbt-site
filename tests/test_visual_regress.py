"""Порівнювач tools/visual_regress.py без браузера: SSIM/частка змінених пікселів на синтетичних кадрах і дисципліна
[baseline]-комітів. Негативні контроли: зсув 2 px і підмінний колір мусять провалити кадр; шум на 1 рівень — ні."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import visual_regress as vr  # noqa: E402


def frame(tmp_path, name, arr):
    p = tmp_path / name
    Image.fromarray(arr.astype(np.uint8)).save(p)
    return p


@pytest.fixture
def page():
    rng = np.random.default_rng(20261202)
    img = np.full((240, 390, 3), 18, dtype=np.int16)
    for y in range(20, 220, 24):                          # «рядки тексту»: штрихи з високим контрастом
        img[y:y + 10, 24:24 + rng.integers(120, 340)] = 235
    img[100:140, 40:200] = [210, 170, 20]                 # «кнопка»
    return img


def test_identical_frames_pass_with_ssim_one(tmp_path, page):
    r = vr.compare_pair(frame(tmp_path, 'a.png', page), frame(tmp_path, 'b.png', page))
    assert r == {'ok': True, 'ssim': 1.0, 'changed_ratio': 0.0}


def test_one_level_noise_passes(tmp_path, page):
    noisy = page + (np.arange(page.size).reshape(page.shape) % 2)
    assert vr.compare_pair(frame(tmp_path, 'a.png', page), frame(tmp_path, 'b.png', noisy))['ok']


def test_negative_control_shift_2px_fails(tmp_path, page):
    shifted = np.roll(page, 2, axis=1)
    r = vr.compare_pair(frame(tmp_path, 'a.png', page), frame(tmp_path, 'b.png', shifted), tmp_path / 'diff.png')
    assert not r['ok'] and r['changed_ratio'] > vr.CHANGED_MAX, r
    assert (tmp_path / 'diff.png').is_file()


def test_negative_control_substituted_color_fails(tmp_path, page):
    recolored = page.copy()
    recolored[100:140, 40:200] = [255, 0, 168]
    r = vr.compare_pair(frame(tmp_path, 'a.png', page), frame(tmp_path, 'b.png', recolored))
    assert not r['ok'], r


def test_size_change_fails(tmp_path, page):
    assert not vr.compare_pair(frame(tmp_path, 'a.png', page), frame(tmp_path, 'b.png', page[:-1]))['ok']


def git(repo, *args):
    return subprocess.run(['git', '-c', 'user.name=q', '-c', 'user.email=q@invalid', '-c', 'commit.gpgsign=false', *args],
                          cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def test_baseline_guard(tmp_path, monkeypatch):
    monkeypatch.setattr(vr, 'ROOT', tmp_path)
    (tmp_path / 'tests' / 'visual-baseline').mkdir(parents=True)
    (tmp_path / 'web').mkdir()
    git(tmp_path, 'init', '-q', '-b', 'main')
    (tmp_path / 'web' / 'a.css').write_text('a{}')
    git(tmp_path, 'add', '-A')
    git(tmp_path, 'commit', '-qm', 'base')
    base = git(tmp_path, 'rev-parse', 'HEAD')
    (tmp_path / 'tests' / 'visual-baseline' / 'x.png').write_bytes(b'1')
    git(tmp_path, 'add', '-A')
    git(tmp_path, 'commit', '-qm', '[baseline] еталон з прогону CI')
    assert vr.guard(base) == []
    (tmp_path / 'tests' / 'visual-baseline' / 'x.png').write_bytes(b'2')
    git(tmp_path, 'commit', '-qam', 'тихо підмінити еталон')
    (tmp_path / 'tests' / 'visual-baseline' / 'x.png').write_bytes(b'3')
    (tmp_path / 'web' / 'a.css').write_text('b{}')
    git(tmp_path, 'commit', '-qam', '[baseline] еталон разом зі стилем')
    bad = vr.guard(base)
    assert len(bad) == 2 and 'without [baseline]' in bad[0] and 'non-baseline' in bad[1], bad

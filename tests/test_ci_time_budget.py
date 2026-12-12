"""Запас часу для повного гейта: тайм-аут job має перевищувати виміряну тривалість успішного прогону щонайменше в 1,5 раза.

12.12.2026: успішні прогони «Native contracts → full gate» тривали 35–38 хв при тайм-ауті 40 (запас ≈ 5 %), а прогін
48891190703 скасовано на 40-й хвилині після гейта 36 хв — червоне без жодного дефекту коду. Повільніший раннер не має
перетворюватись на червоне; дефект коду мусить. Тому межу задає вимір, а не звичка. Нові виміри — у --durations звіті гейта."""
from pathlib import Path
import re

import pytest

WORKFLOW = Path(__file__).resolve().parent.parent / '.github' / 'workflows' / 'pr-quality.yml'
MEASURED_MIN = {'release-gate': 38, 'baseline-control': 37}   # найдовші успішні прогони, 11–12.12.2026
HEADROOM = 1.5


def job_block(text, job):
    m = re.search(rf'(?ms)^  {re.escape(job)}:\n(.*?)(?=^  [a-z][a-z0-9_-]*:\n|\Z)', text)
    assert m, job
    return m.group(1)


@pytest.mark.parametrize('job', sorted(MEASURED_MIN))
def test_full_gate_jobs_have_measured_headroom(job):
    block = job_block(WORKFLOW.read_text(encoding='utf-8'), job)
    timeout = int(re.search(r'(?m)^    timeout-minutes: (\d+)$', block).group(1))
    assert timeout >= HEADROOM * MEASURED_MIN[job], (job, timeout, MEASURED_MIN[job])


def test_release_gate_reports_the_slowest_tests_every_run():
    block = job_block(WORKFLOW.read_text(encoding='utf-8'), 'release-gate')
    assert re.search(r"(?m)^      PYTEST_ADDOPTS: '[^']*--durations=\d+[^']*'$", block)

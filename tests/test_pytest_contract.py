"""Нуль попереджень як ворота: категорії, які pytest показує в підсумку прогону, є помилками (pytest.ini).

До 12.12.2026 повний гейт закінчувався рядком «1977 passed, 1 warning»: попередження про fork() у багатопотоковому
процесі жило в зеленому звіті. Попередження, яке ніхто не мусить читати, — це борг без власника."""
import configparser
from pathlib import Path
import warnings

import pytest

ROOT = Path(__file__).resolve().parent.parent
FATAL = ('DeprecationWarning', 'PendingDeprecationWarning', 'FutureWarning', 'UserWarning', 'RuntimeWarning', 'SyntaxWarning')


def test_displayed_warning_categories_are_errors_in_pytest_ini():
    ini = configparser.ConfigParser()
    ini.read(ROOT / 'pytest.ini', encoding='utf-8')
    assert ini.get('pytest', 'filterwarnings', fallback='').split() == [f'error::{name}' for name in FATAL]


@pytest.mark.parametrize('category', [DeprecationWarning, PendingDeprecationWarning, FutureWarning, UserWarning, RuntimeWarning, SyntaxWarning])
def test_a_warning_raised_inside_a_test_is_an_error_not_a_footnote(category):
    with pytest.raises(category, match='контроль'):
        warnings.warn('контроль', category)

"""Перевірки першого екрана та читабельності заявки в основних станах."""
import pytest
from conftest import use_theme


def test_first_screen_separates_content_from_worksite_and_does_not_delay_catalogue(page_factory):
    page = page_factory(w=1440, h=900)
    title = page.locator('#heroTitle').bounding_box()
    assert 0 <= title['x'] <= 1440 * .10, title
    assert title['x'] + title['width'] <= 1440 * .56, title
    assert page.locator('#heroCenter a[href="#zapyt"]').is_visible()
    reel = page.locator('#masshtab')
    reel.wait_for(state='visible')
    page.wait_for_function("document.querySelector('#masshtab').classList.contains('is-pinned')")
    assert reel.bounding_box()['height'] <= 4.8 * 900


def test_short_phone_shows_correct_catalogue_statistics_with_unbroken_units(page_factory):
    page = page_factory(w=320, h=568, mobile=True)
    stats = page.locator('.hero__stats b')
    assert [value.replace('\xa0', ' ') for value in stats.all_inner_texts()] == ['32', '120 т', '60 т', '9']
    wrapped = stats.evaluate_all("""items => items.flatMap(item => {
      const range = document.createRange();
      range.selectNodeContents(item);
      return range.getClientRects().length === 1 ? [] : [item.textContent];
    })""")
    assert wrapped == [], wrapped


@pytest.mark.parametrize('theme', ['sky', 'precision'])
def test_form_select_arrow_survives_focus(page_factory, theme):
    page = page_factory(reduced=True)
    use_theme(page, theme)
    select = page.locator('#method')
    arrow = select.evaluate("el => getComputedStyle(el).backgroundImage")
    assert 'gradient' in arrow, arrow
    select.focus()
    assert select.evaluate("el => getComputedStyle(el).backgroundImage") == arrow


@pytest.mark.parametrize('w,h,mobile,limit', [(1440, 900, False, 120), (390, 844, True, 72)])
def test_section_headings_have_one_moderate_top_rhythm(page_factory, w, h, mobile, limit):
    """Аудит 2: над заголовками розділів на ПК було 145–188 px порожнечі (спадок «лімба» Атмосфери, різний для
    розділів після темних). Тепер один ритм: відступ від верху розділу до заголовка однаковий і ≤ limit."""
    page = page_factory(w, h, mobile=mobile, reduced=True)
    gaps = page.evaluate("""() => [...document.querySelectorAll('main > section')].filter(s => s.querySelector(':scope .sec-head'))
      .map(s => Math.round(s.querySelector('.sec-head').getBoundingClientRect().top - s.getBoundingClientRect().top))""")
    assert len(gaps) == 7, gaps
    assert max(gaps) <= limit and max(gaps) - min(gaps) <= 2, gaps



def test_hero_title_words_have_no_transition_delay(page_factory):
    """Аудит 2 (D7): LCP-елемент — слово заголовка героя (span.w), якому шар «Сталі» давав transition-delay .07–.28 с
    поверх 1,05 с виходу з-під маски — штучна затримка LCP на кожному візиті. Тепер усі слова без затримки."""
    page = page_factory(1440, 900)
    delays = page.evaluate("[...document.querySelectorAll('#heroTitle .w')].map(w => getComputedStyle(w).transitionDelay)")
    assert delays and all(d == '0s' for d in delays), delays

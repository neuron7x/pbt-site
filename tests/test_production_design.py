"""Перевірки першого екрана та читабельності заявки в основних станах."""
import pytest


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
    page.locator(f'[data-theme-choice="{theme}"]').click()
    select = page.locator('#method')
    arrow = select.evaluate("el => getComputedStyle(el).backgroundImage")
    assert 'gradient' in arrow, arrow
    select.focus()
    assert select.evaluate("el => getComputedStyle(el).backgroundImage") == arrow

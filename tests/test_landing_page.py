from pathlib import Path


LANDING_PAGE = Path(__file__).parents[1] / "frontend" / "landing_page.html"
STREAMLIT_APP = LANDING_PAGE.with_name("streamlit_app.py")


def test_landing_page_has_all_ten_sections():
    html = LANDING_PAGE.read_text(encoding="utf-8")

    assert html.count("<header") == 1
    assert html.count("<section") == 8
    assert html.count("<footer") == 1
    for section_id in (
        "home",
        "trust",
        "about",
        "features",
        "how-it-works",
        "technology",
        "why-brainbox",
        "get-started",
        "footer",
    ):
        assert f'id="{section_id}"' in html


def test_landing_page_ctas_open_auth_and_demo_views():
    html = LANDING_PAGE.read_text(encoding="utf-8")

    assert html.count('href="?view=signup"') >= 3
    assert html.count('href="?view=demo"') >= 3
    assert 'href="?view=login"' in html
    assert 'href="?view=home"' in STREAMLIT_APP.read_text(encoding="utf-8")

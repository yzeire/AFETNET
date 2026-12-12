"""AFETNET arayüz ve sayfa gezinme testleri (FAZ 02 – FAZ 03 O2)."""

from pathlib import Path

from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def test_main_screen_loads_without_error() -> None:
    """Ana ekranın hatasız açıldığını ve temel metriklerin yüklendiğini doğrular."""
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "AFETNET ana ekran"
    assert len(at.metric) == 4
    assert at.session_state["simulation_mode"] is True
    assert at.session_state["human_approval_required"] is True


def test_navigation_across_all_skeleton_pages() -> None:
    """Tüm gezinme sayfalarının hatasız çalıştığını doğrular."""
    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception

    expected_pages = [
        ("app_pages/ihbar_sistemi.py", "İhbar sistemi"),
        ("app_pages/yonetim_paneli.py", "Yönetim paneli"),
        ("app_pages/uzman_ajanlar.py", "Uzman ajanlar"),
        ("app_pages/harita_simulasyon.py", "Harita ve simülasyon"),
        ("app_pages/ana_ekran.py", "AFETNET ana ekran"),
    ]

    for page_path, expected_title in expected_pages:
        at.switch_page(page_path).run()
        assert not at.exception, f"{page_path} sayfasında hata oluştu: {at.exception}"
        assert at.title[0].value == expected_title

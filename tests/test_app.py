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


def test_ihbar_sistemi_form_creates_and_persists_incident(tmp_path, monkeypatch) -> None:
    """İhbar sistemi formundan eklenen kaydın SQLite veritabanına kalıcı yazıldığını doğrular."""
    from src.db import list_incidents

    temp_db = tmp_path / "apptest_incidents.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception

    at.switch_page("app_pages/ihbar_sistemi.py").run()
    assert not at.exception

    at.text_input(key="incident_title").set_value("Kemalpaşa orman kenarı duman ihbarı")
    at.text_input(key="incident_location").set_value("İzmir / Kemalpaşa")
    at.number_input(key="incident_affected_people").set_value(8)
    at.text_area(key="incident_description").set_value("Yerleşim alanına yakın noktada yoğun duman.")
    at.button[0].click().run()

    assert not at.exception
    assert any("kaydedildi" in msg.value for msg in at.success)

    saved = list_incidents(db_path=temp_db)
    assert len(saved) == 1
    assert saved[0]["title"] == "Kemalpaşa orman kenarı duman ihbarı"
    assert saved[0]["location"] == "İzmir / Kemalpaşa"
    assert saved[0]["affected_people"] == 8

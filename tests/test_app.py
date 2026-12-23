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


def test_yonetim_paneli_kpis_charts_filters_and_priority_table(tmp_path, monkeypatch) -> None:
    """Yönetim paneli KPI metriklerini, grafikleri, filtreleri ve öncelikli ihbar listesini doğrular."""
    from src.db import create_incident

    temp_db = tmp_path / "apptest_dashboard.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    create_incident(
        title="Urla otluk duman ihbarı",
        disaster_type="Yangın",
        location="İzmir / Urla",
        affected_people=2,
        severity="Düşük",
        description="Küçük ölçekli duman.",
        status="Onaylandı",
        db_path=temp_db,
    )
    create_incident(
        title="Bayraklı ağır yapısal hasar",
        disaster_type="Deprem",
        location="İzmir / Bayraklı",
        affected_people=30,
        severity="Kritik",
        description="Arama-kurtarma öncelikli.",
        status="Yeni",
        db_path=temp_db,
    )
    create_incident(
        title="Karşıyaka alt geçit taşkını",
        disaster_type="Sel",
        location="İzmir / Karşıyaka",
        affected_people=15,
        severity="Yüksek",
        description="Tahliye desteği gerekli.",
        status="İnceleniyor",
        db_path=temp_db,
    )

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception

    at.switch_page("app_pages/yonetim_paneli.py").run()
    assert not at.exception

    assert [m.value for m in at.metric] == ["3", "2", "2", "47"]
    assert len(at.echarts_chart) == 2
    assert len(at.dataframe) == 1

    table_df = at.dataframe[0].value
    assert list(table_df["severity"]) == ["Kritik", "Yüksek", "Düşük"]
    assert list(table_df["priority_rank"]) == [1, 2, 3]

    at.pills(key="dashboard_type_filter").set_value(["Deprem"]).run()
    assert not at.exception
    assert [m.value for m in at.metric] == ["1", "1", "1", "30"]
    assert len(at.dataframe[0].value) == 1

    at.button(key="reset_dashboard_filters").click().run()
    assert not at.exception
    assert [m.value for m in at.metric] == ["3", "2", "2", "47"]
    assert len(at.dataframe[0].value) == 3


def test_yonetim_paneli_empty_db_can_seed_sample_incidents(tmp_path, monkeypatch) -> None:
    """Boş veritabanında yönetim panelinden örnek simülasyon verilerinin yüklenebildiğini doğrular."""
    temp_db = tmp_path / "apptest_dashboard_empty.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception

    at.switch_page("app_pages/yonetim_paneli.py").run()
    assert not at.exception
    assert at.metric[0].value == "0"

    at.button(key="seed_sample_incidents_btn").click().run()
    assert not at.exception
    assert at.metric[0].value == "6"
    assert len(at.dataframe) == 1
    assert len(at.dataframe[0].value) == 6


def test_ihbar_sistemi_ai_auto_type_and_live_classifier(tmp_path, monkeypatch) -> None:
    """İhbar formunda YZ ile otomatik tür atamasını ve canlı metin sınıflandırma sekmesini doğrular."""
    from src.db import list_incidents

    temp_db = tmp_path / "apptest_ai_ihbar.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception

    at.switch_page("app_pages/ihbar_sistemi.py").run()
    assert not at.exception

    # Varsayılan seçili tür Deprem iken YZ otomatik atama kutusunu işaretleyip Yangın metni gönderelim
    at.text_input(key="incident_title").set_value("Orman sınırında alev ve yoğun duman")
    at.checkbox(key="incident_use_ai_type").check()
    at.text_input(key="incident_location").set_value("İzmir / Menderes")
    at.number_input(key="incident_affected_people").set_value(18)
    at.text_area(key="incident_description").set_value(
        "Kuvvetli rüzgârla yayılan orman yangını yerleşime yaklaşıyor, arazöz ve itfaiye gerekli."
    )
    at.form_submit_button[0].click().run()

    assert not at.exception
    saved = list_incidents(db_path=temp_db)
    assert len(saved) == 1
    assert saved[0]["disaster_type"] == "Yangın"

    # Canlı metin sınıflandırma formunda Sel senaryosu test edelim
    at.text_area(key="ai_classify_text_input").set_value(
        "Sağanak yağış sonrası dere taştı, alt geçidi ve zemin katları su bastı, bot isteniyor."
    )
    at.form_submit_button[1].click().run()
    assert not at.exception
    assert any("Tahmin edilen tür: Sel" in m.value for m in at.markdown)


def test_yonetim_paneli_ai_columns_and_model_performance_toggle(tmp_path, monkeypatch) -> None:
    """Yönetim paneli öncelik tablosundaki YZ tahmin sütunlarını ve FAZ 05 performans panelini doğrular."""
    temp_db = tmp_path / "apptest_ai_dashboard.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/yonetim_paneli.py").run()
    at.button(key="seed_sample_incidents_btn").click().run()
    assert not at.exception

    priority_df = at.dataframe[0].value
    assert "predicted_disaster_type" in priority_df.columns
    assert "prediction_confidence_pct" in priority_df.columns
    assert "type_alignment" in priority_df.columns

    at.toggle(key="show_ai_classifier_panel").set_value(True).run()
    assert not at.exception
    assert len(at.metric) == 8
    assert len(at.dataframe) == 3


def test_yonetim_paneli_explainable_risk_panel_and_limitations(tmp_path, monkeypatch) -> None:
    """Yönetim panelinde FAZ 06 risk puanı sütunlarını, faktör kırılımını ve model sınırlamalarını doğrular."""
    temp_db = tmp_path / "apptest_risk_dashboard.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/yonetim_paneli.py").run()
    at.button(key="seed_sample_incidents_btn").click().run()
    assert not at.exception

    priority_df = at.dataframe[0].value
    assert "risk_score" in priority_df.columns
    assert "priority_level" in priority_df.columns
    assert (priority_df["risk_score"] > 0).all()

    at.toggle(key="show_explainable_risk_panel").set_value(True).run()
    assert not at.exception
    assert len(at.metric) == 8
    assert len(at.echarts_chart) == 3
    assert len(at.dataframe) == 2
    assert len(at.warning) == 1
    assert "sınırlamalar" in at.warning[0].value.lower()


def test_uzman_ajanlar_team_coordinator_recommendation_and_roster(tmp_path, monkeypatch) -> None:
    """Uzman ajanlar sayfasında FAZ 07 ekip koordinasyon ajanı önerilerini ve ekip listesini doğrular."""
    temp_db = tmp_path / "apptest_team_agent.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/uzman_ajanlar.py").run()
    assert not at.exception

    # Boş veritabanında örnek simülasyon verilerini yükle
    at.button(key="agents_seed_incidents_btn").click().run()
    assert not at.exception

    assert len(at.metric) == 4
    assert len(at.dataframe) == 1
    assert any("uygunluk puanıyla" in msg.value for msg in at.info)

    # Saha ekipleri veri seti ve sınırlamalar toggle'ını aç
    at.toggle(key="show_field_teams_roster").set_value(True).run()
    assert not at.exception
    assert len(at.dataframe) == 2
    assert any("simülasyon" in msg.value.lower() for msg in at.warning)


def test_uzman_ajanlar_resource_manager_plan_and_depot_inventory(tmp_path, monkeypatch) -> None:
    """Uzman ajanlar sayfasında FAZ 08 kaynak yönetim ajanı planını ve depo envanterini doğrular."""
    temp_db = tmp_path / "apptest_resource_agent.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/uzman_ajanlar.py").run()
    assert not at.exception

    # Boş veritabanında örnek simülasyon verilerini yükle
    at.button(key="agents_seed_incidents_btn").click().run()
    assert not at.exception

    # Kaynak yönetim ajanı (FAZ 08) görünümüne geç
    at.segmented_control(key="active_expert_agent_view").set_value("Kaynak yönetim (FAZ 08)").run()
    assert not at.exception
    assert len(at.metric) == 4
    assert len(at.dataframe) == 2

    # Destek süresini 7 güne çıkar ve depo envanteri toggle'ını aç
    at.segmented_control(key="resource_agent_support_days").set_value(7).run()
    assert not at.exception
    at.toggle(key="show_resource_depots_inventory").set_value(True).run()
    assert not at.exception
    assert len(at.dataframe) == 3
    assert any("statik veri setinden" in msg.value.lower() for msg in at.warning)


def test_uzman_ajanlar_route_planner_dijkstra_and_closed_roads(tmp_path, monkeypatch) -> None:
    """Uzman ajanlar sayfasında FAZ 09 Dijkstra rota hesaplama ajanını ve kapalı yol dışlamasını doğrular."""
    temp_db = tmp_path / "apptest_route_agent.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/uzman_ajanlar.py").run()
    assert not at.exception

    # Rota hesaplama ajanı (FAZ 09) görünümüne geç
    at.segmented_control(key="active_expert_agent_view").set_value("Rota hesaplama (FAZ 09)").run()
    assert not at.exception
    assert len(at.metric) == 4
    assert len(at.dataframe) == 2
    assert any("Dijkstra" in msg.value for msg in at.info)

    # Optimizasyon modunu değiştir ve yol ağı grafı toggle'ını aç
    at.segmented_control(key="route_agent_mode_select").set_value("En Kısa Mesafe").run()
    assert not at.exception
    at.toggle(key="show_road_network_details").set_value(True).run()
    assert not at.exception
    assert len(at.dataframe) == 3
    assert any("statik simülasyon grafından" in msg.value.lower() for msg in at.warning)


def test_uzman_ajanlar_forecast_and_audit_agents_faz10(tmp_path, monkeypatch) -> None:
    """Uzman ajanlar sayfasında FAZ 10 tahmin ve denetim ajanlarının çalıştığını doğrular."""
    temp_db = tmp_path / "apptest_faz10_agents.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/uzman_ajanlar.py").run()
    assert not at.exception

    # Örnek simülasyon verilerini yükle
    at.button(key="agents_seed_incidents_btn").click().run()
    assert not at.exception

    # 1. Tahmin ajanı (FAZ 10) görünümüne geç
    at.segmented_control(key="active_expert_agent_view").set_value("Tahmin ajanı (FAZ 10)").run()
    assert not at.exception
    assert len(at.metric) == 4
    assert len(at.echarts_chart) == 1
    assert len(at.dataframe) == 3

    # Tahmin ufkunu 48 saate çıkar ve sınırlamalar toggle'ını aç
    at.segmented_control(key="forecast_agent_horizon_hours").set_value(48).run()
    assert not at.exception
    at.toggle(key="show_forecast_agent_limitations").set_value(True).run()
    assert not at.exception
    assert any("simülasyon tabanlı eğilim" in msg.value.lower() for msg in at.warning)

    # 2. Denetim ajanı (FAZ 10) görünümüne geç
    at.segmented_control(key="active_expert_agent_view").set_value("Denetim ajanı (FAZ 10)").run()
    assert not at.exception
    assert len(at.metric) == 4
    assert len(at.dataframe) == 2

    # Denetim sınırlamaları toggle'ını aç
    at.toggle(key="show_audit_agent_limitations").set_value(True).run()
    assert not at.exception
    assert any("kural tabanlı çapraz denetim" in msg.value.lower() for msg in at.warning)


def test_uzman_ajanlar_langgraph_coordination_and_human_approval_faz11(tmp_path, monkeypatch) -> None:
    """Uzman ajanlar sayfasında FAZ 11 LangGraph koordinasyonu, revizyon ve insan onay akışını doğrular."""
    from src.db import list_priority_incidents

    temp_db = tmp_path / "apptest_faz11_langgraph.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/uzman_ajanlar.py").run()
    assert not at.exception

    # Örnek simülasyon ihbarlarını yükle
    at.button(key="agents_seed_incidents_btn").click().run()
    assert not at.exception

    # 1. LangGraph operasyon planı akışını başlat (insan onay kapısında duraklamalı)
    at.button(key="lg_start_workflow_btn").click().run()
    assert not at.exception
    wf_result = at.session_state["langgraph_workflow_result"]
    assert wf_result.awaiting_human_approval is True
    assert wf_result.workflow_status == "İnsan Onayı Bekliyor"

    # 2. Parametre değiştirip Revizyon İste düğmesine bas
    at.segmented_control(key="lg_support_days").set_value(5).run()
    at.text_input(key="lg_decision_note").set_value("5 günlük stok ile yeniden planlansın")
    at.button(key="lg_revise_btn").click().run()
    assert not at.exception
    revised_result = at.session_state["langgraph_workflow_result"]
    assert revised_result.awaiting_human_approval is True
    assert revised_result.workflow_status == "Revizyon Sonrası Onay Bekliyor"
    assert revised_result.draft_plan.revision_count == 1
    assert revised_result.draft_plan.support_days == 5

    # 3. Planı onayla ve SQLite durum senkronizasyonunu doğrula
    at.text_input(key="lg_decision_note").set_value("Revize plan uygun, onaylandı.")
    at.button(key="lg_approve_btn").click().run()
    assert not at.exception
    approved_result = at.session_state["langgraph_workflow_result"]
    assert approved_result.awaiting_human_approval is False
    assert approved_result.workflow_status == "Onaylandı"
    assert any("onaylandı" in msg.value.lower() for msg in at.success)

    saved_incidents = list_priority_incidents(db_path=temp_db)
    approved_inc = next(
        inc for inc in saved_incidents if inc["id"] == approved_result.draft_plan.incident_id
    )
    assert approved_inc["status"] == "Onaylandı"

    # 4. LangGraph akış şeması ve sınırlamalar toggle'ını doğrula
    at.toggle(key="show_langgraph_coordinator_limitations").set_value(True).run()
    assert not at.exception
    assert any("simülasyon koordinasyonu" in msg.value.lower() for msg in at.warning)


def test_harita_simulasyon_folium_and_disaster_scenarios_faz12(tmp_path, monkeypatch) -> None:
    """Harita ve simülasyon sayfasında FAZ 12 Folium harita, katman filtresi ve 3 afet senaryosunu doğrular."""
    temp_db = tmp_path / "apptest_faz12_map.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    at.switch_page("app_pages/harita_simulasyon.py").run()
    assert not at.exception
    assert len(at.metric) == 4
    assert at.session_state["active_simulation_result"] is None

    # 1. Deprem simülasyonunu şiddet 4 ile başlat
    at.segmented_control(key="sim_scenario_type").set_value("Deprem").run()
    at.slider(key="sim_intensity").set_value(4).run()
    at.button(key="run_simulation_btn").click().run()
    assert not at.exception
    sim_eq = at.session_state["active_simulation_result"]
    assert sim_eq is not None
    assert sim_eq.disaster_type == "Deprem"
    assert sim_eq.intensity == 4
    assert len(at.dataframe) == 2

    # 2. Sel ve Yangın senaryolarını çalıştır
    at.segmented_control(key="sim_scenario_type").set_value("Sel").run()
    at.button(key="run_simulation_btn").click().run()
    assert not at.exception
    assert at.session_state["active_simulation_result"].disaster_type == "Sel"

    at.segmented_control(key="sim_scenario_type").set_value("Yangın").run()
    at.button(key="run_simulation_btn").click().run()
    assert not at.exception
    assert at.session_state["active_simulation_result"].disaster_type == "Yangın"

    # 3. Harita katmanı filtresi ve sınırlamalar toggle'ı
    at.pills(key="map_active_layers").set_value(["İhbar noktaları", "Güvenli rotalar"]).run()
    assert not at.exception
    at.toggle(key="show_simulation_limitations").set_value(True).run()
    assert not at.exception
    assert any("sentetik senaryo verisi" in msg.value.lower() for msg in at.warning)

    # 4. Simülasyonu temizle
    at.button(key="clear_simulation_btn").click().run()
    assert not at.exception
    assert at.session_state["active_simulation_result"] is None


def test_e2e_full_user_journey_and_edge_cases_faz13(tmp_path, monkeypatch) -> None:
    """Uçtan uca kullanıcı yolculuğunu (ihbar -> panel -> LangGraph onay -> harita) ve kenar durumları doğrular."""
    from src.db import list_incidents

    temp_db = tmp_path / "apptest_faz13_e2e.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception
    assert at.title[0].value == "AFETNET ana ekran"

    # 1. İhbar sistemi: boş form gönderimi hata mesajı göstermeli, ardından geçerli kayıt eklenmeli
    at.switch_page("app_pages/ihbar_sistemi.py").run()
    assert not at.exception
    at.form_submit_button[0].click().run()
    assert not at.exception
    assert any("boş olamaz" in err.value.lower() for err in at.error)

    at.text_input(key="incident_title").set_value("Bornova merkezde yapısal çatlak ihbarı")
    at.text_input(key="incident_location").set_value("İzmir / Bornova")
    at.number_input(key="incident_affected_people").set_value(20)
    at.text_area(key="incident_description").set_value(
        "Şiddetli sarsıntı sonrası bina girişinde hasar ve tahliye ihtiyacı."
    )
    at.form_submit_button[0].click().run()
    assert not at.exception
    assert len(list_incidents(db_path=temp_db)) == 1

    # 2. Yönetim paneli: kayıt görünür, tüm filtreler kaldırıldığında sıfır kayıt güvenle gösterilir
    at.switch_page("app_pages/yonetim_paneli.py").run()
    assert not at.exception
    assert at.metric[0].value == "1"
    at.pills(key="dashboard_type_filter").set_value([]).run()
    assert not at.exception
    assert at.metric[0].value == "0"
    at.button(key="reset_dashboard_filters").click().run()
    assert not at.exception
    assert at.metric[0].value == "1"

    # 3. Uzman ajanlar: LangGraph koordinasyon akışını başlat ve onayla
    at.switch_page("app_pages/uzman_ajanlar.py").run()
    assert not at.exception
    at.button(key="lg_start_workflow_btn").click().run()
    assert not at.exception
    assert at.session_state["langgraph_workflow_result"].awaiting_human_approval is True
    at.button(key="lg_approve_btn").click().run()
    assert not at.exception
    assert at.session_state["langgraph_workflow_result"].workflow_status == "Onaylandı"

    # 4. Harita ve simülasyon: aktif simülasyon yokken 'Aktif simülasyon' seçimi bilgi uyarısı vermeli
    at.switch_page("app_pages/harita_simulasyon.py").run()
    assert not at.exception
    assert at.metric[0].value == "1"
    at.segmented_control(key="map_data_source").set_value("Aktif simülasyon").run()
    assert not at.exception
    assert any("simülasyon" in msg.value.lower() for msg in at.info)


def test_non_classifiable_incident_text_does_not_crash_ui_faz13(tmp_path, monkeypatch) -> None:
    """Sayı/noktalama ağırlıklı sınıflandırılamayan ihbar metinlerinin arayüzü çökertmediğini doğrular."""
    from src.db import create_incident

    temp_db = tmp_path / "apptest_faz13_non_classifiable.db"
    monkeypatch.setattr("src.db.database.DEFAULT_DB_PATH", temp_db)

    create_incident(
        title="12345",
        disaster_type="Deprem",
        location="İzmir / Konak",
        affected_people=4,
        severity="Orta",
        description="--- ve ile ---",
        db_path=temp_db,
    )

    at = AppTest.from_file(APP_PATH, default_timeout=30).run()
    assert not at.exception

    at.switch_page("app_pages/ihbar_sistemi.py").run()
    assert not at.exception

    at.switch_page("app_pages/yonetim_paneli.py").run()
    assert not at.exception
    priority_df = at.dataframe[0].value
    assert priority_df.iloc[0]["predicted_disaster_type"] == "Belirsiz"









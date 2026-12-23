"""AFETNET ekip koordinasyon ajanı birim testleri (FAZ 07)."""

from __future__ import annotations

import json
import pytest

from src.agents import (
    TEAM_TYPES,
    load_field_teams,
    recommend_team_for_incident,
    recommend_teams_for_incidents,
)
from src.db.database import SAMPLE_SIMULATION_INCIDENTS


def test_load_field_teams_covers_all_four_specialties_and_validates(tmp_path) -> None:
    """Örnek saha ekipleri veri setinin dört ana uzmanlığı içerdiğini ve doğrulama yaptığını test eder."""
    teams = load_field_teams()
    assert len(teams) >= 8

    loaded_types = {t.team_type for t in teams}
    assert loaded_types == set(TEAM_TYPES)

    for team in teams:
        assert team.personnel_count > 0
        assert team.capacity_people > 0
        assert len(team.capabilities) >= 1

    with pytest.raises(FileNotFoundError):
        load_field_teams(tmp_path / "missing_teams.json")

    invalid_file = tmp_path / "invalid_teams.json"
    invalid_file.write_text(json.dumps([{"team_id": "X-1"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="eksik alan"):
        load_field_teams(invalid_file)


def test_recommend_team_matches_primary_specialty_for_each_disaster_type() -> None:
    """Deprem, sel ve yangın ihbarlarında birincil uzmanlık ve yakın ekibin seçildiğini doğrular."""
    teams = load_field_teams()

    eq_rec = recommend_team_for_incident(
        {
            "title": "Bayraklı ağır hasarlı bina ihbarı",
            "disaster_type": "Deprem",
            "severity": "Yüksek",
            "location": "İzmir / Bayraklı",
            "affected_people": 20,
            "description": "Kolon hasarı ve mahsur kalma ihtimali.",
        },
        teams=teams,
    )
    assert eq_rec.primary_team is not None
    assert eq_rec.primary_team.team.team_id == "AK-01"
    assert eq_rec.primary_team.team.team_type == "Arama-Kurtarma"
    assert eq_rec.primary_team.match_score == 100.0
    assert eq_rec.primary_team.location_relation == "Aynı ilçe"

    flood_rec = recommend_team_for_incident(
        {
            "title": "Karşıyaka alt geçit su baskını",
            "disaster_type": "Sel",
            "severity": "Yüksek",
            "location": "İzmir / Karşıyaka",
            "affected_people": 25,
            "description": "Zemin katlarda yoğun su birikintisi.",
        },
        teams=teams,
    )
    assert flood_rec.primary_team is not None
    assert flood_rec.primary_team.team.team_id == "ST-01"
    assert flood_rec.primary_team.team.team_type == "Su Tahliye"
    assert flood_rec.primary_team.match_score == 100.0

    fire_rec = recommend_team_for_incident(
        {
            "title": "Menderes orman kenarı yangın",
            "disaster_type": "Yangın",
            "severity": "Kritik",
            "location": "İzmir / Menderes",
            "affected_people": 30,
            "description": "Rüzgârla yayılan alevler yerleşime yaklaşıyor.",
        },
        teams=teams,
    )
    assert fire_rec.primary_team is not None
    assert fire_rec.primary_team.team.team_id == "IT-01"
    assert fire_rec.primary_team.team.team_type == "İtfaiye"
    assert fire_rec.primary_team.match_score == 100.0


def test_recommend_team_prefers_available_over_busy_team() -> None:
    """Görevdeki yerel ekip yerine müsait durumda olan uygun arama-kurtarma ekibinin seçildiğini doğrular."""
    teams = load_field_teams()
    rec = recommend_team_for_incident(
        {
            "title": "Konak merkez yapısal çatlak",
            "disaster_type": "Deprem",
            "severity": "Yüksek",
            "location": "İzmir / Konak",
            "affected_people": 15,
            "description": "Artçı sonrası tahliye ve kontrol ihtiyacı.",
        },
        teams=teams,
    )
    assert rec.primary_team is not None
    assert rec.primary_team.team.status == "Müsait"
    assert rec.primary_team.team.team_id != "AK-03"


def test_recommend_team_capacity_shortfall_and_support_teams() -> None:
    """Kapasite aşımı ve kritik aciliyette uyarı ile yedek + sağlık destek ekibi önerisini doğrular."""
    teams = load_field_teams()
    rec = recommend_team_for_incident(
        {
            "title": "Bayraklı çok katlı bina çökmesi",
            "disaster_type": "Deprem",
            "severity": "Kritik",
            "location": "İzmir / Bayraklı",
            "affected_people": 45,
            "description": "Enkaz altında mahsur kalanlar ve yaralılar bildirildi.",
        },
        teams=teams,
    )
    assert rec.primary_team is not None
    assert rec.primary_team.team.team_id == "AK-01"
    assert rec.primary_team.capacity_coverage_pct < 100.0
    assert any("Kapasite açığı" in w for w in rec.primary_team.warnings)

    support_types = [s.team.team_type for s in rec.support_teams]
    assert "Arama-Kurtarma" in support_types
    assert "Sağlık" in support_types
    assert "Destek olarak" in rec.summary_rationale


def test_recommend_team_medical_keyword_triggers_health_support() -> None:
    """Orta aciliyette bile yaralı/yoğun duman sinyali varsa sağlık destek ekibi önerildiğini doğrular."""
    teams = load_field_teams()
    rec = recommend_team_for_incident(
        {
            "title": "Urla depoda duman çıkışı",
            "disaster_type": "Yangın",
            "severity": "Orta",
            "location": "İzmir / Urla",
            "affected_people": 4,
            "description": "Yoğun duman nedeniyle yaralı ve solunum güçlüğü bildirimi var.",
        },
        teams=teams,
    )
    assert rec.primary_team is not None
    assert rec.primary_team.team.team_type == "İtfaiye"
    assert any(s.team.team_type == "Sağlık" for s in rec.support_teams)


def test_recommend_team_rationale_limitations_and_validation() -> None:
    """Gerekçe metni, insan onayı bayrağı, sınırlamalar ve giriş doğrulamasını test eder."""
    teams = load_field_teams()
    rec = recommend_team_for_incident(SAMPLE_SIMULATION_INCIDENTS[0], teams=teams)

    assert rec.requires_human_approval is True
    assert len(rec.limitations) >= 3
    assert rec.primary_team is not None
    assert rec.primary_team.team.name in rec.summary_rationale
    assert rec.disaster_type in rec.summary_rationale
    assert rec.location in rec.summary_rationale

    with pytest.raises(ValueError, match="Geçersiz afet türü"):
        recommend_team_for_incident(
            {
                "title": "Geçersiz",
                "disaster_type": "Heyelan",
                "severity": "Orta",
                "location": "İzmir / Konak",
                "affected_people": 5,
                "description": "Test",
            },
            teams=teams,
        )

    with pytest.raises(ValueError, match="negatif"):
        recommend_team_for_incident(
            {
                "title": "Negatif kişi",
                "disaster_type": "Sel",
                "severity": "Orta",
                "location": "İzmir / Konak",
                "affected_people": -3,
                "description": "Test",
            },
            teams=teams,
        )


def test_recommend_teams_for_sample_simulation_incidents() -> None:
    """Tüm örnek simülasyon ihbarları için toplu ekip önerisinin hatasız çalıştığını doğrular."""
    recs = recommend_teams_for_incidents(SAMPLE_SIMULATION_INCIDENTS)
    assert len(recs) == len(SAMPLE_SIMULATION_INCIDENTS)
    for rec in recs:
        assert rec.primary_team is not None
        assert 0.0 < rec.primary_team.match_score <= 100.0
        assert rec.requires_human_approval is True

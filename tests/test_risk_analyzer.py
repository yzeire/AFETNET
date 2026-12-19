"""AFETNET açıklanabilir risk puanlama, öncelik seviyesi ve model sınırlamaları birim testleri (FAZ 06)."""

import pytest

from src.db import SAMPLE_SIMULATION_INCIDENTS
from src.models import (
    RISK_MODEL_LIMITATIONS,
    assess_incident_record,
    calculate_incident_risk,
    enrich_incidents_with_risk,
    resolve_priority_level,
)


def test_calculate_incident_risk_high_priority_earthquake_scenario() -> None:
    """Kritik deprem ve çoklu tehlike anahtar kelimelerinde P1 (100 puan tavanı) ve faktör kırılımını doğrular."""
    result = calculate_incident_risk(
        disaster_type="Deprem",
        severity="Kritik",
        affected_people=60,
        title="Çok katlı bina çöktü, enkaz altında mahsur kalanlar var",
        description="Yaralı vatandaşlar bildirildi, taşıyıcı kolon yıkıldı.",
    )

    assert result.risk_score == 100.0
    assert result.priority_code == "P1"
    assert result.priority_level == "P1 – Acil Müdahale"
    assert result.requires_human_approval is True
    assert len(result.factors) == 4
    assert sum(f.score for f in result.factors) == pytest.approx(result.risk_score, abs=0.1)
    assert sum(f.share_pct for f in result.factors) == pytest.approx(100.0, abs=0.2)
    assert "enkaz" in result.matched_keywords
    assert "mahsur kalma" in result.matched_keywords
    assert result.limitations == RISK_MODEL_LIMITATIONS
    assert len(result.limitations) >= 4


def test_calculate_incident_risk_low_medium_and_threshold_boundaries() -> None:
    """Düşük/orta riskli senaryoları ve P1–P4 eşik sınırlarını doğrular."""
    low_fire = calculate_incident_risk(
        disaster_type="Yangın",
        severity="Düşük",
        affected_people=0,
        title="Kırsal kontrol bildirimi",
        description="Küçük ölçekli soğutma kontrolü sürüyor.",
    )
    # Düşük (8) + 0 kişi (0) + Yangın (13) + 0 anahtar kelime = 21.0 -> P4
    assert low_fire.risk_score == 21.0
    assert low_fire.priority_code == "P4"
    assert low_fire.matched_keywords == ()

    medium_flood = calculate_incident_risk(
        disaster_type="Sel",
        severity="Orta",
        affected_people=10,
        title="Yan yolda su birikintisi",
        description="Kontrollü geçiş sağlanıyor.",
    )
    # Orta (18) + 10 kişi (6.0) + Sel (11) = 35.0 -> P3
    assert medium_flood.risk_score == 35.0
    assert medium_flood.priority_code == "P3"

    assert resolve_priority_level(0.0) == ("P4", "P4 – İzleme / Düşük")
    assert resolve_priority_level(24.9)[0] == "P4"
    assert resolve_priority_level(25.0)[0] == "P3"
    assert resolve_priority_level(49.9)[0] == "P3"
    assert resolve_priority_level(50.0)[0] == "P2"
    assert resolve_priority_level(74.9)[0] == "P2"
    assert resolve_priority_level(75.0)[0] == "P1"
    assert resolve_priority_level(100.0)[0] == "P1"


def test_calculate_incident_risk_turkish_keywords_and_validation() -> None:
    """Türkçe büyük harfli anahtar ifadelerin yakalandığını ve hatalı girdilerin reddedildiğini doğrular."""
    res = calculate_incident_risk(
        disaster_type="Yangın",
        severity="Yüksek",
        affected_people=25,
        title="İZMİR SANAYİ DEPOSUNDA KİMYASAL PATLAMA",
        description="ZEHİRLİ YOĞUN DUMAN NEDENİYLE ACİL TAHLİYE BAŞLADI.",
    )
    assert "kimyasal tehlike" in res.matched_keywords
    assert "patlama" in res.matched_keywords
    assert res.risk_score > 70.0

    with pytest.raises(ValueError, match="Geçersiz aciliyet"):
        calculate_incident_risk(
            disaster_type="Deprem",
            severity="Aşırı",
            affected_people=5,
        )

    with pytest.raises(ValueError, match="Geçersiz afet türü"):
        calculate_incident_risk(
            disaster_type="Çığ",
            severity="Orta",
            affected_people=5,
        )

    with pytest.raises(ValueError, match="negatif olamaz"):
        calculate_incident_risk(
            disaster_type="Sel",
            severity="Orta",
            affected_people=-2,
        )


def test_enrich_incidents_with_risk_on_sample_incidents() -> None:
    """Örnek simülasyon ihbarlarının açıklanabilir risk alanlarıyla zenginleştirildiğini doğrular."""
    enriched = enrich_incidents_with_risk(SAMPLE_SIMULATION_INCIDENTS)
    assert len(enriched) == len(SAMPLE_SIMULATION_INCIDENTS)

    for row in enriched:
        assert 0.0 <= row["risk_score"] <= 100.0
        assert row["priority_code"] in {"P1", "P2", "P3", "P4"}
        single = assess_incident_record(row)
        assert single.risk_score == row["computed_risk_score"]

"""AFETNET kaynak yönetim ajanı birim testleri (FAZ 08)."""

from __future__ import annotations

import json
import pytest

from src.agents import (
    DEPOT_STATUSES,
    RESOURCE_KEYS,
    ResourceDepot,
    estimate_incident_resource_needs,
    load_resource_depots,
    plan_resources_for_incident,
    plan_resources_for_incidents,
)
from src.db.database import SAMPLE_SIMULATION_INCIDENTS


def test_load_resource_depots_validates_dataset_and_errors(tmp_path) -> None:
    """Örnek depo veri setinin dört temel kaynağı ve tüm depo durumlarını içerdiğini doğrular."""
    depots = load_resource_depots()
    assert len(depots) >= 5

    statuses = {d.status for d in depots}
    assert statuses == set(DEPOT_STATUSES)

    for depot in depots:
        assert set(depot.stock.keys()) == set(RESOURCE_KEYS)
        assert all(qty >= 0 for qty in depot.stock.values())
        assert depot.dispatch_minutes >= 0

    with pytest.raises(FileNotFoundError):
        load_resource_depots(tmp_path / "missing_depots.json")

    invalid_file = tmp_path / "invalid_depots.json"
    invalid_file.write_text(json.dumps([{"depot_id": "DP-X"}]), encoding="utf-8")
    with pytest.raises(ValueError, match="eksik alan"):
        load_resource_depots(invalid_file)


def test_estimate_incident_resource_needs_scales_with_people_days_and_disaster_type() -> None:
    """Kaynak ihtiyacının kişi sayısı, destek günü, afet türü ve yaralı sinyaline göre arttığını doğrular."""
    base_inc = {
        "title": "Bayraklı yapısal hasar",
        "disaster_type": "Deprem",
        "severity": "Orta",
        "location": "İzmir / Bayraklı",
        "affected_people": 20,
        "description": "Kontrol ve geçici barınma ihtiyacı.",
    }
    needs_1d = estimate_incident_resource_needs(base_inc, support_days=1)
    needs_3d = estimate_incident_resource_needs(base_inc, support_days=3)

    assert set(needs_1d.keys()) == set(RESOURCE_KEYS)
    assert needs_3d["su"][0] > needs_1d["su"][0]
    assert needs_3d["gida"][0] > needs_1d["gida"][0]
    # Battaniye tek seferlik olduğundan gün sayısıyla değişmez
    assert needs_3d["battaniye"][0] == needs_1d["battaniye"][0]

    medical_inc = {
        **base_inc,
        "severity": "Kritik",
        "description": "Enkaz altında yaralı ve yoğun duman ihbarı var.",
    }
    needs_med = estimate_incident_resource_needs(medical_inc, support_days=3)
    assert needs_med["ilac"][0] > needs_3d["ilac"][0]
    assert "yaralı/duman sinyali" in needs_med["ilac"][1]

    zero_inc = {**base_inc, "affected_people": 0}
    needs_zero = estimate_incident_resource_needs(zero_inc, support_days=3)
    assert all(qty > 0 for qty, _ in needs_zero.values())


def test_plan_resources_prefers_same_district_active_depot_and_excludes_closed() -> None:
    """Aynı ilçedeki aktif deponun öncelikli seçildiğini ve kapalı depoların hariç tutulduğunu doğrular."""
    depots = load_resource_depots()
    plan = plan_resources_for_incident(
        {
            "title": "Bayraklı artçı hasar ihbarı",
            "disaster_type": "Deprem",
            "severity": "Yüksek",
            "location": "İzmir / Bayraklı",
            "affected_people": 20,
            "description": "Geçici barınma ve içme suyu ihtiyacı.",
        },
        depots=depots,
        support_days=3,
    )

    assert plan.has_shortage is False
    assert plan.overall_coverage_pct == 100.0
    assert plan.requires_human_approval is True
    assert len(plan.limitations) >= 3

    # Bayraklı'daki DP-01 aktif deposu tüm kalemleri tek başına karşılamalı
    used_depot_ids = {a.depot_id for a in plan.allocations}
    assert used_depot_ids == {"DP-01"}
    assert "DP-06" not in used_depot_ids
    assert any("Kapalı durumdaki depolar" in w for w in plan.warnings)


def test_plan_resources_detects_shortfall_and_multi_depot_allocation() -> None:
    """Büyük ölçekli ihbarda çoklu depo tahsisini ve eksik kaynak tespitini doğrular."""
    depots = load_resource_depots()
    plan = plan_resources_for_incident(
        {
            "title": "Büyük ölçekli deprem barınma ve ikmal ihtiyacı",
            "disaster_type": "Deprem",
            "severity": "Kritik",
            "location": "İzmir / Bayraklı",
            "affected_people": 450,
            "description": "Çok sayıda bina hasarlı, yaralı ve mahsur kalanlar var.",
        },
        depots=depots,
        support_days=3,
    )

    assert plan.has_shortage is True
    assert len(plan.shortage_items) >= 1
    assert plan.overall_coverage_pct < 100.0
    assert any("Stok yetersizliği" in w for w in plan.warnings)
    assert "Eksik kaynaklar" in plan.summary_rationale

    used_depot_ids = {a.depot_id for a in plan.allocations}
    assert len(used_depot_ids) >= 2
    assert "DP-06" not in used_depot_ids


def test_plan_resources_handles_all_closed_depots() -> None:
    """Tüm depolar kapalıyken %0 karşılama ve kritik eksik raporu üretildiğini doğrular."""
    closed_depot = ResourceDepot(
        depot_id="DP-99",
        name="Kapalı Test Deposu",
        location="İzmir / Konak",
        latitude=38.4189,
        longitude=27.1287,
        status="Kapalı",
        dispatch_minutes=15,
        stock={"su": 500, "gida": 200, "ilac": 50, "battaniye": 100},
    )
    plan = plan_resources_for_incident(
        {
            "title": "Konak su baskını",
            "disaster_type": "Sel",
            "severity": "Orta",
            "location": "İzmir / Konak",
            "affected_people": 10,
            "description": "Tahliye ve temiz su ihtiyacı.",
        },
        depots=[closed_depot],
        support_days=2,
    )
    assert plan.has_shortage is True
    assert plan.overall_coverage_pct == 0.0
    assert len(plan.allocations) == 0
    assert all(item.status == "Kritik Eksik" for item in plan.resource_needs)


def test_plan_resources_for_incidents_tracks_cumulative_stock_depletion() -> None:
    """Toplu planlamada kümülatif stok düşümünün ardışık ihbarlara yansıdığını doğrular."""
    small_depot = ResourceDepot(
        depot_id="DP-SMALL",
        name="Küçük Bölge Deposu",
        location="İzmir / Bayraklı",
        latitude=38.4622,
        longitude=27.1667,
        status="Aktif",
        dispatch_minutes=10,
        stock={"su": 400, "gida": 200, "ilac": 20, "battaniye": 50},
    )
    incidents = [
        {
            "title": "İlk ihbar",
            "disaster_type": "Sel",
            "severity": "Orta",
            "location": "İzmir / Bayraklı",
            "affected_people": 20,
            "description": "Su baskını.",
        },
        {
            "title": "İkinci ihbar",
            "disaster_type": "Sel",
            "severity": "Orta",
            "location": "İzmir / Bayraklı",
            "affected_people": 20,
            "description": "İkinci su baskını.",
        },
    ]

    plans = plan_resources_for_incidents(incidents, depots=[small_depot], support_days=1)
    assert len(plans) == 2
    assert plans[0].has_shortage is False
    # İkinci ihbar kalan stoktan karşılandığı için su/battaniyede azalma veya eksik oluşmalı
    first_water_avail = next(i.available_stock for i in plans[0].resource_needs if i.resource_key == "su")
    second_water_avail = next(i.available_stock for i in plans[1].resource_needs if i.resource_key == "su")
    assert second_water_avail < first_water_avail


def test_plan_resources_validation_and_sample_simulation_incidents() -> None:
    """Giriş doğrulama hatalarını ve tüm örnek simülasyon ihbarları için toplu planlamayı test eder."""
    with pytest.raises(ValueError, match="Geçersiz afet türü"):
        estimate_incident_resource_needs({"disaster_type": "Heyelan", "affected_people": 5})

    with pytest.raises(ValueError, match="negatif"):
        estimate_incident_resource_needs({"disaster_type": "Deprem", "affected_people": -2})

    with pytest.raises(ValueError, match="en az 1 gün"):
        estimate_incident_resource_needs({"disaster_type": "Deprem", "affected_people": 5}, support_days=0)

    plans = plan_resources_for_incidents(SAMPLE_SIMULATION_INCIDENTS)
    assert len(plans) == len(SAMPLE_SIMULATION_INCIDENTS)
    for plan in plans:
        assert plan.requires_human_approval is True
        assert len(plan.resource_needs) == 4
        assert 0.0 <= plan.overall_coverage_pct <= 100.0

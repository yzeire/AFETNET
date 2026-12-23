"""FAZ 10 – İhtiyaç ve yoğunluk eğilimi tahmin ajanı birim testleri."""

from __future__ import annotations

import pytest

from src.agents import (
    FORECAST_AGENT_LIMITATIONS,
    RESOURCE_KEYS,
    ResourceDepot,
    forecast_demand_and_trends,
)
from src.db import SAMPLE_SIMULATION_INCIDENTS


def test_forecast_handles_empty_incidents_safely() -> None:
    """Boş ihbar listesinde sıfır bazlı, hatasız ve insan onaylı tahmin raporu üretir."""
    report = forecast_demand_and_trends([], horizon_hours=24)
    assert report.analyzed_incident_count == 0
    assert report.overall_trend_direction == "Veri Yok"
    assert report.overall_intensity_index == 0.0
    assert report.time_buckets == ()
    assert report.hotspot_districts == ()
    assert report.requires_human_approval is True
    assert report.limitations == FORECAST_AGENT_LIMITATIONS
    assert len(report.resource_forecasts) == len(RESOURCE_KEYS)
    assert all(rf.projected_shortfall == 0 for rf in report.resource_forecasts)


def test_forecast_rejects_invalid_horizon() -> None:
    """Geçersiz tahmin ufkunun (0 veya >168 saat) reddedildiğini doğrular."""
    with pytest.raises(ValueError, match="Tahmin ufku"):
        forecast_demand_and_trends(SAMPLE_SIMULATION_INCIDENTS, horizon_hours=0)
    with pytest.raises(ValueError, match="Tahmin ufku"):
        forecast_demand_and_trends(SAMPLE_SIMULATION_INCIDENTS, horizon_hours=200)


def test_forecast_generates_time_buckets_trends_and_hotspots() -> None:
    """Örnek simülasyon ihbarlarıyla 24 saatlik dilimler, eğilimler ve sıcak noktalar üretilir."""
    report = forecast_demand_and_trends(SAMPLE_SIMULATION_INCIDENTS, horizon_hours=24)

    assert report.analyzed_incident_count == len(SAMPLE_SIMULATION_INCIDENTS)
    assert len(report.time_buckets) == 4  # 0-6, 6-12, 12-18, 18-24
    assert report.time_buckets[0].window_label == "0–6 saat"
    assert report.time_buckets[-1].window_label == "18–24 saat"
    assert report.projected_peak_affected_people > 0
    assert 0.0 < report.overall_intensity_index <= 100.0
    assert report.requires_human_approval is True

    # Afet türleri eksiksiz kapsanmalı
    trend_types = {t.disaster_type for t in report.disaster_trends}
    assert trend_types == {"Deprem", "Sel", "Yangın"}

    # Sıcak nokta ilçeleri yoğunluğa göre azalan sıralı olmalı
    assert len(report.hotspot_districts) >= 3
    scores = [h.projected_intensity_score for h in report.hotspot_districts]
    assert scores == sorted(scores, reverse=True)


def test_forecast_detects_stock_shortfall_and_depletion_hours() -> None:
    """Düşük stoklu depo verildiğinde kümülatif açık ve tükenme süresi hesaplanır."""
    tiny_depots = (
        ResourceDepot(
            depot_id="DEP-TEST",
            name="Küçük Test Deposu",
            location="İzmir / Konak",
            latitude=38.4189,
            longitude=27.1287,
            status="Aktif",
            dispatch_minutes=10,
            stock={"su": 50, "gida": 20, "ilac": 5, "battaniye": 10},
        ),
    )
    report = forecast_demand_and_trends(
        SAMPLE_SIMULATION_INCIDENTS,
        horizon_hours=24,
        depots=tiny_depots,
    )

    water_fc = next(r for r in report.resource_forecasts if r.resource_key == "su")
    assert water_fc.projected_shortfall > 0
    assert water_fc.risk_status == "Yetersiz"
    assert water_fc.estimated_depletion_hours is not None
    assert 0.0 <= water_fc.estimated_depletion_hours < 24.0
    assert any("stok açığı" in w.lower() for w in report.warnings)


def test_forecast_longer_horizon_increases_cumulative_water_need() -> None:
    """Tahmin ufku 6 saatten 48 saate çıktıkça kümülatif su ihtiyacının arttığını doğrular."""
    short_report = forecast_demand_and_trends(SAMPLE_SIMULATION_INCIDENTS, horizon_hours=6)
    long_report = forecast_demand_and_trends(SAMPLE_SIMULATION_INCIDENTS, horizon_hours=48)

    short_water = next(r for r in short_report.resource_forecasts if r.resource_key == "su")
    long_water = next(r for r in long_report.resource_forecasts if r.resource_key == "su")

    assert len(short_report.time_buckets) == 1
    assert len(long_report.time_buckets) == 8
    assert long_water.projected_total_need > short_water.projected_total_need

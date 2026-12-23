"""AFETNET ihtiyaç ve yoğunluk eğilimi tahmin ajanı (FAZ 10).

Kayıtlı afet ihbarlarının türü, aciliyeti, risk puanı ve etkilenen kişi
verilerinden kısa vadeli (6–48 saat) yoğunluk eğilimi, ilçe bazlı sıcak nokta
ve kümülatif kaynak ihtiyacı tahmini üretir.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Any

from src.agents.resource_manager import (
    RESOURCE_KEYS,
    RESOURCE_METADATA,
    ResourceDepot,
    estimate_incident_resource_needs,
    load_resource_depots,
)
from src.agents.team_coordinator import (
    DISASTER_TYPES,
    FieldTeam,
    _parse_city_district,
    load_field_teams,
)
from src.models.risk_analyzer import calculate_incident_risk

FORECAST_HORIZON_OPTIONS: tuple[int, ...] = (6, 12, 24, 48)
DEFAULT_FORECAST_STEP_HOURS = 6

# Afet türüne göre 6 saatlik dilimlerde kısa vadeli yoğunluk/artçı/yayılım çarpanları
DISASTER_HORIZON_CURVES: dict[str, tuple[float, ...]] = {
    "Deprem": (1.30, 1.20, 1.08, 0.96, 0.88, 0.82, 0.76, 0.72),
    "Sel": (1.12, 1.28, 1.22, 1.05, 0.92, 0.84, 0.78, 0.72),
    "Yangın": (1.35, 1.24, 1.06, 0.92, 0.82, 0.75, 0.70, 0.65),
}

SEVERITY_LOAD_MULTIPLIERS: dict[str, float] = {
    "Kritik": 1.30,
    "Yüksek": 1.15,
    "Orta": 1.00,
    "Düşük": 0.85,
}

STATUS_ACTIVITY_WEIGHTS: dict[str, float] = {
    "Yeni": 1.00,
    "İnceleniyor": 0.95,
    "Beklemede": 0.90,
    "Onaylandı": 0.65,
}

FORECAST_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Simülasyon tabanlı eğilim projeksiyonu: Kısa vadeli yoğunluk ve kaynak ihtiyacı tahminleri kayıtlı ihbar verileri ile deterministik afet yayılım katsayılarına dayanır; canlı meteoroloji, sismograf veya uydu verisi içermez.",
    "Statik depo ve ekip kapasitesi: Stok tükenme süresi ve ekip kapasite yükü, mevcut örnek depo stokları ve saha ekip listesi üzerinden hesaplanır; dışarıdan gelecek yeni sevkiyatlar otomatik eklenmez.",
    "İnsan onayı zorunluluğu: Tahmin çıktıları erken uyarı ve hazırlık amaçlı karar destek bilgisidir; yetkili insan onayı olmadan kaynak transferi veya operasyon kararı uygulanmaz.",
)


@dataclass(frozen=True)
class ForecastTimeBucket:
    """Belirli bir kısa vadeli zaman dilimi için yoğunluk ve kaynak tahmini."""

    window_label: str
    start_hour: int
    end_hour: int
    projected_incident_load: float
    projected_affected_people: int
    intensity_index: float
    intensity_level: str
    projected_resources: Mapping[str, int]


@dataclass(frozen=True)
class DisasterTrendSummary:
    """Afet türü bazında kısa vadeli eğilim ve tepe yük özeti."""

    disaster_type: str
    current_incident_count: int
    current_affected_people: int
    projected_peak_load: float
    trend_direction: str
    rationale: str


@dataclass(frozen=True)
class ResourceForecastSummary:
    """Kaynak kalemi bazında tahmin dönemi toplam ihtiyacı ve stok dayanım özeti."""

    resource_key: str
    label: str
    unit: str
    projected_total_need: int
    current_available_stock: int
    projected_shortfall: int
    projected_coverage_pct: float
    estimated_depletion_hours: float | None
    risk_status: str


@dataclass(frozen=True)
class DistrictHotspotForecast:
    """İlçe/bölge bazında yoğunlaşma ve öncelikli takip tahmini."""

    district: str
    incident_count: int
    affected_people: int
    avg_risk_score: float
    projected_intensity_score: float
    priority_note: str


@dataclass(frozen=True)
class DemandForecastReport:
    """Tahmin ajanının kısa vadeli ihtiyaç ve yoğunluk eğilimi raporu."""

    horizon_hours: int
    analyzed_incident_count: int
    total_current_affected_people: int
    projected_peak_affected_people: int
    peak_window_label: str
    overall_trend_direction: str
    overall_intensity_index: float
    time_buckets: tuple[ForecastTimeBucket, ...]
    disaster_trends: tuple[DisasterTrendSummary, ...]
    resource_forecasts: tuple[ResourceForecastSummary, ...]
    hotspot_districts: tuple[DistrictHotspotForecast, ...]
    team_capacity_utilization_pct: float
    summary_rationale: str
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    requires_human_approval: bool = True


def _intensity_level_from_index(index: float) -> str:
    if index >= 75.0:
        return "Kritik"
    if index >= 50.0:
        return "Yüksek"
    if index >= 25.0:
        return "Orta"
    return "Düşük"


def _curve_factor(disaster_type: str, step_index: int) -> float:
    curve = DISASTER_HORIZON_CURVES.get(disaster_type, DISASTER_HORIZON_CURVES["Deprem"])
    if step_index < len(curve):
        return curve[step_index]
    return curve[-1]


def _usable_depot_stock(depots: Sequence[ResourceDepot]) -> dict[str, int]:
    totals = {key: 0 for key in RESOURCE_KEYS}
    for depot in depots:
        if depot.status == "Kapalı":
            continue
        for key in RESOURCE_KEYS:
            totals[key] += max(0, int(depot.stock.get(key, 0)))
    return totals


def _available_team_capacity(teams: Sequence[FieldTeam]) -> int:
    total = 0
    for team in teams:
        if team.status == "Müsait":
            total += max(0, team.capacity_people)
        elif team.status == "Hazırlıkta":
            total += int(round(max(0, team.capacity_people) * 0.8))
    return total


def forecast_demand_and_trends(
    incidents: Sequence[Mapping[str, Any]],
    *,
    horizon_hours: int = 24,
    step_hours: int = DEFAULT_FORECAST_STEP_HOURS,
    depots: Sequence[ResourceDepot] | None = None,
    teams: Sequence[FieldTeam] | None = None,
) -> DemandForecastReport:
    """Kayıtlı ihbarlar üzerinden kısa vadeli ihtiyaç ve yoğunluk eğilimi tahmini üretir."""
    if horizon_hours < 1 or horizon_hours > 168:
        raise ValueError("Tahmin ufku 1 ile 168 saat arasında olmalıdır.")
    if step_hours < 1 or step_hours > horizon_hours:
        step_hours = min(horizon_hours, max(1, step_hours))

    depot_list = tuple(depots) if depots is not None else load_resource_depots()
    team_list = tuple(teams) if teams is not None else load_field_teams()
    usable_stock = _usable_depot_stock(depot_list)
    available_team_cap = _available_team_capacity(team_list)

    if not incidents:
        empty_resources = tuple(
            ResourceForecastSummary(
                resource_key=key,
                label=RESOURCE_METADATA[key]["label"],
                unit=RESOURCE_METADATA[key]["unit"],
                projected_total_need=0,
                current_available_stock=usable_stock[key],
                projected_shortfall=0,
                projected_coverage_pct=100.0,
                estimated_depletion_hours=None,
                risk_status="Yeterli",
            )
            for key in RESOURCE_KEYS
        )
        empty_trends = tuple(
            DisasterTrendSummary(
                disaster_type=dtype,
                current_incident_count=0,
                current_affected_people=0,
                projected_peak_load=0.0,
                trend_direction="Düşük / Sakin",
                rationale=f"{dtype} kategorisinde aktif ihbar bulunmuyor.",
            )
            for dtype in DISASTER_TYPES
        )
        return DemandForecastReport(
            horizon_hours=horizon_hours,
            analyzed_incident_count=0,
            total_current_affected_people=0,
            projected_peak_affected_people=0,
            peak_window_label="—",
            overall_trend_direction="Veri Yok",
            overall_intensity_index=0.0,
            time_buckets=(),
            disaster_trends=empty_trends,
            resource_forecasts=empty_resources,
            hotspot_districts=(),
            team_capacity_utilization_pct=0.0,
            summary_rationale=(
                "Tahmin üretilecek aktif veya kayıtlı ihbar bulunamadı. "
                "İhbar eklendiğinde kısa vadeli yoğunluk ve kaynak projeksiyonu otomatik hesaplanır."
            ),
            warnings=("Kayıtlı ihbar bulunmadığı için sıfır bazlı tahmin raporu üretildi.",),
            limitations=FORECAST_AGENT_LIMITATIONS,
            requires_human_approval=True,
        )

    # İhbar bazlı risk ve günlük temel kaynak ihtiyacını bir kez hesapla
    enriched_incidents: list[dict[str, Any]] = []
    for inc in incidents:
        disaster_type = str(inc.get("disaster_type", "Deprem"))
        severity = str(inc.get("severity", "Orta"))
        status = str(inc.get("status", "Yeni"))
        affected = max(0, int(inc.get("affected_people", 0) or 0))
        location = str(inc.get("location", "Belirtilmedi"))
        _, district = _parse_city_district(location)
        district_label = district.title() if district else location

        risk = calculate_incident_risk(
            disaster_type=disaster_type,
            severity=severity,
            affected_people=affected,
            title=str(inc.get("title", "")).strip(),
            description=str(inc.get("description", "")).strip(),
        )
        daily_needs = estimate_incident_resource_needs(inc, support_days=1)

        sev_mult = SEVERITY_LOAD_MULTIPLIERS.get(severity, 1.0)
        status_weight = STATUS_ACTIVITY_WEIGHTS.get(status, 0.9)
        base_load = (risk.risk_score / 40.0) * sev_mult * status_weight

        enriched_incidents.append(
            {
                "disaster_type": disaster_type,
                "severity": severity,
                "status": status,
                "affected_people": affected,
                "district": district_label,
                "risk_score": risk.risk_score,
                "base_load": base_load,
                "status_weight": status_weight,
                "daily_needs": daily_needs,
            }
        )

    # Zaman dilimleri (bucket) oluştur
    bucket_ranges: list[tuple[int, int]] = []
    cursor = 0
    while cursor < horizon_hours:
        next_cursor = min(horizon_hours, cursor + step_hours)
        bucket_ranges.append((cursor, next_cursor))
        cursor = next_cursor

    time_buckets: list[ForecastTimeBucket] = []
    cumulative_resources: dict[str, int] = {key: 0 for key in RESOURCE_KEYS}
    disaster_peak_loads: dict[str, float] = {dtype: 0.0 for dtype in DISASTER_TYPES}
    disaster_first_loads: dict[str, float] = {dtype: 0.0 for dtype in DISASTER_TYPES}

    for step_idx, (start_h, end_h) in enumerate(bucket_ranges):
        duration_hours = end_h - start_h
        day_fraction = duration_hours / 24.0

        bucket_load = 0.0
        bucket_people_float = 0.0
        bucket_res_float: dict[str, float] = {key: 0.0 for key in RESOURCE_KEYS}
        per_disaster_load: dict[str, float] = {dtype: 0.0 for dtype in DISASTER_TYPES}

        for item in enriched_incidents:
            dtype = item["disaster_type"]
            factor = _curve_factor(dtype, step_idx)
            inc_load = item["base_load"] * factor
            bucket_load += inc_load
            if dtype in per_disaster_load:
                per_disaster_load[dtype] += inc_load

            # Etkilenen kişi projeksiyonu (aktiflik ağırlığı + afet eğrisi)
            effective_people = max(item["affected_people"], 2) * item["status_weight"] * factor
            bucket_people_float += effective_people

            for key in RESOURCE_KEYS:
                daily_qty = item["daily_needs"][key][0]
                if key == "battaniye":
                    # Battaniye tek seferlik/kademeli dağıtılır; ilk pencerede ağırlıklı
                    blanket_share = 0.55 if step_idx == 0 else (0.15 * day_fraction)
                    bucket_res_float[key] += daily_qty * blanket_share * factor
                else:
                    bucket_res_float[key] += daily_qty * day_fraction * factor

        for dtype in DISASTER_TYPES:
            if step_idx == 0:
                disaster_first_loads[dtype] = per_disaster_load[dtype]
            disaster_peak_loads[dtype] = max(disaster_peak_loads[dtype], per_disaster_load[dtype])

        projected_people = int(math.ceil(bucket_people_float))
        bucket_resources = {
            key: int(math.ceil(bucket_res_float[key])) for key in RESOURCE_KEYS
        }
        for key in RESOURCE_KEYS:
            cumulative_resources[key] += bucket_resources[key]

        # 0–100 normalize yoğunluk indeksi (12.0 eşdeğer ihbar yükü = 100)
        intensity_index = round(min(100.0, (bucket_load / 12.0) * 100.0), 1)
        time_buckets.append(
            ForecastTimeBucket(
                window_label=f"{start_h}–{end_h} saat",
                start_hour=start_h,
                end_hour=end_h,
                projected_incident_load=round(bucket_load, 2),
                projected_affected_people=projected_people,
                intensity_index=intensity_index,
                intensity_level=_intensity_level_from_index(intensity_index),
                projected_resources=bucket_resources,
            )
        )

    peak_bucket = max(time_buckets, key=lambda b: (b.intensity_index, b.projected_affected_people))
    avg_intensity = round(
        sum(b.intensity_index for b in time_buckets) / len(time_buckets), 1
    )

    # Genel eğilim yönü
    if len(time_buckets) >= 2 and time_buckets[1].projected_incident_load > time_buckets[0].projected_incident_load * 1.03:
        overall_trend = "Artış Eğilimi"
    elif peak_bucket.intensity_index >= 60.0:
        overall_trend = "Yüksek Seyir"
    else:
        overall_trend = "Dengeli"

    # Afet türü bazında eğilim özeti
    disaster_trends: list[DisasterTrendSummary] = []
    for dtype in DISASTER_TYPES:
        dtype_items = [it for it in enriched_incidents if it["disaster_type"] == dtype]
        count = len(dtype_items)
        people = sum(it["affected_people"] for it in dtype_items)
        peak_load = round(disaster_peak_loads[dtype], 2)

        if count == 0:
            trend_dir = "Düşük / Sakin"
            rationale = f"{dtype} türünde kayıtlı aktif ihbar bulunmuyor."
        elif peak_load > disaster_first_loads[dtype] * 1.03:
            trend_dir = "Artış Eğilimi"
            rationale = (
                f"{count} {dtype.lower()} ihbarı ({people} kişi) için orta vadede "
                f"ikincil etki artışı öngörülüyor (tepe yük: {peak_load:.1f})."
            )
        elif peak_load >= 3.0:
            trend_dir = "Yüksek Seyir"
            rationale = (
                f"{count} {dtype.lower()} ihbarı ({people} kişi) ilk saatlerde "
                f"yüksek müdahale yoğunluğu gerektiriyor (tepe yük: {peak_load:.1f})."
            )
        else:
            trend_dir = "Dengeli"
            rationale = (
                f"{count} {dtype.lower()} ihbarı ({people} kişi) mevcut kapasiteyle "
                f"dengeli seyrediyor (tepe yük: {peak_load:.1f})."
            )

        disaster_trends.append(
            DisasterTrendSummary(
                disaster_type=dtype,
                current_incident_count=count,
                current_affected_people=people,
                projected_peak_load=peak_load,
                trend_direction=trend_dir,
                rationale=rationale,
            )
        )

    # Kaynak bazlı tahmin ve stok dayanım özeti
    resource_forecasts: list[ResourceForecastSummary] = []
    for key in RESOURCE_KEYS:
        need = cumulative_resources[key]
        stock = usable_stock[key]
        shortfall = max(0, need - stock)
        coverage_pct = 100.0 if need == 0 else round(min(100.0, (stock / need) * 100.0), 1)

        if need > 0 and stock < need:
            hourly_burn = need / float(horizon_hours)
            depletion_hours: float | None = round(stock / hourly_burn, 1) if hourly_burn > 0 else 0.0
        else:
            depletion_hours = None

        if shortfall > 0:
            risk_status = "Yetersiz"
        elif need > 0 and stock < need * 1.25:
            risk_status = "Kritik Eşik"
        else:
            risk_status = "Yeterli"

        resource_forecasts.append(
            ResourceForecastSummary(
                resource_key=key,
                label=RESOURCE_METADATA[key]["label"],
                unit=RESOURCE_METADATA[key]["unit"],
                projected_total_need=need,
                current_available_stock=stock,
                projected_shortfall=shortfall,
                projected_coverage_pct=coverage_pct,
                estimated_depletion_hours=depletion_hours,
                risk_status=risk_status,
            )
        )

    # İlçe/bölge bazlı sıcak nokta (hotspot) tahmini
    district_groups: dict[str, list[dict[str, Any]]] = {}
    for item in enriched_incidents:
        district_groups.setdefault(item["district"], []).append(item)

    hotspots: list[DistrictHotspotForecast] = []
    for district, items in district_groups.items():
        inc_count = len(items)
        people = sum(it["affected_people"] for it in items)
        avg_risk = round(sum(it["risk_score"] for it in items) / inc_count, 1)
        total_load = sum(it["base_load"] * _curve_factor(it["disaster_type"], 0) for it in items)
        intensity_score = round(min(100.0, (total_load / 4.5) * 100.0), 1)

        if intensity_score >= 70.0:
            note = "Öncelikli takviye ve yakın takip önerilir."
        elif intensity_score >= 40.0:
            note = "Orta-yüksek yoğunluk; ekip ve stok hazırlığı sürdürülmeli."
        else:
            note = "Dengeli yoğunluk; rutin izleme yeterli."

        hotspots.append(
            DistrictHotspotForecast(
                district=district,
                incident_count=inc_count,
                affected_people=people,
                avg_risk_score=avg_risk,
                projected_intensity_score=intensity_score,
                priority_note=note,
            )
        )

    hotspots.sort(
        key=lambda h: (-h.projected_intensity_score, -h.affected_people, h.district)
    )

    total_current_people = sum(it["affected_people"] for it in enriched_incidents)
    peak_people = peak_bucket.projected_affected_people
    team_util_pct = (
        round((peak_people / available_team_cap) * 100.0, 1)
        if available_team_cap > 0
        else (100.0 if peak_people > 0 else 0.0)
    )

    warnings: list[str] = []
    shortage_res = [r for r in resource_forecasts if r.projected_shortfall > 0]
    if shortage_res:
        labels = ", ".join(
            f"{r.label} ({r.projected_shortfall} {r.unit} eksik)" for r in shortage_res
        )
        warnings.append(
            f"Önümüzdeki {horizon_hours} saatlik kümülatif projeksiyonda stok açığı öngörülüyor: {labels}."
        )
    near_threshold_res = [r for r in resource_forecasts if r.risk_status == "Kritik Eşik"]
    if near_threshold_res:
        labels = ", ".join(r.label for r in near_threshold_res)
        warnings.append(
            f"Stok güvenlik tamponu (%25) altına yaklaşan kalemler: {labels}."
        )
    if team_util_pct >= 85.0:
        warnings.append(
            f"Öngörülen tepe etkilenen kişi sayısı ({peak_people} kişi), mevcut müsait/hazırlıkta "
            f"ekip kapasitesinin %{team_util_pct:.1f}'ine ulaşıyor; takviye planı önerilir."
        )
    if peak_bucket.intensity_level in {"Kritik", "Yüksek"}:
        warnings.append(
            f"En yüksek operasyon yoğunluğu {peak_bucket.window_label} diliminde bekleniyor "
            f"(yoğunluk indeksi: {peak_bucket.intensity_index:.1f}/100)."
        )

    top_district_text = (
        f"En yoğun bölge {hotspots[0].district} ({hotspots[0].incident_count} ihbar, "
        f"yoğunluk {hotspots[0].projected_intensity_score:.1f}/100)."
        if hotspots
        else ""
    )
    summary_rationale = (
        f"{len(enriched_incidents)} kayıtlı ihbar ({total_current_people} kişi) için "
        f"{horizon_hours} saatlik kısa vadeli eğilim '{overall_trend}' olarak hesaplandı. "
        f"Tepe yoğunluk {peak_bucket.window_label} aralığında {peak_bucket.intensity_index:.1f}/100 "
        f"({peak_bucket.intensity_level}) düzeyinde öngörülüyor. {top_district_text} "
        f"Tüm hazırlık ve takviye önerileri yetkili insan onayına tabidir."
    ).strip()

    return DemandForecastReport(
        horizon_hours=horizon_hours,
        analyzed_incident_count=len(enriched_incidents),
        total_current_affected_people=total_current_people,
        projected_peak_affected_people=peak_people,
        peak_window_label=peak_bucket.window_label,
        overall_trend_direction=overall_trend,
        overall_intensity_index=avg_intensity,
        time_buckets=tuple(time_buckets),
        disaster_trends=tuple(disaster_trends),
        resource_forecasts=tuple(resource_forecasts),
        hotspot_districts=tuple(hotspots),
        team_capacity_utilization_pct=team_util_pct,
        summary_rationale=summary_rationale,
        warnings=tuple(warnings),
        limitations=FORECAST_AGENT_LIMITATIONS,
        requires_human_approval=True,
    )

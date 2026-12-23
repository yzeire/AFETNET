"""AFETNET tahmin ajanı (FAZ 10).

Kayıtlı afet ihbarlarının tür, aciliyet, risk puanı ve etkilenen kişi
verilerine göre kısa vadeli (6–48 saat) yoğunluk ve kaynak ihtiyacı
eğilimlerini şeffaf kurallarla tahmin eder.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import math
from typing import Any

from src.agents.resource_manager import (
    BASE_BLANKETS_PER_PERSON,
    BASE_DAILY_FOOD_PACKS_PER_PERSON,
    BASE_DAILY_WATER_LITERS_PER_PERSON,
    BASE_PEOPLE_PER_MEDICAL_KIT,
    DISASTER_RESOURCE_MULTIPLIERS,
)
from src.agents.team_coordinator import DISASTER_TYPES
from src.models.risk_analyzer import calculate_incident_risk

FORECAST_HORIZONS: tuple[int, ...] = (6, 12, 24, 48)
INTENSITY_LEVELS: tuple[str, ...] = ("Düşük", "Orta", "Yüksek", "Kritik")

# Afet türüne göre 24 saatlik ek ihbar / yayılım katsayısı (simülasyon varsayımı)
DISASTER_24H_GROWTH_RATES: dict[str, float] = {
    "Deprem": 0.45,
    "Sel": 0.35,
    "Yangın": 0.50,
}

SEVERITY_PRESSURE_WEIGHTS: dict[str, float] = {
    "Kritik": 1.35,
    "Yüksek": 1.15,
    "Orta": 1.00,
    "Düşük": 0.80,
}

FORECAST_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Kural tabanlı simülasyon tahmini: Yoğunluk ve kaynak projeksiyonları yalnızca mevcut örnek ihbar kayıtlarına ve sabit yayılım katsayılarına dayanır; meteoroloji, sismik sensör veya uydu verisi içermez.",
    "Kısa vadeli ufuk: 6–48 saatlik öngörüler karar destek amaçlı ön hazırlık içindir; ani artçı sarsıntı, rüzgâr yönü değişimi veya baraj tahliyesi gibi kırılımları önceden bilemez.",
    "İnsan onayı zorunluluğu: Tahmin çıktıları otomatik stok siparişi veya ekip sevkiyatı başlatmaz; yetkili insan değerlendirmesi gerektirir.",
)


@dataclass(frozen=True)
class ForecastPoint:
    """Belirli bir zaman ufku için öngörülen ihbar, kişi ve kaynak ihtiyacı."""

    horizon_hours: int
    label: str
    projected_incidents: float
    projected_affected_people: int
    projected_water_liters: int
    projected_food_packs: int
    projected_medical_kits: int
    projected_blankets: int
    intensity_level: str


@dataclass(frozen=True)
class DisasterTrendSummary:
    """Afet türü bazında yoğunluk ve eğilim özeti."""

    disaster_type: str
    active_incidents: int
    total_affected_people: int
    average_risk_score: float
    growth_factor: float
    trend_direction: str
    projected_24h_incidents: float
    note: str


@dataclass(frozen=True)
class ForecastReport:
    """Tahmin ajanının kısa vadeli ihtiyaç ve yoğunluk raporu."""

    horizon_hours: int
    total_active_incidents: int
    total_affected_people: int
    overall_intensity: str
    trend_direction: str
    timeline: tuple[ForecastPoint, ...]
    disaster_trends: tuple[DisasterTrendSummary, ...]
    top_hotspot_locations: tuple[tuple[str, int], ...]
    summary_rationale: str
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]


def _classify_intensity(projected_incidents: float, projected_people: int, avg_risk: float) -> str:
    """Öngörülen ihbar, kişi ve ortalama risk puanına göre yoğunluk seviyesi belirler."""
    if projected_incidents == 0 and projected_people == 0:
        return "Düşük"
    if avg_risk >= 75.0 or projected_people >= 120 or projected_incidents >= 10:
        return "Kritik"
    if avg_risk >= 55.0 or projected_people >= 50 or projected_incidents >= 5:
        return "Yüksek"
    if avg_risk >= 35.0 or projected_people >= 15 or projected_incidents >= 2:
        return "Orta"
    return "Düşük"


def _determine_trend_direction(active_count: int, avg_risk: float, critical_ratio: float) -> str:
    """Aktif ihbar ve kritik oranına göre eğilim yönünü döndürür."""
    if active_count == 0:
        return "Stabil"
    if critical_ratio >= 0.35 or avg_risk >= 65.0:
        return "Artış"
    if avg_risk < 35.0 and critical_ratio == 0.0:
        return "Azalış"
    return "Stabil"


def forecast_disaster_needs(
    incidents: Sequence[Mapping[str, Any]],
    *,
    horizon_hours: int = 24,
) -> ForecastReport:
    """Kayıtlı ihbarlara göre kısa vadeli yoğunluk ve kaynak ihtiyacı tahmini üretir."""
    safe_horizon = max(6, min(int(horizon_hours), 72))
    active_incidents = [
        inc for inc in incidents if str(inc.get("status", "Yeni")).strip() != "Kapatıldı"
    ]

    if not active_incidents:
        empty_points = tuple(
            ForecastPoint(
                horizon_hours=h,
                label=f"+{h} saat",
                projected_incidents=0.0,
                projected_affected_people=0,
                projected_water_liters=0,
                projected_food_packs=0,
                projected_medical_kits=0,
                projected_blankets=0,
                intensity_level="Düşük",
            )
            for h in FORECAST_HORIZONS
            if h <= safe_horizon
        )
        return ForecastReport(
            horizon_hours=safe_horizon,
            total_active_incidents=0,
            total_affected_people=0,
            overall_intensity="Düşük",
            trend_direction="Stabil",
            timeline=empty_points,
            disaster_trends=(),
            top_hotspot_locations=(),
            summary_rationale=(
                "Aktif ihbar kaydı bulunmadığından kısa vadeli yoğunluk tahmini "
                "düşük ve stabil olarak değerlendirildi."
            ),
            warnings=("Tahmin doğruluğu için veritabanında en az bir aktif ihbar bulunmalıdır.",),
            limitations=FORECAST_AGENT_LIMITATIONS,
        )

    risk_scores: list[float] = []
    pressure_weights: list[float] = []
    location_counter: Counter[str] = Counter()
    by_disaster: dict[str, list[tuple[Mapping[str, Any], float]]] = {
        dtype: [] for dtype in DISASTER_TYPES
    }
    critical_count = 0
    total_affected = 0

    for inc in active_incidents:
        dtype = str(inc.get("disaster_type", "Deprem")).strip()
        if dtype not in DISASTER_TYPES:
            dtype = "Deprem"
        severity = str(inc.get("severity", "Orta")).strip()
        if severity not in SEVERITY_PRESSURE_WEIGHTS:
            severity = "Orta"
        affected = max(0, int(inc.get("affected_people", 0) or 0))
        risk_eval = calculate_incident_risk(
            disaster_type=dtype,
            severity=severity,
            affected_people=affected,
            title=str(inc.get("title", "") or ""),
            description=str(inc.get("description", "") or ""),
        )
        risk_val = float(inc.get("risk_score") or risk_eval.risk_score)
        risk_scores.append(risk_val)

        if severity == "Kritik" or risk_val >= 75.0:
            critical_count += 1
        pressure_weights.append(SEVERITY_PRESSURE_WEIGHTS.get(severity, 1.0))

        total_affected += affected

        loc = str(inc.get("location", "Belirtilmedi")).strip() or "Belirtilmedi"
        location_counter[loc] += 1

        if dtype not in by_disaster:
            by_disaster[dtype] = []
        by_disaster[dtype].append((inc, risk_val))

    avg_risk = sum(risk_scores) / len(risk_scores)
    avg_pressure = sum(pressure_weights) / len(pressure_weights)
    critical_ratio = critical_count / len(active_incidents)
    overall_trend = _determine_trend_direction(len(active_incidents), avg_risk, critical_ratio)

    # Afet türü bazlı eğilim özetleri
    disaster_trends: list[DisasterTrendSummary] = []
    weighted_growth_sum = 0.0
    for dtype, items in by_disaster.items():
        if not items:
            continue
        count = len(items)
        dtype_affected = sum(max(0, int(inc.get("affected_people", 0) or 0)) for inc, _ in items)
        dtype_avg_risk = sum(r for _, r in items) / count
        dtype_crit_ratio = sum(
            1 for inc, r in items if str(inc.get("severity", "")).strip() == "Kritik" or r >= 75.0
        ) / count
        base_rate = DISASTER_24H_GROWTH_RATES.get(dtype, 0.35)
        growth_factor = round(1.0 + base_rate * (0.7 + 0.6 * (dtype_avg_risk / 100.0)), 2)
        projected_24h = round(count * growth_factor, 1)
        direction = _determine_trend_direction(count, dtype_avg_risk, dtype_crit_ratio)
        weighted_growth_sum += (growth_factor - 1.0) * count

        if direction == "Artış":
            note = f"{dtype} ihbarlarında yüksek risk nedeniyle ek ekip ve yedek stok hazırlığı önerilir."
        elif direction == "Azalış":
            note = f"{dtype} yoğunluğu kontrollü; standart izleme yeterlidir."
        else:
            note = f"{dtype} ihbarları mevcut kaynak kapasitesiyle yakından izlenmelidir."

        disaster_trends.append(
            DisasterTrendSummary(
                disaster_type=dtype,
                active_incidents=count,
                total_affected_people=dtype_affected,
                average_risk_score=round(dtype_avg_risk, 1),
                growth_factor=growth_factor,
                trend_direction=direction,
                projected_24h_incidents=projected_24h,
                note=note,
            )
        )

    avg_24h_growth_rate = weighted_growth_sum / len(active_incidents)

    # Dominant afet türünün kaynak çarpanını kullanarak zaman çizelgesi üret
    dominant_dtype = max(
        disaster_trends,
        key=lambda item: (item.active_incidents, item.average_risk_score),
    ).disaster_type
    multipliers = DISASTER_RESOURCE_MULTIPLIERS.get(
        dominant_dtype,
        {"su": 1.15, "gida": 1.0, "ilac": 1.2, "battaniye": 1.2},
    )

    horizons_to_build = [h for h in FORECAST_HORIZONS if h <= safe_horizon]
    if safe_horizon not in horizons_to_build:
        horizons_to_build.append(safe_horizon)

    timeline: list[ForecastPoint] = []
    for hours in horizons_to_build:
        scale = hours / 24.0
        growth_multiplier = 1.0 + avg_24h_growth_rate * scale * avg_pressure
        proj_incidents = round(len(active_incidents) * growth_multiplier, 1)
        proj_people = int(math.ceil(max(total_affected, len(active_incidents) * 3) * growth_multiplier))
        days_factor = max(0.5, hours / 24.0)

        water = int(
            math.ceil(
                proj_people
                * BASE_DAILY_WATER_LITERS_PER_PERSON
                * days_factor
                * multipliers["su"]
            )
        )
        food = int(
            math.ceil(
                proj_people
                * BASE_DAILY_FOOD_PACKS_PER_PERSON
                * days_factor
                * multipliers["gida"]
            )
        )
        medical = int(
            math.ceil(
                (proj_people / BASE_PEOPLE_PER_MEDICAL_KIT)
                * multipliers["ilac"]
                * max(1.0, math.sqrt(days_factor))
            )
        )
        blankets = int(math.ceil(proj_people * BASE_BLANKETS_PER_PERSON * multipliers["battaniye"]))
        intensity = _classify_intensity(proj_incidents, proj_people, avg_risk)

        timeline.append(
            ForecastPoint(
                horizon_hours=hours,
                label=f"+{hours} saat",
                projected_incidents=proj_incidents,
                projected_affected_people=proj_people,
                projected_water_liters=water,
                projected_food_packs=food,
                projected_medical_kits=medical,
                projected_blankets=blankets,
                intensity_level=intensity,
            )
        )

    final_point = timeline[-1]
    top_hotspots = tuple(location_counter.most_common(3))

    warnings: list[str] = []
    if final_point.intensity_level == "Kritik":
        warnings.append(
            f"+{safe_horizon} saat ufkunda yoğunluk 'Kritik' seviyeye ulaşıyor; "
            "yedek ekip ve il dışı depo desteği planlanmalıdır."
        )
    if critical_ratio >= 0.4:
        warnings.append(
            f"Aktif ihbarların %{critical_ratio * 100:.0f} kadarı kritik/yüksek riskli; "
            "artış eğilimi lojistik stokları hızla tüketebilir."
        )
    if top_hotspots and top_hotspots[0][1] >= 2:
        warnings.append(
            f"En yoğun bölge '{top_hotspots[0][0]}' ({top_hotspots[0][1]} aktif ihbar); "
            "bölgesel yığılma riski izlenmelidir."
        )

    summary_rationale = (
        f"{len(active_incidents)} aktif ihbar ve {total_affected} etkilenen kişi verisine göre "
        f"+{safe_horizon} saat sonunda yaklaşık {final_point.projected_incidents:.1f} ihbar ve "
        f"{final_point.projected_affected_people} kişilik destek ihtiyacı öngörülüyor "
        f"(Yoğunluk: {final_point.intensity_level}, Eğilim: {overall_trend}). "
        f"Öngörülen temel ihtiyaç: {final_point.projected_water_liters} L su, "
        f"{final_point.projected_food_packs} paket gıda, {final_point.projected_medical_kits} ilaç kiti ve "
        f"{final_point.projected_blankets} battaniye."
    )

    return ForecastReport(
        horizon_hours=safe_horizon,
        total_active_incidents=len(active_incidents),
        total_affected_people=total_affected,
        overall_intensity=final_point.intensity_level,
        trend_direction=overall_trend,
        timeline=tuple(timeline),
        disaster_trends=tuple(disaster_trends),
        top_hotspot_locations=top_hotspots,
        summary_rationale=summary_rationale,
        warnings=tuple(warnings),
        limitations=FORECAST_AGENT_LIMITATIONS,
    )

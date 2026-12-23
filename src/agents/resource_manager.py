"""AFETNET kaynak yönetim ajanı (FAZ 08).

Su, gıda, ilaç ve battaniye gibi kritik stokları ihbar ihtiyaçlarıyla
karşılaştırarak şeffaf tahsis planı ve eksik kaynak raporu üretir.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any

from src.agents.team_coordinator import (
    DISASTER_TYPES,
    _has_medical_signal,
    _haversine_km,
    _parse_city_district,
    _resolve_incident_coords,
)
from src.models.risk_analyzer import calculate_incident_risk

DEFAULT_DEPOTS_PATH = Path(__file__).resolve().parents[2] / "data" / "sample_resource_depots.json"

RESOURCE_KEYS: tuple[str, ...] = ("su", "gida", "ilac", "battaniye")

RESOURCE_METADATA: dict[str, dict[str, str]] = {
    "su": {"label": "İçme suyu", "unit": "Litre"},
    "gida": {"label": "Gıda paketi", "unit": "Paket"},
    "ilac": {"label": "İlaç ve ilk yardım kiti", "unit": "Kit"},
    "battaniye": {"label": "Battaniye", "unit": "Adet"},
}

DEPOT_STATUSES: tuple[str, ...] = ("Aktif", "Sınırlı", "Kapalı")

DEPOT_STATUS_PRIORITY: dict[str, int] = {
    "Aktif": 0,
    "Sınırlı": 1,
    "Kapalı": 2,
}

DEPOT_STATUS_EXTRA_MINUTES: dict[str, int] = {
    "Aktif": 0,
    "Sınırlı": 12,
    "Kapalı": 999,
}

# Temel kişi başı insani yardım katsayıları (güvenli simülasyon varsayımları)
BASE_DAILY_WATER_LITERS_PER_PERSON = 4.0
BASE_DAILY_FOOD_PACKS_PER_PERSON = 2.0
BASE_PEOPLE_PER_MEDICAL_KIT = 5.0
BASE_BLANKETS_PER_PERSON = 1.0

# Afet türüne göre kaynak ağırlık çarpanları
DISASTER_RESOURCE_MULTIPLIERS: dict[str, dict[str, float]] = {
    "Deprem": {"su": 1.2, "gida": 1.0, "ilac": 1.3, "battaniye": 1.5},
    "Sel": {"su": 1.3, "gida": 1.0, "ilac": 1.1, "battaniye": 1.3},
    "Yangın": {"su": 1.1, "gida": 1.0, "ilac": 1.4, "battaniye": 0.8},
}

SEVERITY_RESOURCE_MULTIPLIERS: dict[str, float] = {
    "Kritik": 1.25,
    "Yüksek": 1.10,
    "Orta": 1.00,
    "Düşük": 0.85,
}

# Etkilenen kişi sayısı 0 bildirildiğinde uygulanacak saha ön tedbir paketi
PRECAUTIONARY_MIN_NEEDS: dict[str, int] = {
    "su": 20,
    "gida": 6,
    "ilac": 2,
    "battaniye": 5,
}

RESOURCE_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Örnek depo ve stok verisi: Depo konumları ve stok miktarları simülasyon amaçlı statik veri setinden okunur; gerçek zamanlı depo yönetim sistemi (WMS) veya AFAD lojistik entegrasyonu yoktur.",
    "Kural tabanlı ihtiyaç tahmini: Su, gıda, ilaç ve battaniye ihtiyaçları kişi sayısı, destek süresi, afet türü ve aciliyet katsayılarıyla tahmin edilir; mevsimsel hava durumu veya özel tıbbi ihtiyaçlar otomatik algılanmaz.",
    "İnsan onayı zorunluluğu: Üretilen depo tahsis önerileri ve eksik kaynak raporları yalnızca karar destek amaçlıdır; yetkili insan onayı olmadan gerçek stok düşümü veya sevkiyat başlatılmaz.",
)


@dataclass(frozen=True)
class ResourceDepot:
    """Örnek afet lojistik deposu ve stok kaydı."""

    depot_id: str
    name: str
    location: str
    latitude: float
    longitude: float
    status: str
    dispatch_minutes: int
    stock: Mapping[str, int]
    notes: str = ""


@dataclass(frozen=True)
class DepotAllocationItem:
    """Belirli bir depodan belirli bir kaynak için önerilen tahsis kalemi."""

    depot_id: str
    depot_name: str
    depot_location: str
    depot_status: str
    resource_key: str
    resource_label: str
    unit: str
    allocated_quantity: int
    remaining_depot_stock: int
    distance_km: float | None
    estimated_dispatch_minutes: int


@dataclass(frozen=True)
class ResourceNeedItem:
    """Tek bir kaynak kalemi için ihtiyaç, mevcut stok, tahsis ve eksik analizi."""

    resource_key: str
    label: str
    unit: str
    required_quantity: int
    available_stock: int
    allocated_quantity: int
    shortfall_quantity: int
    coverage_pct: float
    status: str
    calculation_note: str


@dataclass(frozen=True)
class ResourcePlan:
    """Bir ihbar için kaynak yönetim ajanının tahsis ve eksik kaynak raporu."""

    incident_title: str
    disaster_type: str
    severity: str
    location: str
    affected_people: int
    support_days: int
    risk_score: float
    priority_code: str
    resource_needs: tuple[ResourceNeedItem, ...]
    allocations: tuple[DepotAllocationItem, ...]
    shortage_items: tuple[ResourceNeedItem, ...]
    overall_coverage_pct: float
    has_shortage: bool
    summary_rationale: str
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    requires_human_approval: bool = True


def load_resource_depots(dataset_path: Path | str | None = None) -> tuple[ResourceDepot, ...]:
    """Örnek depo ve stok JSON veri setini okur ve doğrular."""
    path = Path(dataset_path) if dataset_path is not None else DEFAULT_DEPOTS_PATH
    if not path.exists():
        raise FileNotFoundError(f"Depo ve stok veri seti bulunamadı: {path}")

    raw_data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, list) or not raw_data:
        raise ValueError("Depo ve stok veri seti boş olmayan bir JSON listesi olmalıdır.")

    required_fields = {
        "depot_id",
        "name",
        "location",
        "latitude",
        "longitude",
        "status",
        "dispatch_minutes",
        "stock",
    }

    depots: list[ResourceDepot] = []
    seen_ids: set[str] = set()

    for idx, item in enumerate(raw_data):
        if not isinstance(item, dict):
            raise ValueError(f"Depo kaydı #{idx + 1} sözlük biçiminde olmalıdır.")

        missing = required_fields - set(item.keys())
        if missing:
            raise ValueError(f"Depo kaydı #{idx + 1} eksik alan içeriyor: {sorted(missing)}")

        depot_id = str(item["depot_id"]).strip()
        if not depot_id or depot_id in seen_ids:
            raise ValueError(f"Geçersiz veya tekrarlı depo kimliği: {depot_id!r}")
        seen_ids.add(depot_id)

        status = str(item["status"]).strip()
        if status not in DEPOT_STATUSES:
            raise ValueError(f"Geçersiz depo durumu ({depot_id}): {status!r}. Beklenen: {DEPOT_STATUSES}")

        dispatch_minutes = int(item["dispatch_minutes"])
        if dispatch_minutes < 0:
            raise ValueError(f"Sevkiyat süresi negatif olamaz ({depot_id}).")

        raw_stock = item["stock"]
        if not isinstance(raw_stock, dict):
            raise ValueError(f"Stok alanı sözlük biçiminde olmalıdır ({depot_id}).")

        missing_resources = set(RESOURCE_KEYS) - set(raw_stock.keys())
        if missing_resources:
            raise ValueError(
                f"Depo stok kaydı ({depot_id}) eksik kaynak türü içeriyor: {sorted(missing_resources)}"
            )

        parsed_stock: dict[str, int] = {}
        for key in RESOURCE_KEYS:
            qty = int(raw_stock[key])
            if qty < 0:
                raise ValueError(f"Stok miktarı negatif olamaz ({depot_id} / {key}).")
            parsed_stock[key] = qty

        depots.append(
            ResourceDepot(
                depot_id=depot_id,
                name=str(item["name"]).strip(),
                location=str(item["location"]).strip(),
                latitude=float(item["latitude"]),
                longitude=float(item["longitude"]),
                status=status,
                dispatch_minutes=dispatch_minutes,
                stock=parsed_stock,
                notes=str(item.get("notes", "")).strip(),
            )
        )

    return tuple(depots)


def estimate_incident_resource_needs(
    incident: Mapping[str, Any],
    *,
    support_days: int = 3,
) -> dict[str, tuple[int, str]]:
    """Bir ihbar için su, gıda, ilaç ve battaniye ihtiyacını gerekçesiyle hesaplar."""
    if support_days < 1:
        raise ValueError("Destek süresi (support_days) en az 1 gün olmalıdır.")

    disaster_type = str(incident.get("disaster_type", "")).strip()
    if disaster_type not in DISASTER_TYPES:
        raise ValueError(f"Geçersiz afet türü: {disaster_type!r}. Beklenen: {DISASTER_TYPES}")

    severity = str(incident.get("severity", "Orta")).strip()
    severity_mult = SEVERITY_RESOURCE_MULTIPLIERS.get(severity, 1.0)
    affected_people = int(incident.get("affected_people", 0))
    if affected_people < 0:
        raise ValueError("Etkilenen kişi sayısı negatif olamaz.")

    title = str(incident.get("title", "")).strip()
    description = str(incident.get("description", "")).strip()
    medical_signal = _has_medical_signal(title, description)

    if affected_people == 0:
        return {
            key: (
                PRECAUTIONARY_MIN_NEEDS[key],
                "Etkilenen kişi 0 bildirildi; saha ön keşif ve tedbir paketi uygulandı.",
            )
            for key in RESOURCE_KEYS
        }

    disaster_mults = DISASTER_RESOURCE_MULTIPLIERS[disaster_type]

    water_raw = (
        affected_people
        * BASE_DAILY_WATER_LITERS_PER_PERSON
        * support_days
        * disaster_mults["su"]
        * severity_mult
    )
    food_raw = (
        affected_people
        * BASE_DAILY_FOOD_PACKS_PER_PERSON
        * support_days
        * disaster_mults["gida"]
        * severity_mult
    )
    med_base = affected_people / BASE_PEOPLE_PER_MEDICAL_KIT
    med_signal_mult = 1.25 if medical_signal else 1.0
    med_raw = med_base * disaster_mults["ilac"] * severity_mult * med_signal_mult

    blanket_raw = (
        affected_people
        * BASE_BLANKETS_PER_PERSON
        * disaster_mults["battaniye"]
        * severity_mult
    )

    water_qty = max(1, math.ceil(water_raw))
    food_qty = max(1, math.ceil(food_raw))
    med_qty = max(1, math.ceil(med_raw))
    blanket_qty = max(1, math.ceil(blanket_raw))

    med_extra_note = " + yaralı/duman sinyali (×1.25)" if medical_signal else ""

    return {
        "su": (
            water_qty,
            (
                f"{affected_people} kişi × {BASE_DAILY_WATER_LITERS_PER_PERSON:.0f} L/gün × "
                f"{support_days} gün × {disaster_type} (×{disaster_mults['su']:.1f}) × "
                f"{severity} (×{severity_mult:.2f})"
            ),
        ),
        "gida": (
            food_qty,
            (
                f"{affected_people} kişi × {BASE_DAILY_FOOD_PACKS_PER_PERSON:.0f} paket/gün × "
                f"{support_days} gün × {disaster_type} (×{disaster_mults['gida']:.1f}) × "
                f"{severity} (×{severity_mult:.2f})"
            ),
        ),
        "ilac": (
            med_qty,
            (
                f"Her {BASE_PEOPLE_PER_MEDICAL_KIT:.0f} kişiye 1 kit × {disaster_type} "
                f"(×{disaster_mults['ilac']:.1f}) × {severity} (×{severity_mult:.2f}){med_extra_note}"
            ),
        ),
        "battaniye": (
            blanket_qty,
            (
                f"{affected_people} kişi × {BASE_BLANKETS_PER_PERSON:.0f} adet × {disaster_type} "
                f"(×{disaster_mults['battaniye']:.1f}) × {severity} (×{severity_mult:.2f})"
            ),
        ),
    }


def _rank_depots_for_incident(
    depots: Sequence[ResourceDepot],
    incident_location: str,
    incident_coords: tuple[float, float] | None,
) -> list[tuple[ResourceDepot, bool, float | None, int]]:
    """Kullanılabilir depoları aynı ilçe, durum, mesafe ve çıkış süresine göre sıralar."""
    _, inc_district = _parse_city_district(incident_location)
    ranked: list[tuple[ResourceDepot, bool, float | None, int]] = []

    for depot in depots:
        if depot.status == "Kapalı":
            continue

        _, depot_district = _parse_city_district(depot.location)
        same_district = bool(
            inc_district
            and depot_district
            and (inc_district == depot_district or inc_district in depot_district or depot_district in inc_district)
        )

        distance_km: float | None = None
        if incident_coords is not None:
            distance_km = _haversine_km(
                incident_coords[0],
                incident_coords[1],
                depot.latitude,
                depot.longitude,
            )

        travel_minutes = 4 if same_district else (int(round(distance_km * 1.6)) if distance_km is not None else 20)
        est_dispatch = max(1, depot.dispatch_minutes + DEPOT_STATUS_EXTRA_MINUTES[depot.status] + travel_minutes)
        ranked.append((depot, same_district, distance_km, est_dispatch))

    ranked.sort(
        key=lambda row: (
            DEPOT_STATUS_PRIORITY[row[0].status],
            0 if row[1] else 1,
            row[2] if row[2] is not None else 9999.0,
            row[3],
            row[0].depot_id,
        )
    )
    return ranked


def _plan_with_mutable_pool(
    incident: Mapping[str, Any],
    depots: Sequence[ResourceDepot],
    stock_pool: dict[str, dict[str, int]],
    *,
    support_days: int = 3,
) -> ResourcePlan:
    """Paylaşılan stok havuzu üzerinde tek ihbar için kaynak tahsis planı üretir."""
    disaster_type = str(incident.get("disaster_type", "")).strip()
    severity = str(incident.get("severity", "Orta")).strip()
    location = str(incident.get("location", "")).strip()
    title = str(incident.get("title", "")).strip()
    description = str(incident.get("description", "")).strip()
    affected_people = int(incident.get("affected_people", 0))

    needs_map = estimate_incident_resource_needs(incident, support_days=support_days)
    risk = calculate_incident_risk(
        disaster_type=disaster_type,
        severity=severity,
        affected_people=affected_people,
        title=title,
        description=description,
    )

    incident_coords = _resolve_incident_coords(incident)
    ranked_depots = _rank_depots_for_incident(depots, location, incident_coords)
    closed_depots = [d for d in depots if d.status == "Kapalı"]

    resource_needs: list[ResourceNeedItem] = []
    allocations: list[DepotAllocationItem] = []
    used_limited_depots: set[str] = set()

    for key in RESOURCE_KEYS:
        required_qty, calc_note = needs_map[key]
        meta = RESOURCE_METADATA[key]
        available_total = sum(stock_pool[d.depot_id][key] for d, _, _, _ in ranked_depots)

        remaining_need = required_qty
        allocated_total = 0

        for depot, _, distance_km, est_dispatch in ranked_depots:
            if remaining_need <= 0:
                break
            depot_avail = stock_pool[depot.depot_id][key]
            if depot_avail <= 0:
                continue

            take = min(remaining_need, depot_avail)
            stock_pool[depot.depot_id][key] = depot_avail - take
            allocated_total += take
            remaining_need -= take

            if depot.status == "Sınırlı":
                used_limited_depots.add(depot.name)

            allocations.append(
                DepotAllocationItem(
                    depot_id=depot.depot_id,
                    depot_name=depot.name,
                    depot_location=depot.location,
                    depot_status=depot.status,
                    resource_key=key,
                    resource_label=meta["label"],
                    unit=meta["unit"],
                    allocated_quantity=take,
                    remaining_depot_stock=stock_pool[depot.depot_id][key],
                    distance_km=distance_km,
                    estimated_dispatch_minutes=est_dispatch,
                )
            )

        shortfall = max(0, required_qty - allocated_total)
        coverage_pct = round((allocated_total / required_qty) * 100.0, 1) if required_qty > 0 else 100.0

        if shortfall == 0:
            item_status = "Yeterli"
        elif allocated_total > 0:
            item_status = "Kısmi"
        else:
            item_status = "Kritik Eksik"

        resource_needs.append(
            ResourceNeedItem(
                resource_key=key,
                label=meta["label"],
                unit=meta["unit"],
                required_quantity=required_qty,
                available_stock=available_total,
                allocated_quantity=allocated_total,
                shortfall_quantity=shortfall,
                coverage_pct=coverage_pct,
                status=item_status,
                calculation_note=calc_note,
            )
        )

    shortage_items = tuple(item for item in resource_needs if item.shortfall_quantity > 0)
    overall_coverage = round(
        sum(item.coverage_pct for item in resource_needs) / len(resource_needs),
        1,
    )
    has_shortage = len(shortage_items) > 0

    warnings: list[str] = []
    if not ranked_depots:
        warnings.append("Sevkiyata açık (Aktif/Sınırlı) depo bulunamadı; tüm kaynak kalemleri eksik durumdadır.")
    if shortage_items:
        shortage_desc = ", ".join(
            f"{item.label}: {item.shortfall_quantity} {item.unit}"
            for item in shortage_items
        )
        warnings.append(
            f"Stok yetersizliği tespit edildi ({shortage_desc}). Bölge dışı takviye veya acil tedarik önerilir."
        )
    if used_limited_depots:
        warnings.append(
            f"Sınırlı kapasiteli depolardan ({', '.join(sorted(used_limited_depots))}) tahsis planlandı; "
            "yükleme/çıkış süresi uzayabilir."
        )
    if closed_depots:
        closed_names = ", ".join(f"{d.depot_id} ({d.name})" for d in closed_depots)
        warnings.append(f"Kapalı durumdaki depolar hesaplama dışı bırakıldı: {closed_names}.")

    unique_depots = list(dict.fromkeys(f"{a.depot_name} ({a.depot_id})" for a in allocations))
    depot_summary = ", ".join(unique_depots) if unique_depots else "uygun aktif depo bulunamadı"

    if has_shortage:
        missing_text = ", ".join(
            f"{item.shortfall_quantity} {item.unit} {item.label.lower()}"
            for item in shortage_items
        )
        summary_rationale = (
            f"{disaster_type} ihbarı ({severity} aciliyet, risk puanı {risk.risk_score:.1f}/100, "
            f"{risk.priority_code}, {affected_people} etkilenen kişi, {support_days} günlük destek, {location}) "
            f"için genel kaynak karşılama oranı %{overall_coverage:.1f} olarak hesaplandı. "
            f"Tahsis planlanan depolar: {depot_summary}. Eksik kaynaklar: {missing_text}."
        )
    else:
        summary_rationale = (
            f"{disaster_type} ihbarı ({severity} aciliyet, risk puanı {risk.risk_score:.1f}/100, "
            f"{risk.priority_code}, {affected_people} etkilenen kişi, {support_days} günlük destek, {location}) "
            f"için su, gıda, ilaç ve battaniye ihtiyaçlarının tamamı (%100.0) mevcut stoklardan karşılanabilir. "
            f"Önerilen tahsis depoları: {depot_summary}."
        )

    return ResourcePlan(
        incident_title=title or f"{disaster_type} ihbarı",
        disaster_type=disaster_type,
        severity=severity,
        location=location,
        affected_people=affected_people,
        support_days=support_days,
        risk_score=risk.risk_score,
        priority_code=risk.priority_code,
        resource_needs=tuple(resource_needs),
        allocations=tuple(allocations),
        shortage_items=shortage_items,
        overall_coverage_pct=overall_coverage,
        has_shortage=has_shortage,
        summary_rationale=summary_rationale,
        warnings=tuple(warnings),
        limitations=RESOURCE_AGENT_LIMITATIONS,
        requires_human_approval=True,
    )


def plan_resources_for_incident(
    incident: Mapping[str, Any],
    depots: Sequence[ResourceDepot] | None = None,
    *,
    support_days: int = 3,
) -> ResourcePlan:
    """Tek bir afet ihbarı için depo stok karşılaştırması, tahsis önerisi ve eksik kaynak raporu üretir."""
    available_depots = tuple(depots) if depots is not None else load_resource_depots()
    if not available_depots:
        raise ValueError("Değerlendirilecek en az bir depo kaydı gereklidir.")

    stock_pool = {d.depot_id: dict(d.stock) for d in available_depots}
    return _plan_with_mutable_pool(incident, available_depots, stock_pool, support_days=support_days)


def plan_resources_for_incidents(
    incidents: Sequence[Mapping[str, Any]],
    depots: Sequence[ResourceDepot] | None = None,
    *,
    support_days: int = 3,
) -> list[ResourcePlan]:
    """Birden fazla ihbar için kümülatif stok düşümü yaparak sırayla kaynak planı üretir."""
    available_depots = tuple(depots) if depots is not None else load_resource_depots()
    if not available_depots:
        raise ValueError("Değerlendirilecek en az bir depo kaydı gereklidir.")

    stock_pool = {d.depot_id: dict(d.stock) for d in available_depots}
    return [
        _plan_with_mutable_pool(inc, available_depots, stock_pool, support_days=support_days)
        for inc in incidents
    ]

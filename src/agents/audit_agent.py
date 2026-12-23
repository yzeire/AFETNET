"""AFETNET denetim ajanı (FAZ 10).

Ekip koordinasyon (FAZ 07), kaynak yönetim (FAZ 08), rota hesaplama (FAZ 09)
ve tahmin (FAZ 10) ajanlarının çıktıları arasındaki tutarsızlıkları,
eksik kaynakları ve ulaşım çelişkilerini denetler.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from src.agents.forecast_agent import ForecastReport
from src.agents.resource_manager import ResourcePlan
from src.agents.route_planner import RoutePlan
from src.agents.team_coordinator import TeamRecommendation, _parse_city_district

AUDIT_STATUSES: tuple[str, ...] = ("Uyumlu", "Revizyon Önerilir", "Kritik Çelişki")
AUDIT_SEVERITIES: tuple[str, ...] = ("Kritik", "Uyarı", "Bilgi")

AUDIT_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Kural tabanlı çapraz denetim: Denetim ajanı yalnızca diğer simülasyon ajanlarının ürettiği yapısal alanları karşılaştırır; saha telsiz doğrulaması veya gerçek zamanlı sensör teyidi yapmaz.",
    "Karar destek kontrolü: Denetim raporu çelişkileri görünür kılar; revizyon veya onay kararını mutlaka yetkili insan operatör verir.",
)


@dataclass(frozen=True)
class AuditFinding:
    """Denetim ajanının tespit ettiği tek bir bulgu veya çelişki."""

    code: str
    severity: str
    category: str
    title: str
    detail: str
    recommendation: str


@dataclass(frozen=True)
class AuditReport:
    """Tüm uzman ajan çıktıları için çapraz tutarlılık denetim raporu."""

    incident_id: int | None
    incident_title: str
    status: str
    consistency_score: float
    human_approval_required: bool
    findings: tuple[AuditFinding, ...]
    critical_count: int
    warning_count: int
    info_count: int
    summary_rationale: str
    limitations: tuple[str, ...]


def audit_agent_outputs(
    incident: Mapping[str, Any],
    *,
    team_recommendation: TeamRecommendation | None,
    resource_plan: ResourcePlan | None,
    route_plan: RoutePlan | None,
    forecast_report: ForecastReport | None = None,
) -> AuditReport:
    """Ekip, kaynak, rota ve tahmin çıktıları arasındaki tutarlılığı denetler."""
    raw_id = incident.get("id")
    incident_id = int(raw_id) if raw_id is not None else None
    incident_title = str(incident.get("title", "İsimsiz ihbar")).strip() or "İsimsiz ihbar"
    disaster_type = str(incident.get("disaster_type", "Deprem")).strip()
    affected_people = max(0, int(incident.get("affected_people", 0) or 0))
    incident_location = str(incident.get("location", "")).strip()

    findings: list[AuditFinding] = []

    # 1. Ekip koordinasyon ajanı denetimi
    if team_recommendation is None or team_recommendation.primary_team is None:
        findings.append(
            AuditFinding(
                code="TEAM_MISSING",
                severity="Kritik",
                category="Ekip",
                title="Uygun ana saha ekibi önerilmedi",
                detail="Ekip koordinasyon ajanı bu ihbar için atanabilir bir ana ekip üretemedi.",
                recommendation="Saha ekip envanterini kontrol edin veya komşu il/ilçe destek ekibi tanımlayın.",
            )
        )
    else:
        primary_match = team_recommendation.primary_team
        team = primary_match.team
        if disaster_type and disaster_type not in team.supported_disasters:
            findings.append(
                AuditFinding(
                    code="TEAM_SPECIALTY_MISMATCH",
                    severity="Kritik",
                    category="Ekip",
                    title="Ekip uzmanlığı ile afet türü uyuşmuyor",
                    detail=(
                        f"Önerilen {team.name} ({team.team_type}) ekibinin desteklediği afetler "
                        f"({', '.join(team.supported_disasters)}) '{disaster_type}' ihbarıyla örtüşmüyor."
                    ),
                    recommendation="Afet türüne doğrudan uzmanlaşmış bir ana ekip seçin veya destek ekibi ekleyin.",
                )
            )
        if team.status == "Görevde":
            findings.append(
                AuditFinding(
                    code="TEAM_BUSY",
                    severity="Uyarı",
                    category="Ekip",
                    title="Önerilen ana ekip aktif görevde",
                    detail=f"{team.name} ({team.team_id}) şu an 'Görevde' durumunda görünüyor; çıkış gecikmesi yaşanabilir.",
                    recommendation="Müsait durumdaki ikinci adayı veya yedek ekibi değerlendirin.",
                )
            )
        if affected_people > team.capacity_people:
            total_capacity = team.capacity_people + sum(
                sup.team.capacity_people for sup in team_recommendation.support_teams
            )
            if affected_people > total_capacity:
                findings.append(
                    AuditFinding(
                        code="TEAM_CAPACITY_SHORTFALL",
                        severity="Uyarı",
                        category="Ekip",
                        title="Ekip kapasitesi etkilenen kişi sayısının altında",
                        detail=(
                            f"Etkilenen kişi sayısı ({affected_people}) önerilen ekiplerin toplam "
                            f"kapasitesini ({total_capacity} kişi) aşıyor."
                        ),
                        recommendation="Ek destek ekibi veya kademeli tahliye planı ekleyin.",
                    )
                )

    # 2. Kaynak yönetim ajanı denetimi
    if resource_plan is None:
        findings.append(
            AuditFinding(
                code="RESOURCE_PLAN_MISSING",
                severity="Kritik",
                category="Kaynak",
                title="Kaynak tahsis planı oluşturulmadı",
                detail="Kaynak yönetim ajanı çıktısı eksik olduğu için stok yeterliliği doğrulanamadı.",
                recommendation="Kaynak yönetim ajanını çalıştırarak depo tahsisini tamamlayın.",
            )
        )
    else:
        if resource_plan.has_shortage:
            shortage_labels = ", ".join(
                f"{item.label} (-{item.shortfall_quantity} {item.unit})"
                for item in resource_plan.shortage_items
            )
            severity = "Kritik" if resource_plan.overall_coverage_pct < 60.0 else "Uyarı"
            findings.append(
                AuditFinding(
                    code="RESOURCE_SHORTAGE",
                    severity=severity,
                    category="Kaynak",
                    title="Depo stoklarında eksik kaynak tespit edildi",
                    detail=(
                        f"Genel stok karşılama oranı %{resource_plan.overall_coverage_pct:.1f}. "
                        f"Eksik kalemler: {shortage_labels}."
                    ),
                    recommendation="İl dışı ikmal talebi oluşturun veya destek süresini kademeli planlayın.",
                )
            )
        if not resource_plan.allocations:
            findings.append(
                AuditFinding(
                    code="RESOURCE_NO_ALLOCATION",
                    severity="Kritik",
                    category="Kaynak",
                    title="Hiçbir depodan kaynak tahsisi yapılamadı",
                    detail="Aktif veya sınırlı depolarda kullanılabilir stok bulunamadı.",
                    recommendation="Kapalı depoların durumunu güncelleyin veya alternatif tedarik noktası ekleyin.",
                )
            )

    # 3. Rota hesaplama ajanı denetimi
    if route_plan is None:
        findings.append(
            AuditFinding(
                code="ROUTE_PLAN_MISSING",
                severity="Kritik",
                category="Rota",
                title="Ulaşım rotası hesaplanmadı",
                detail="Rota hesaplama ajanı çıktısı olmadığı için sevkiyat güzergâhı doğrulanamadı.",
                recommendation="Rota hesaplama ajanını çalıştırarak açık güzergâh belirleyin.",
            )
        )
    elif not route_plan.reachable or route_plan.primary_route is None:
        findings.append(
            AuditFinding(
                code="ROUTE_UNREACHABLE",
                severity="Kritik",
                category="Rota",
                title="Kapalı yollar nedeniyle karayolu ulaşımı sağlanamıyor",
                detail=(
                    f"{route_plan.origin_name} → {route_plan.destination_name} arasında "
                    f"açık karayolu güzergâhı bulunamadı ({len(route_plan.excluded_edges)} yol kapalı)."
                ),
                recommendation="Farklı bir başlangıç ekibi/deposu seçin veya hava/deniz tahliye seçeneğini değerlendirin.",
            )
        )
    else:
        primary_route = route_plan.primary_route
        if primary_route.risk_segment_count > 0:
            findings.append(
                AuditFinding(
                    code="ROUTE_RISKY_SEGMENTS",
                    severity="Uyarı",
                    category="Rota",
                    title="Önerilen rotada riskli yol segmenti bulunuyor",
                    detail=(
                        f"Ana rota {primary_route.risk_segment_count} adet 'Riskli' yol segmentinden geçiyor "
                        f"(Toplam tahmini süre: ~{primary_route.total_minutes:.0f} dk)."
                    ),
                    recommendation="Alternatif rotaları inceleyin ve saha yol teyidi olmadan sevkiyat başlatmayın.",
                )
            )

        # Çapraz denetim: Ekip kuş uçuşu ETA vs Dijkstra yol ağı süresi
        if team_recommendation is not None and team_recommendation.primary_team is not None:
            team_eta = float(team_recommendation.primary_team.estimated_eta_minutes)
            route_eta = float(primary_route.total_minutes)
            if abs(route_eta - team_eta) >= 20.0:
                findings.append(
                    AuditFinding(
                        code="CROSS_ETA_DISCREPANCY",
                        severity="Uyarı",
                        category="Tutarlılık",
                        title="Ekip tahmini varış süresi ile yol ağı süresi arasında fark var",
                        detail=(
                            f"Ekip ajanı kuş uçuşu ETA'yı ~{team_eta:.0f} dk hesaplarken "
                            f"Dijkstra rota ajanı ~{route_eta:.0f} dk öngörüyor."
                        ),
                        recommendation="Operasyon zamanlamasında kapalı yolları dikkate alan rota ajanı süresini esas alın.",
                    )
                )

        # Çapraz denetim: İhbar ilçesi ile rota hedefi uyumu
        _, inc_district = _parse_city_district(incident_location)
        if inc_district and inc_district.lower() not in route_plan.destination_name.lower():
            findings.append(
                AuditFinding(
                    code="CROSS_DESTINATION_NOTE",
                    severity="Bilgi",
                    category="Tutarlılık",
                    title="Rota hedef düğümü ihbar konumuna en yakın merkez olarak eşleştirildi",
                    detail=(
                        f"İhbar konumu '{incident_location}' için yol ağında '{route_plan.destination_name}' "
                        "düğümü hedef alındı."
                    ),
                    recommendation="Son kilometre (last-mile) erişimini yerel ekip teyidiyle doğrulayın.",
                )
            )

    # 4. Tahmin ajanı ile kaynak planı çapraz denetimi
    if forecast_report is not None and resource_plan is not None:
        if forecast_report.overall_intensity == "Kritik" and resource_plan.has_shortage:
            findings.append(
                AuditFinding(
                    code="FORECAST_SUPPLY_RISK",
                    severity="Uyarı",
                    category="Tutarlılık",
                    title="Kritik yoğunluk tahmini ile mevcut stok açığı birleşiyor",
                    detail=(
                        f"Tahmin ajanı +{forecast_report.horizon_hours} saat içinde 'Kritik' yoğunluk "
                        "öngörürken mevcut ihbarda şimdiden stok açığı bulunuyor."
                    ),
                    recommendation="Bölgesel takviye ve üst kademe lojistik talebini gecikmeden başlatın.",
                )
            )

    # 5. İnsan onayı güvenlik kapısı bilgisi (her zaman eklenir)
    findings.append(
        AuditFinding(
            code="HUMAN_APPROVAL_GATE",
            severity="Bilgi",
            category="Güvenlik",
            title="Yetkili insan onayı zorunlu",
            detail=(
                "Denetim tamamlandı; ancak AFETNET kapsam sınırı gereği ekip sevkiyatı, stok tahsisi ve "
                "rota planı yetkili insan onayı olmadan uygulanamaz."
            ),
            recommendation="Operasyon planını yetkili karar vericiye sunun ve onay/revizyon kaydı alın.",
        )
    )

    critical_count = sum(1 for f in findings if f.severity == "Kritik")
    warning_count = sum(1 for f in findings if f.severity == "Uyarı")
    info_count = sum(1 for f in findings if f.severity == "Bilgi")

    score = max(0.0, min(100.0, 100.0 - critical_count * 30.0 - warning_count * 12.0))
    if critical_count > 0:
        status = "Kritik Çelişki"
    elif warning_count > 0:
        status = "Revizyon Önerilir"
    else:
        status = "Uyumlu"

    summary_rationale = (
        f"Denetim sonucu: {status} (Tutarlılık puanı: {score:.1f}/100). "
        f"{critical_count} kritik çelişki, {warning_count} uyarı ve {info_count} bilgilendirme kaydı üretildi."
    )

    return AuditReport(
        incident_id=incident_id,
        incident_title=incident_title,
        status=status,
        consistency_score=round(score, 1),
        human_approval_required=True,
        findings=tuple(findings),
        critical_count=critical_count,
        warning_count=warning_count,
        info_count=info_count,
        summary_rationale=summary_rationale,
        limitations=AUDIT_AGENT_LIMITATIONS,
    )

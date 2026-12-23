"""AFETNET tutarlılık ve güvenlik denetim ajanı (FAZ 10).

Ekip koordinasyon (FAZ 07), kaynak yönetim (FAZ 08), rota hesaplama (FAZ 09)
ve tahmin ajanı (FAZ 10) çıktıları arasındaki çelişkileri, eksikleri ve insan
onayı güvenlik kapısını denetleyerek şeffaf bir denetim raporu üretir.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from src.agents.demand_forecaster import DemandForecastReport, forecast_demand_and_trends
from src.agents.resource_manager import (
    ResourceDepot,
    ResourcePlan,
    plan_resources_for_incident,
)
from src.agents.route_planner import (
    RoadNode,
    RoadSegment,
    RoutePlan,
    plan_route_for_incident,
)
from src.agents.team_coordinator import (
    PRIMARY_TEAM_TYPE_BY_DISASTER,
    FieldTeam,
    TeamRecommendation,
    recommend_team_for_incident,
)

AUDIT_SEVERITIES: tuple[str, ...] = ("Kritik", "Uyarı", "Bilgi", "Uygun")
AUDIT_OVERALL_STATUSES: tuple[str, ...] = (
    "Onaya Hazır",
    "Koşullu / Uyarı Var",
    "Revizyon Gerekli",
)

# Tutarlılık puanı (0–100) kesinti ağırlıkları
PENALTY_BY_SEVERITY: dict[str, float] = {
    "Kritik": 25.0,
    "Uyarı": 10.0,
    "Bilgi": 2.0,
    "Uygun": 0.0,
}

# Ekip kuş uçuşu ETA ile Dijkstra karayolu süresi arasındaki anlamlı fark eşiği
ETA_DISCREPANCY_MINUTES_THRESHOLD = 15.0

AUDIT_AGENT_LIMITATIONS: tuple[str, ...] = (
    "Kural tabanlı çapraz denetim: Denetim ajanı, uzman ajanların ürettiği yapısal çıktılar arasındaki mantıksal çelişkileri ve güvenlik kapılarını kontrol eder; saha gerçekliğini bağımsız sensörlerle doğrulamaz.",
    "Simülasyon verisi bağımlılığı: Denetim bulgularının doğruluğu ekip, depo ve yol ağı örnek veri setlerinin güncelliğine bağlıdır.",
    "İnsan onayı nihaidir: 'Onaya Hazır' sonucu otomatik uygulama anlamına gelmez; tüm kritik operasyon planları yetkili insan onayı olmadan yürürlüğe girmez.",
)


@dataclass(frozen=True)
class AuditFinding:
    """Denetim ajanının ürettiği tek bir kontrol bulgusu."""

    check_code: str
    category: str
    severity: str
    related_agents: tuple[str, ...]
    title: str
    detail: str
    recommended_action: str


@dataclass(frozen=True)
class AuditReport:
    """Bir ihbar için tüm uzman ajan çıktılarının çapraz denetim raporu."""

    incident_title: str
    disaster_type: str
    severity: str
    location: str
    overall_status: str
    consistency_score: float
    critical_count: int
    warning_count: int
    info_count: int
    passed_count: int
    findings: tuple[AuditFinding, ...]
    audited_agents: tuple[str, ...]
    summary_rationale: str
    limitations: tuple[str, ...]
    requires_human_approval: bool = True


def _normalize_text(value: str) -> str:
    return value.strip().casefold()


def audit_incident_plans(
    incident: Mapping[str, Any],
    *,
    team_recommendation: TeamRecommendation | None = None,
    resource_plan: ResourcePlan | None = None,
    route_plan: RoutePlan | None = None,
    forecast_report: DemandForecastReport | None = None,
) -> AuditReport:
    """Ekip, kaynak, rota ve isteğe bağlı tahmin çıktıları arasındaki çelişkileri denetler."""
    inc_title = str(incident.get("title", "İsimsiz İhbar")).strip() or "İsimsiz İhbar"
    inc_disaster = str(incident.get("disaster_type", "Deprem"))
    inc_severity = str(incident.get("severity", "Orta"))
    inc_location = str(incident.get("location", "Belirtilmedi"))
    inc_affected = max(0, int(incident.get("affected_people", 0) or 0))

    findings: list[AuditFinding] = []
    audited_agents: list[str] = []

    if team_recommendation is not None:
        audited_agents.append("Ekip Koordinasyon (FAZ 07)")
    if resource_plan is not None:
        audited_agents.append("Kaynak Yönetim (FAZ 08)")
    if route_plan is not None:
        audited_agents.append("Rota Hesaplama (FAZ 09)")
    if forecast_report is not None:
        audited_agents.append("Tahmin Ajanı (FAZ 10)")

    # AUD-01: İnsan onayı güvenlik kapısı kontrolü
    approval_violations: list[str] = []
    if team_recommendation is not None and not team_recommendation.requires_human_approval:
        approval_violations.append("Ekip Koordinasyon")
    if resource_plan is not None and not resource_plan.requires_human_approval:
        approval_violations.append("Kaynak Yönetim")
    if route_plan is not None and not route_plan.requires_human_approval:
        approval_violations.append("Rota Hesaplama")
    if forecast_report is not None and not forecast_report.requires_human_approval:
        approval_violations.append("Tahmin Ajanı")

    if approval_violations:
        findings.append(
            AuditFinding(
                check_code="AUD-01",
                category="Güvenlik & Onay",
                severity="Kritik",
                related_agents=tuple(approval_violations),
                title="İnsan onayı zorunluluğu ihlali tespit edildi",
                detail=(
                    f"Şu ajan çıktılarında 'requires_human_approval=False' değeri saptandı: "
                    f"{', '.join(approval_violations)}."
                ),
                recommended_action=(
                    "Planı yürürlüğe almayın; tüm ajan çıktılarında insan onayı kapısını zorunlu kılın."
                ),
            )
        )
    else:
        findings.append(
            AuditFinding(
                check_code="AUD-01",
                category="Güvenlik & Onay",
                severity="Uygun",
                related_agents=tuple(audited_agents) or ("Denetim Ajanı",),
                title="İnsan onayı güvenlik kapısı doğrulandı",
                detail="Denetlenen tüm uzman ajan çıktıları yetkili insan onayı zorunluluğunu koruyor.",
                recommended_action="Onay öncesi standart değerlendirme akışına devam edilebilir.",
            )
        )

    # AUD-02: İhbar kimliği, afet türü ve etkilenen kişi tutarlılığı
    mismatch_notes: list[str] = []
    mismatch_agents: list[str] = []
    if team_recommendation is not None:
        if team_recommendation.disaster_type != inc_disaster:
            mismatch_notes.append(
                f"Ekip ajanı afet türü '{team_recommendation.disaster_type}' ≠ ihbar '{inc_disaster}'"
            )
            mismatch_agents.append("Ekip Koordinasyon")
        if team_recommendation.affected_people != inc_affected:
            mismatch_notes.append(
                f"Ekip ajanı etkilenen kişi ({team_recommendation.affected_people}) ≠ ihbar ({inc_affected})"
            )
            if "Ekip Koordinasyon" not in mismatch_agents:
                mismatch_agents.append("Ekip Koordinasyon")
        if _normalize_text(team_recommendation.location) != _normalize_text(inc_location):
            mismatch_notes.append(
                f"Ekip ajanı konumu '{team_recommendation.location}' ≠ ihbar '{inc_location}'"
            )
            if "Ekip Koordinasyon" not in mismatch_agents:
                mismatch_agents.append("Ekip Koordinasyon")

    if resource_plan is not None:
        if resource_plan.disaster_type != inc_disaster:
            mismatch_notes.append(
                f"Kaynak ajanı afet türü '{resource_plan.disaster_type}' ≠ ihbar '{inc_disaster}'"
            )
            mismatch_agents.append("Kaynak Yönetim")
        if resource_plan.affected_people != inc_affected:
            mismatch_notes.append(
                f"Kaynak ajanı etkilenen kişi ({resource_plan.affected_people}) ≠ ihbar ({inc_affected})"
            )
            if "Kaynak Yönetim" not in mismatch_agents:
                mismatch_agents.append("Kaynak Yönetim")
        if _normalize_text(resource_plan.location) != _normalize_text(inc_location):
            mismatch_notes.append(
                f"Kaynak ajanı konumu '{resource_plan.location}' ≠ ihbar '{inc_location}'"
            )
            if "Kaynak Yönetim" not in mismatch_agents:
                mismatch_agents.append("Kaynak Yönetim")

    if route_plan is not None and route_plan.disaster_type and route_plan.disaster_type != inc_disaster:
        mismatch_notes.append(
            f"Rota ajanı afet türü '{route_plan.disaster_type}' ≠ ihbar '{inc_disaster}'"
        )
        mismatch_agents.append("Rota Hesaplama")

    if mismatch_notes:
        findings.append(
            AuditFinding(
                check_code="AUD-02",
                category="Veri Tutarlılığı",
                severity="Kritik",
                related_agents=tuple(mismatch_agents),
                title="Ajan çıktıları arasında ihbar bilgisi uyuşmazlığı var",
                detail="; ".join(mismatch_notes) + ".",
                recommended_action=(
                    "Tüm uzman ajanları aynı güncel ihbar kaydı üzerinden yeniden çalıştırın."
                ),
            )
        )
    elif audited_agents:
        findings.append(
            AuditFinding(
                check_code="AUD-02",
                category="Veri Tutarlılığı",
                severity="Uygun",
                related_agents=tuple(audited_agents),
                title="İhbar temel bilgileri ajanlar arasında tutarlı",
                detail=(
                    f"Afet türü ({inc_disaster}), konum ({inc_location}) ve etkilenen kişi "
                    f"({inc_affected}) bilgileri denetlenen çıktılarla uyumlu."
                ),
                recommended_action="Ek düzeltme gerekmiyor.",
            )
        )

    # AUD-03: Ekip – Rota ulaşılabilirlik ve ETA tutarlılığı
    if team_recommendation is not None and route_plan is not None:
        primary_team = team_recommendation.primary_team
        if not route_plan.reachable:
            findings.append(
                AuditFinding(
                    check_code="AUD-03",
                    category="Ekip–Rota",
                    severity="Kritik",
                    related_agents=("Ekip Koordinasyon", "Rota Hesaplama"),
                    title="Ekip sevkiyatı öneriliyor ancak açık karayolu rotası yok",
                    detail=(
                        f"Ekip ajanı '{primary_team.team.name if primary_team else 'ekip'}' için "
                        f"karayolu sevkiyatı önerirken, rota ajanı {route_plan.origin_name} → "
                        f"{route_plan.destination_name} arasında kapalı yollar nedeniyle açık rota bulamadı."
                    ),
                    recommended_action=(
                        "Kapalı yolların açılmasını bekleyin, farklı çıkış üssü deneyin veya "
                        "hava/deniz tahliye alternatifini insan değerlendirmesine sunun."
                    ),
                )
            )
        elif primary_team is not None and route_plan.primary_route is not None:
            team_eta = float(primary_team.estimated_eta_minutes)
            route_minutes = float(route_plan.primary_route.total_minutes)
            eta_gap = route_minutes - team_eta
            if eta_gap >= ETA_DISCREPANCY_MINUTES_THRESHOLD:
                findings.append(
                    AuditFinding(
                        check_code="AUD-03",
                        category="Ekip–Rota",
                        severity="Uyarı",
                        related_agents=("Ekip Koordinasyon", "Rota Hesaplama"),
                        title="Ekip ETA tahmini ile karayolu rota süresi arasında belirgin fark var",
                        detail=(
                            f"Ekip ajanı kuş uçuşu ~{team_eta:.0f} dk varış öngörürken, "
                            f"Dijkstra karayolu rotası ~{route_minutes:.0f} dk sürüyor "
                            f"(+{eta_gap:.0f} dk gecikme)."
                        ),
                        recommended_action=(
                            "Operasyon takviminde karayolu rota süresini esas alın; "
                            "daha yakın bir destek ekibi seçeneğini değerlendirin."
                        ),
                    )
                )
            elif route_plan.primary_route.risk_segment_count > 0:
                findings.append(
                    AuditFinding(
                        check_code="AUD-03",
                        category="Ekip–Rota",
                        severity="Bilgi",
                        related_agents=("Ekip Koordinasyon", "Rota Hesaplama"),
                        title="Önerilen karayolu rotası riskli yol segmenti içeriyor",
                        detail=(
                            f"Ana rota ulaşılabilir (~{route_minutes:.0f} dk), ancak "
                            f"{route_plan.primary_route.risk_segment_count} adet 'Riskli' segmentten geçiyor."
                        ),
                        recommended_action=(
                            "Sevk öncesi saha yol güvenliği teyidi alın ve alternatif rotayı hazır tutun."
                        ),
                    )
                )
            else:
                findings.append(
                    AuditFinding(
                        check_code="AUD-03",
                        category="Ekip–Rota",
                        severity="Uygun",
                        related_agents=("Ekip Koordinasyon", "Rota Hesaplama"),
                        title="Ekip önerisi ile karayolu rotası uyumlu",
                        detail=(
                            f"Ekip tahmini (~{team_eta:.0f} dk) ve açık karayolu süresi "
                            f"(~{route_minutes:.0f} dk) kabul edilebilir aralıkta."
                        ),
                        recommended_action="Rota ve ekip planı birlikte onay sürecine taşınabilir.",
                    )
                )

    # AUD-04: Ekip uzmanlık, müsaitlik ve kapasite kontrolü
    if team_recommendation is not None:
        primary_team = team_recommendation.primary_team
        if primary_team is None:
            findings.append(
                AuditFinding(
                    check_code="AUD-04",
                    category="Ekip Yeterliliği",
                    severity="Kritik",
                    related_agents=("Ekip Koordinasyon",),
                    title="İhbar için uygun saha ekibi önerilemedi",
                    detail="Ekip koordinasyon ajanı geçerli bir ana ekip döndürmedi.",
                    recommended_action="Saha ekip veri setini kontrol edin veya komşu bölge takviyesi planlayın.",
                )
            )
        else:
            team_issues: list[str] = []
            issue_sev = "Uyarı"
            expected_type = PRIMARY_TEAM_TYPE_BY_DISASTER.get(inc_disaster)
            if primary_team.team.status == "Görevde":
                team_issues.append(
                    f"Önerilen ana ekip ({primary_team.team.team_id}) şu anda 'Görevde' durumunda"
                )
                if inc_severity in {"Kritik", "Yüksek"}:
                    issue_sev = "Kritik"
            if expected_type and primary_team.team.team_type != expected_type:
                team_issues.append(
                    f"Afet türü ({inc_disaster}) için birincil uzmanlık '{expected_type}' iken "
                    f"'{primary_team.team.team_type}' ekibi önerildi"
                )
            total_planned_cap = primary_team.team.capacity_people + sum(
                s.team.capacity_people for s in team_recommendation.support_teams
            )
            if inc_affected > 0 and total_planned_cap < inc_affected:
                team_issues.append(
                    f"Ana ve destek ekip toplam kapasitesi ({total_planned_cap} kişi), "
                    f"etkilenen kişi sayısının ({inc_affected} kişi) altında"
                )

            if team_issues:
                findings.append(
                    AuditFinding(
                        check_code="AUD-04",
                        category="Ekip Yeterliliği",
                        severity=issue_sev,
                        related_agents=("Ekip Koordinasyon",),
                        title="Önerilen ekip planında hazırlık/kapasite riski var",
                        detail="; ".join(team_issues) + ".",
                        recommended_action=(
                            "Ek destek ekibi veya komşu il/ilçe takviyesi ekleyerek planı revize edin."
                        ),
                    )
                )
            else:
                findings.append(
                    AuditFinding(
                        check_code="AUD-04",
                        category="Ekip Yeterliliği",
                        severity="Uygun",
                        related_agents=("Ekip Koordinasyon",),
                        title="Ekip uzmanlığı, müsaitliği ve kapasitesi yeterli",
                        detail=(
                            f"{primary_team.team.name} ({primary_team.team.status}) ve destek planı "
                            f"{inc_affected} kişilik ihbar ölçeğini karşılıyor."
                        ),
                        recommended_action="Ekip seçimi onaya uygun görünüyor.",
                    )
                )

    # AUD-05: Kaynak stok yeterliliği ve eksik kaynak denetimi
    if resource_plan is not None:
        if resource_plan.has_shortage:
            shortage_keys = {item.resource_key for item in resource_plan.shortage_items}
            shortage_summary = ", ".join(
                f"{item.label}: {item.shortfall_quantity} {item.unit}"
                for item in resource_plan.shortage_items
            )
            is_critical_shortage = (
                resource_plan.overall_coverage_pct < 70.0
                or (inc_severity == "Kritik" and bool(shortage_keys & {"su", "ilac"}))
            )
            findings.append(
                AuditFinding(
                    check_code="AUD-05",
                    category="Kaynak & Stok",
                    severity="Kritik" if is_critical_shortage else "Uyarı",
                    related_agents=("Kaynak Yönetim",),
                    title="Kaynak planında stok açığı tespit edildi",
                    detail=(
                        f"Genel karşılama oranı %{resource_plan.overall_coverage_pct:.1f}. "
                        f"Eksik kalemler: {shortage_summary}."
                    ),
                    recommended_action=(
                        "Bölge dışı takviye/acil tedarik talebini operasyon onay paketine ekleyin."
                    ),
                )
            )
        else:
            findings.append(
                AuditFinding(
                    check_code="AUD-05",
                    category="Kaynak & Stok",
                    severity="Uygun",
                    related_agents=("Kaynak Yönetim",),
                    title="Tekil ihbar kaynak ihtiyacı mevcut stoklarla karşılanıyor",
                    detail=(
                        f"{resource_plan.support_days} günlük destek için tüm kaynak kalemlerinde "
                        f"%100 stok karşılama sağlandı."
                    ),
                    recommended_action="Depo tahsis planı insan onayına sunulabilir.",
                )
            )

    # AUD-06: Kaynak depo tahsisi ile rota ulaşılabilirliği çelişkisi
    if resource_plan is not None and route_plan is not None:
        if resource_plan.allocations and not route_plan.reachable:
            findings.append(
                AuditFinding(
                    check_code="AUD-06",
                    category="Lojistik–Rota",
                    severity="Kritik",
                    related_agents=("Kaynak Yönetim", "Rota Hesaplama"),
                    title="Depo tahsisi planlandı ancak hedefe açık lojistik rotası yok",
                    detail=(
                        f"{len(resource_plan.allocations)} tahsis kalemi oluşturulmuş olmasına rağmen "
                        f"{route_plan.destination_name} hedefine açık karayolu bağlantısı bulunmuyor."
                    ),
                    recommended_action=(
                        "Alternatif aktarma noktası belirleyin veya kapalı yol açılmadan sevkiyatı başlatmayın."
                    ),
                )
            )
        elif any(a.depot_status == "Sınırlı" for a in resource_plan.allocations) and inc_severity == "Kritik":
            limited_depots = sorted(
                {a.depot_id for a in resource_plan.allocations if a.depot_status == "Sınırlı"}
            )
            findings.append(
                AuditFinding(
                    check_code="AUD-06",
                    category="Lojistik–Rota",
                    severity="Bilgi",
                    related_agents=("Kaynak Yönetim", "Rota Hesaplama"),
                    title="Kritik ihbarda 'Sınırlı' durumundaki depodan tahsis yapılıyor",
                    detail=(
                        f"Tahsis planı 'Sınırlı' statülü depolardan ({', '.join(limited_depots)}) "
                        "çıkış içeriyor; yükleme/çıkış süresinde gecikme yaşanabilir."
                    ),
                    recommended_action="Aktif depolardan yedek ikmal penceresini hazır tutun.",
                )
            )

    # AUD-07: Tahmin ajanı ile kaynak planı uyumu (isteğe bağlı)
    if forecast_report is not None and resource_plan is not None:
        forecast_shortages = [
            rf for rf in forecast_report.resource_forecasts if rf.projected_shortfall > 0
        ]
        if forecast_shortages and not resource_plan.has_shortage:
            shortage_names = ", ".join(
                f"{rf.label} ({rf.projected_shortfall} {rf.unit})"
                for rf in forecast_shortages
            )
            findings.append(
                AuditFinding(
                    check_code="AUD-07",
                    category="Tahmin Uyumu",
                    severity="Uyarı",
                    related_agents=("Kaynak Yönetim", "Tahmin Ajanı"),
                    title="Tekil ihbar yeterli görünse de kısa vadeli kümülatif tahmin stok açığı öngörüyor",
                    detail=(
                        f"Bu ihbar için kaynak planı %100 karşılama gösteriyor; ancak "
                        f"{forecast_report.horizon_hours} saatlik toplam eğilim tahmininde "
                        f"eksik öngörülüyor: {shortage_names}."
                    ),
                    recommended_action=(
                        "Stokları tekil ihbarda tüketmeden önce bölge genelinde erken ikmal talebi açın."
                    ),
                )
            )
        elif forecast_report.team_capacity_utilization_pct >= 90.0:
            findings.append(
                AuditFinding(
                    check_code="AUD-07",
                    category="Tahmin Uyumu",
                    severity="Bilgi",
                    related_agents=("Ekip Koordinasyon", "Tahmin Ajanı"),
                    title="Kısa vadeli tahmin ekip kapasitesinde yüksek doluluk öngörüyor",
                    detail=(
                        f"Tahmin edilen tepe ekip kapasite kullanımı "
                        f"%{forecast_report.team_capacity_utilization_pct:.1f} düzeyinde."
                    ),
                    recommended_action="Yedek vardiya ve çevre il destek hazırlığını planlayın.",
                )
            )

    # AUD-08: Eksik uzman ajan çıktısı kontrolü
    missing_core: list[str] = []
    if team_recommendation is None:
        missing_core.append("Ekip Koordinasyon (FAZ 07)")
    if resource_plan is None:
        missing_core.append("Kaynak Yönetim (FAZ 08)")
    if route_plan is None:
        missing_core.append("Rota Hesaplama (FAZ 09)")

    if missing_core:
        findings.append(
            AuditFinding(
                check_code="AUD-08",
                category="Kapsam",
                severity="Uyarı",
                related_agents=tuple(missing_core),
                title="Denetim kapsamı eksik (tüm temel ajan çıktıları sağlanmadı)",
                detail=f"Denetime dahil edilmeyen temel ajanlar: {', '.join(missing_core)}.",
                recommended_action=(
                    "Nihai insan onayı öncesinde ekip, kaynak ve rota ajanlarının tamamını çalıştırın."
                ),
            )
        )

    critical_count = sum(1 for f in findings if f.severity == "Kritik")
    warning_count = sum(1 for f in findings if f.severity == "Uyarı")
    info_count = sum(1 for f in findings if f.severity == "Bilgi")
    passed_count = sum(1 for f in findings if f.severity == "Uygun")

    total_penalty = sum(PENALTY_BY_SEVERITY.get(f.severity, 0.0) for f in findings)
    consistency_score = round(max(0.0, min(100.0, 100.0 - total_penalty)), 1)

    if critical_count > 0:
        overall_status = "Revizyon Gerekli"
    elif warning_count > 0:
        overall_status = "Koşullu / Uyarı Var"
    else:
        overall_status = "Onaya Hazır"

    summary_rationale = (
        f"'{inc_title}' ({inc_disaster} · {inc_location}) için {len(audited_agents)} uzman ajan "
        f"çıktısı denetlendi: {critical_count} kritik çelişki, {warning_count} uyarı, "
        f"{info_count} bilgi ve {passed_count} uygun kontrol sonucu üretildi. "
        f"Tutarlılık puanı {consistency_score:.1f}/100 ({overall_status}). "
        f"Nihai karar yetkili insan onayına tabidir."
    )

    return AuditReport(
        incident_title=inc_title,
        disaster_type=inc_disaster,
        severity=inc_severity,
        location=inc_location,
        overall_status=overall_status,
        consistency_score=consistency_score,
        critical_count=critical_count,
        warning_count=warning_count,
        info_count=info_count,
        passed_count=passed_count,
        findings=tuple(findings),
        audited_agents=tuple(audited_agents),
        summary_rationale=summary_rationale,
        limitations=AUDIT_AGENT_LIMITATIONS,
        requires_human_approval=True,
    )


def run_full_incident_audit(
    incident: Mapping[str, Any],
    *,
    all_incidents: Sequence[Mapping[str, Any]] | None = None,
    support_days: int = 3,
    horizon_hours: int = 24,
    optimization_mode: str = "Güvenli Rota",
    closed_edge_ids: Collection[str] = (),
    closed_node_ids: Collection[str] = (),
    teams: Sequence[FieldTeam] | None = None,
    depots: Sequence[ResourceDepot] | None = None,
    nodes: Sequence[RoadNode] | None = None,
    segments: Sequence[RoadSegment] | None = None,
) -> tuple[
    AuditReport,
    TeamRecommendation,
    ResourcePlan,
    RoutePlan,
    DemandForecastReport,
]:
    """Tek bir ihbar için FAZ 07–10 ajanlarını çalıştırır ve çapraz denetim raporu üretir."""
    team_rec = recommend_team_for_incident(incident, teams=teams)
    resource_plan = plan_resources_for_incident(
        incident,
        depots=depots,
        support_days=support_days,
    )
    origin_location = (
        team_rec.primary_team.team.base_location
        if team_rec.primary_team is not None
        else None
    )
    route_plan = plan_route_for_incident(
        incident,
        origin_location=origin_location,
        nodes=nodes,
        segments=segments,
        closed_edge_ids=closed_edge_ids,
        closed_node_ids=closed_node_ids,
        optimization_mode=optimization_mode,
    )
    forecast_source = all_incidents if all_incidents is not None else (incident,)
    forecast_report = forecast_demand_and_trends(
        forecast_source,
        horizon_hours=horizon_hours,
        depots=depots,
        teams=teams,
    )
    report = audit_incident_plans(
        incident,
        team_recommendation=team_rec,
        resource_plan=resource_plan,
        route_plan=route_plan,
        forecast_report=forecast_report,
    )
    return report, team_rec, resource_plan, route_plan, forecast_report

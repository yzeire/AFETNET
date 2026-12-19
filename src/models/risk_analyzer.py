"""AFETNET açıklanabilir risk puanlama ve öncelik değerlendirme modülü (FAZ 06)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

_TURKISH_LOWER_MAP = str.maketrans(
    {
        "İ": "i",
        "I": "ı",
        "Â": "a",
        "â": "a",
        "Î": "i",
        "î": "i",
        "Û": "u",
        "û": "u",
    }
)

SEVERITY_RISK_WEIGHTS: dict[str, float] = {
    "Kritik": 40.0,
    "Yüksek": 30.0,
    "Orta": 18.0,
    "Düşük": 8.0,
}
MAX_SEVERITY_SCORE = 40.0

DISASTER_TYPE_RISK_WEIGHTS: dict[str, tuple[float, str]] = {
    "Deprem": (15.0, "Yapısal çökme ve enkaz altında zaman-kritik arama-kurtarma riski"),
    "Yangın": (13.0, "Rüzgâr/yakıt kaynaklı hızlı yayılım ve duman maruziyeti riski"),
    "Sel": (11.0, "Su baskını, ulaşım kesintisi ve güvenli tahliye ihtiyacı riski"),
}
MAX_DISASTER_TYPE_SCORE = 15.0

AFFECTED_PEOPLE_SATURATION = 50
MAX_AFFECTED_PEOPLE_SCORE = 30.0

# (anahtar kök/ifade, gösterim etiketi, puan katkısı)
RISK_KEYWORD_RULES: tuple[tuple[str, str, float], ...] = (
    ("enkaz", "enkaz", 5.0),
    ("göçük", "göçük", 5.0),
    ("mahsur", "mahsur kalma", 5.0),
    ("çöktü", "yapısal çökme", 5.0),
    ("çökme", "çökme riski", 4.5),
    ("yıkıl", "yıkılma", 5.0),
    ("yaralı", "yaralı bildirimi", 5.0),
    ("can kaybı", "can kaybı riski", 5.0),
    ("patlama", "patlama", 4.5),
    ("kimyasal", "kimyasal tehlike", 4.5),
    ("zehirli", "zehirli duman/gaz", 4.5),
    ("karbonmonoksit", "karbonmonoksit riski", 4.5),
    ("doğalgaz", "doğalgaz hasarı", 4.0),
    ("hızlı yayılım", "hızlı yayılım", 4.0),
    ("hızla yayıl", "hızlı yayılım", 4.0),
    ("yan yat", "yan yatmış yapı", 4.0),
    ("kolon", "taşıyıcı kolon hasarı", 3.5),
    ("acil tahliye", "acil tahliye", 3.5),
    ("su altında", "su altında kalma", 3.5),
    ("yoğun duman", "yoğun duman", 3.0),
    ("yoğun siyah duman", "yoğun siyah duman", 3.5),
    ("alev", "aktif alev", 3.0),
    ("tahliye", "tahliye ihtiyacı", 2.5),
    ("ulaşım tamamen durdu", "ulaşım kesintisi", 3.0),
)
MAX_KEYWORD_SCORE = 15.0

PRIORITY_THRESHOLDS: tuple[tuple[float, str, str], ...] = (
    (75.0, "P1", "P1 – Acil Müdahale"),
    (50.0, "P2", "P2 – Yüksek Öncelik"),
    (25.0, "P3", "P3 – Orta Öncelik"),
    (0.0, "P4", "P4 – İzleme / Düşük"),
)

RISK_MODEL_LIMITATIONS: tuple[str, ...] = (
    "Sabit uzman ağırlıklı prototip: Risk puanı şeffaf ağırlıklarla (aciliyet maks. 40, etkilenen kişi maks. 30, afet türü maks. 15, anahtar kelimeler maks. 15) hesaplanır; tarihsel gerçek saha verisiyle kalibre edilmemiştir.",
    "İhbar beyanına bağımlılık: Kişi sayısı, ön aciliyet ve metin içeriği ihbar kaydına dayanır; doğrulanmamış, eksik veya tekrarlı ihbarlar puanı doğrudan değiştirebilir.",
    "Çevresel ve lojistik bağlam sınırı: Bina yaşı, zemin sınıfı, anlık meteoroloji (rüzgâr hızı, yağış debisi), saha ekibi uzaklığı ve hastane doluluğu bu puana dahil değildir.",
    "İnsan onayı zorunluluğu: Hesaplanan risk puanı ve öncelik seviyesi yalnızca karar destek çıktısıdır; yetkili insan değerlendirmesi olmadan otomatik saha kararına dönüştürülemez.",
)


@dataclass(frozen=True)
class RiskFactorContribution:
    """Risk puanını oluşturan tek bir faktörün şeffaf katkı detayı."""

    factor_key: str
    factor_label: str
    score: float
    max_score: float
    share_pct: float
    rationale: str


@dataclass(frozen=True)
class RiskAssessment:
    """Bir afet ihbarı için açıklanabilir risk puanı, öncelik seviyesi ve sınırlamalar."""

    risk_score: float
    priority_code: str
    priority_level: str
    factors: tuple[RiskFactorContribution, ...]
    matched_keywords: tuple[str, ...]
    summary_explanation: str
    limitations: tuple[str, ...]
    requires_human_approval: bool = True


def _normalize_turkish_lower(text: str) -> str:
    """Türkçe karakterleri koruyarak küçük harfe dönüştürür."""
    return text.translate(_TURKISH_LOWER_MAP).lower()


def resolve_priority_level(risk_score: float) -> tuple[str, str]:
    """`0–100` arası risk puanına karşılık gelen `(priority_code, priority_level)` çiftini döndürür."""
    clamped = max(0.0, min(100.0, float(risk_score)))
    for threshold, code, label in PRIORITY_THRESHOLDS:
        if clamped >= threshold:
            return code, label
    return "P4", "P4 – İzleme / Düşük"


def _score_keywords(title: str, description: str) -> tuple[float, tuple[str, ...]]:
    """Başlık ve açıklamada eşleşen kritik risk anahtar kelimelerini ve toplam puanını hesaplar."""
    combined = _normalize_turkish_lower(f"{title} {description}").strip()
    if not combined:
        return 0.0, ()

    matched_labels: list[str] = []
    seen_labels: set[str] = set()
    raw_score = 0.0

    for pattern, label, weight in RISK_KEYWORD_RULES:
        if pattern in combined and label not in seen_labels:
            seen_labels.add(label)
            matched_labels.append(label)
            raw_score += weight

    capped_score = round(min(MAX_KEYWORD_SCORE, raw_score), 1)
    return capped_score, tuple(matched_labels)


def calculate_incident_risk(
    *,
    disaster_type: str,
    severity: str,
    affected_people: int,
    title: str = "",
    description: str = "",
) -> RiskAssessment:
    """Verilen ihbar alanlarından açıklanabilir risk puanı (`0–100`) ve faktör dağılımı üretir."""
    if severity not in SEVERITY_RISK_WEIGHTS:
        raise ValueError(f"Geçersiz aciliyet seviyesi: {severity}")
    if disaster_type not in DISASTER_TYPE_RISK_WEIGHTS:
        raise ValueError(f"Geçersiz afet türü: {disaster_type}")
    if int(affected_people) < 0:
        raise ValueError("Etkilenen kişi sayısı negatif olamaz.")

    people_count = int(affected_people)
    severity_score = SEVERITY_RISK_WEIGHTS[severity]
    people_ratio = min(people_count, AFFECTED_PEOPLE_SATURATION) / AFFECTED_PEOPLE_SATURATION
    people_score = round(people_ratio * MAX_AFFECTED_PEOPLE_SCORE, 1)
    type_score, type_reason = DISASTER_TYPE_RISK_WEIGHTS[disaster_type]
    keyword_score, matched_keywords = _score_keywords(title, description)

    total_score = round(
        min(100.0, severity_score + people_score + type_score + keyword_score),
        1,
    )
    priority_code, priority_level = resolve_priority_level(total_score)

    def _share(part: float) -> float:
        return round((part / total_score) * 100.0, 1) if total_score > 0 else 0.0

    if people_count == 0:
        people_rationale = "Etkilenen kişi bildirilmedi (0 kişi → +0.0 puan)."
    elif people_count >= AFFECTED_PEOPLE_SATURATION:
        people_rationale = (
            f"Tahmini {people_count} etkilenen kişi ({AFFECTED_PEOPLE_SATURATION}+ kişi doygunluk tavanı → +{people_score:.1f} puan)."
        )
    else:
        people_rationale = (
            f"Tahmini {people_count} etkilenen kişi ({AFFECTED_PEOPLE_SATURATION} kişilik ölçekte doğrusal katkı → +{people_score:.1f} puan)."
        )

    if matched_keywords:
        shown_kw = ", ".join(matched_keywords[:5])
        keyword_rationale = (
            f"Metinde kritik risk ifadeleri tespit edildi ({shown_kw}) → +{keyword_score:.1f} puan (tavan {MAX_KEYWORD_SCORE:.0f})."
        )
    else:
        keyword_rationale = "Metinde ek yüksek tehlike anahtar ifadesi tespit edilmedi (+0.0 puan)."

    factors = (
        RiskFactorContribution(
            factor_key="severity",
            factor_label="Ön aciliyet seviyesi",
            score=severity_score,
            max_score=MAX_SEVERITY_SCORE,
            share_pct=_share(severity_score),
            rationale=f"İhbar ön aciliyet kademesi '{severity}' olarak bildirildi (+{severity_score:.1f} / {MAX_SEVERITY_SCORE:.0f} puan).",
        ),
        RiskFactorContribution(
            factor_key="affected_people",
            factor_label="Etkilenen kişi tahmini",
            score=people_score,
            max_score=MAX_AFFECTED_PEOPLE_SCORE,
            share_pct=_share(people_score),
            rationale=people_rationale,
        ),
        RiskFactorContribution(
            factor_key="disaster_type",
            factor_label="Afet türü temel riski",
            score=type_score,
            max_score=MAX_DISASTER_TYPE_SCORE,
            share_pct=_share(type_score),
            rationale=f"'{disaster_type}' kategorisi temel risk katsayısı: {type_reason} (+{type_score:.1f} / {MAX_DISASTER_TYPE_SCORE:.0f} puan).",
        ),
        RiskFactorContribution(
            factor_key="keywords",
            factor_label="Kritik anahtar kelimeler",
            score=keyword_score,
            max_score=MAX_KEYWORD_SCORE,
            share_pct=_share(keyword_score),
            rationale=keyword_rationale,
        ),
    )

    dominant = max(factors, key=lambda item: item.score)
    summary_explanation = (
        f"Toplam risk puanı {total_score:.1f}/100 ({priority_level}). "
        f"En yüksek katkı '{dominant.factor_label}' bileşeninden (+{dominant.score:.1f} puan, pay %{dominant.share_pct:.1f}) gelmektedir."
    )

    return RiskAssessment(
        risk_score=total_score,
        priority_code=priority_code,
        priority_level=priority_level,
        factors=factors,
        matched_keywords=matched_keywords,
        summary_explanation=summary_explanation,
        limitations=RISK_MODEL_LIMITATIONS,
        requires_human_approval=True,
    )


def assess_incident_record(record: Mapping[str, Any]) -> RiskAssessment:
    """Veritabanı ihbar sözlüğünden `RiskAssessment` hesaplar."""
    return calculate_incident_risk(
        disaster_type=str(record["disaster_type"]),
        severity=str(record["severity"]),
        affected_people=int(record.get("affected_people", 0)),
        title=str(record.get("title", "")),
        description=str(record.get("description", "")),
    )


def enrich_incidents_with_risk(
    incidents: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """İhbar listesini açıklanabilir risk puanı, öncelik seviyesi ve faktör özetiyle zenginleştirir."""
    enriched: list[dict[str, Any]] = []
    for item in incidents:
        row = dict(item)
        assessment = assess_incident_record(row)
        row["risk_score"] = (
            float(row["risk_score"])
            if row.get("risk_score") is not None
            else assessment.risk_score
        )
        row["computed_risk_score"] = assessment.risk_score
        row["priority_code"] = assessment.priority_code
        row["priority_level"] = assessment.priority_level
        row["matched_risk_keywords"] = list(assessment.matched_keywords)
        row["risk_summary"] = assessment.summary_explanation
        row["risk_assessment"] = assessment
        enriched.append(row)
    return enriched

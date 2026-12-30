"""AFETNET SQLite veritabanı bağlantısı, ihbar işlemleri ve yönetim paneli sorguları (FAZ 03–06)."""

from __future__ import annotations

from collections.abc import Sequence
import sqlite3
from pathlib import Path
from typing import Any

from src.models.risk_analyzer import calculate_incident_risk
from src.simulation.geocoding import resolve_location_coordinates

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "afetnet.db"

INCIDENT_TYPES: tuple[str, ...] = ("Deprem", "Sel", "Yangın")
INCIDENT_SEVERITIES: tuple[str, ...] = ("Düşük", "Orta", "Yüksek", "Kritik")
SEVERITY_PRIORITY_ORDER: tuple[str, ...] = ("Kritik", "Yüksek", "Orta", "Düşük")
INCIDENT_STATUSES: tuple[str, ...] = ("Yeni", "İnceleniyor", "Planlandı", "Onaylandı")
TIME_WINDOWS: tuple[str, ...] = ("Son 24 saat", "Son 7 gün", "Tüm kayıtlar")

SAMPLE_SIMULATION_INCIDENTS: tuple[dict[str, Any], ...] = (
    {
        "title": "Bayraklı merkezde çok katlı yapıda ağır hasar ihbarı",
        "disaster_type": "Deprem",
        "location": "İzmir / Bayraklı",
        "affected_people": 45,
        "severity": "Kritik",
        "description": "Simülasyon kaydı: Yan yatmış bina ve arama-kurtarma erişim ihtiyacı bildirildi.",
        "status": "Yeni",
    },
    {
        "title": "Bornova sanayi bağlantı yolunda trafo ve cephe hasarı",
        "disaster_type": "Deprem",
        "location": "İzmir / Bornova",
        "affected_people": 14,
        "severity": "Yüksek",
        "description": "Simülasyon kaydı: Artçı sarsıntı sonrası dış cephe kopması ve yol daralması.",
        "status": "İnceleniyor",
    },
    {
        "title": "Karşıyaka alt geçit ve sahil hattında su baskını",
        "disaster_type": "Sel",
        "location": "İzmir / Karşıyaka",
        "affected_people": 28,
        "severity": "Yüksek",
        "description": "Simülasyon kaydı: Yoğun yağış nedeniyle zemin katlarda tahliye ihtiyacı.",
        "status": "Yeni",
    },
    {
        "title": "Menemen tarım arazisi tahliye kanalı taşması",
        "disaster_type": "Sel",
        "location": "İzmir / Menemen",
        "affected_people": 6,
        "severity": "Orta",
        "description": "Simülasyon kaydı: Yan bağlantı yolunda su birikintisi, kontrollü geçiş sağlanıyor.",
        "status": "Planlandı",
    },
    {
        "title": "Menderes orman sınırında rüzgâr etkili yangın ihbarı",
        "disaster_type": "Yangın",
        "location": "İzmir / Menderes",
        "affected_people": 32,
        "severity": "Kritik",
        "description": "Simülasyon kaydı: Yerleşim hattına 600 metre mesafede hızlı yayılım riski.",
        "status": "İnceleniyor",
    },
    {
        "title": "Urla kırsal alanda otluk yangını kontrol ihbarı",
        "disaster_type": "Yangın",
        "location": "İzmir / Urla",
        "affected_people": 2,
        "severity": "Düşük",
        "description": "Simülasyon kaydı: Küçük ölçekli duman çıkışı, soğutma ekibi yönlendirme aşamasında.",
        "status": "Onaylandı",
    },
)

_CREATE_INCIDENTS_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    disaster_type TEXT NOT NULL CHECK (disaster_type IN ('Deprem', 'Sel', 'Yangın')),
    location TEXT NOT NULL,
    latitude REAL,
    longitude REAL,
    affected_people INTEGER NOT NULL DEFAULT 0 CHECK (affected_people >= 0),
    severity TEXT NOT NULL DEFAULT 'Orta' CHECK (severity IN ('Düşük', 'Orta', 'Yüksek', 'Kritik')),
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'Yeni' CHECK (status IN ('Yeni', 'İnceleniyor', 'Planlandı', 'Onaylandı')),
    risk_score REAL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

_CREATE_INDEXES_SQL = (
    "CREATE INDEX IF NOT EXISTS idx_incidents_disaster_type ON incidents (disaster_type);",
    "CREATE INDEX IF NOT EXISTS idx_incidents_status ON incidents (status);",
    "CREATE INDEX IF NOT EXISTS idx_incidents_created_at ON incidents (created_at DESC);",
)


def resolve_db_path(db_path: Path | str | None = None) -> Path:
    """Kullanılacak SQLite veritabanı dosya yolunu döndürür."""
    return Path(db_path) if db_path is not None else DEFAULT_DB_PATH


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """SQLite veritabanına satır sözlüğü desteğiyle bağlantı açar."""
    target = resolve_db_path(db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


from contextlib import contextmanager
from collections.abc import Iterator


@contextmanager
def _open_db(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """SQLite bağlantısını işlem bloğuyla açar ve blok sonunda kesin olarak kapatır."""
    conn = get_connection(db_path)
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> Path:
    """Veritabanı dosyasını ve `incidents` tablosunu oluşturur."""
    target = resolve_db_path(db_path)
    with _open_db(target) as conn:
        conn.execute(_CREATE_INCIDENTS_TABLE_SQL)
        for index_sql in _CREATE_INDEXES_SQL:
            conn.execute(index_sql)
        conn.commit()
    return target


def check_db_connection(db_path: Path | str | None = None) -> tuple[bool, int]:
    """SQLite bağlantısını doğrular ve `incidents` tablosundaki kayıt sayısını döndürür."""
    try:
        target = init_db(db_path)
        with _open_db(target) as conn:
            row = conn.execute("SELECT COUNT(*) AS total FROM incidents;").fetchone()
            total = int(row["total"]) if row is not None else 0
        return True, total
    except sqlite3.Error:
        return False, 0


def create_incident(
    title: str,
    disaster_type: str,
    location: str,
    affected_people: int,
    severity: str,
    description: str,
    latitude: float | None = None,
    longitude: float | None = None,
    status: str = "Yeni",
    risk_score: float | None = None,
    db_path: Path | str | None = None,
) -> int:
    """Yeni bir afet ihbarını açıklanabilir risk puanıyla birlikte SQLite `incidents` tablosuna ekler."""
    clean_title = title.strip()
    clean_location = location.strip()
    clean_description = description.strip()

    if not clean_title:
        raise ValueError("İhbar başlığı boş olamaz.")
    if not clean_location:
        raise ValueError("Konum bilgisi boş olamaz.")
    if not clean_description:
        raise ValueError("İhbar açıklaması boş olamaz.")
    if disaster_type not in INCIDENT_TYPES:
        raise ValueError(f"Geçersiz afet türü: {disaster_type}")
    if severity not in INCIDENT_SEVERITIES:
        raise ValueError(f"Geçersiz aciliyet seviyesi: {severity}")
    if status not in INCIDENT_STATUSES:
        raise ValueError(f"Geçersiz durum: {status}")
    if affected_people < 0:
        raise ValueError("Etkilenen kişi sayısı negatif olamaz.")

    resolved_risk_score = (
        round(float(risk_score), 1)
        if risk_score is not None
        else calculate_incident_risk(
            disaster_type=disaster_type,
            severity=severity,
            affected_people=int(affected_people),
            title=clean_title,
            description=clean_description,
        ).risk_score
    )
    if not 0.0 <= resolved_risk_score <= 100.0:
        raise ValueError("Risk puanı 0 ile 100 arasında olmalıdır.")

    resolved_lat = latitude
    resolved_lon = longitude
    if resolved_lat is None or resolved_lon is None:
        inferred_coords = resolve_location_coordinates(clean_location)
        if inferred_coords is not None:
            resolved_lat, resolved_lon = inferred_coords

    target = init_db(db_path)
    with _open_db(target) as conn:
        cursor = conn.execute(
            """
            INSERT INTO incidents (
                title, disaster_type, location, latitude, longitude,
                affected_people, severity, description, status, risk_score
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                clean_title,
                disaster_type,
                clean_location,
                resolved_lat,
                resolved_lon,
                int(affected_people),
                severity,
                clean_description,
                status,
                resolved_risk_score,
            ),
        )
        conn.commit()
        return int(cursor.lastrowid)


def get_incident_by_id(
    incident_id: int,
    db_path: Path | str | None = None,
) -> dict[str, Any] | None:
    """Verilen ID'ye sahip ihbar kaydını döndürür; yoksa `None` döner."""
    target = init_db(db_path)
    with _open_db(target) as conn:
        row = conn.execute(
            """
            SELECT id, title, disaster_type, location, latitude, longitude,
                   affected_people, severity, description, status, risk_score,
                   created_at, updated_at
            FROM incidents
            WHERE id = ?;
            """,
            (int(incident_id),),
        ).fetchone()
    return dict(row) if row is not None else None


def update_incident_status(
    incident_id: int,
    status: str,
    db_path: Path | str | None = None,
) -> bool:
    """Verilen ID'li ihbarın durumunu günceller; kayıt bulunduysa `True` döndürür."""
    if status not in INCIDENT_STATUSES:
        raise ValueError(f"Geçersiz durum: {status}")

    target = init_db(db_path)
    with _open_db(target) as conn:
        cursor = conn.execute(
            """
            UPDATE incidents
            SET status = ?, updated_at = datetime('now')
            WHERE id = ?;
            """,
            (status, int(incident_id)),
        )
        conn.commit()
        return cursor.rowcount > 0


def update_incident_risk_score(
    incident_id: int,
    risk_score: float,
    db_path: Path | str | None = None,
) -> bool:
    """Verilen ID'li ihbarın `risk_score` alanını günceller; kayıt bulunduysa `True` döndürür."""
    score_val = round(float(risk_score), 1)
    if not 0.0 <= score_val <= 100.0:
        raise ValueError("Risk puanı 0 ile 100 arasında olmalıdır.")

    target = init_db(db_path)
    with _open_db(target) as conn:
        cursor = conn.execute(
            """
            UPDATE incidents
            SET risk_score = ?, updated_at = datetime('now')
            WHERE id = ?;
            """,
            (score_val, int(incident_id)),
        )
        conn.commit()
        return cursor.rowcount > 0


def recalculate_all_risk_scores(
    db_path: Path | str | None = None,
    only_missing: bool = False,
) -> int:
    """Veritabanındaki ihbarların risk puanlarını açıklanabilir modele göre hesaplayıp günceller."""
    target = init_db(db_path)
    where_clause = "WHERE risk_score IS NULL" if only_missing else ""
    with _open_db(target) as conn:
        rows = conn.execute(
            f"""
            SELECT id, title, disaster_type, affected_people, severity, description
            FROM incidents
            {where_clause};
            """
        ).fetchall()

        updated_count = 0
        for row in rows:
            assessment = calculate_incident_risk(
                disaster_type=row["disaster_type"],
                severity=row["severity"],
                affected_people=int(row["affected_people"]),
                title=row["title"],
                description=row["description"],
            )
            conn.execute(
                """
                UPDATE incidents
                SET risk_score = ?, updated_at = datetime('now')
                WHERE id = ?;
                """,
                (assessment.risk_score, int(row["id"])),
            )
            updated_count += 1
        conn.commit()
    return updated_count


def list_incidents(
    db_path: Path | str | None = None,
    disaster_type: str | None = None,
    severity: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """`incidents` tablosundaki ihbarları en yeniden eskiye sıralı olarak döndürür."""
    target = init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []

    if disaster_type and disaster_type in INCIDENT_TYPES:
        clauses.append("disaster_type = ?")
        params.append(disaster_type)
    if severity and severity in INCIDENT_SEVERITIES:
        clauses.append("severity = ?")
        params.append(severity)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(int(limit))

    query = f"""
        SELECT id, title, disaster_type, location, latitude, longitude,
               affected_people, severity, description, status, risk_score,
               created_at, updated_at
        FROM incidents
        {where_sql}
        ORDER BY created_at DESC, id DESC
        LIMIT ?;
    """
    with _open_db(target) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def _build_dashboard_filter_sql(
    disaster_types: Sequence[str] | None = None,
    severities: Sequence[str] | None = None,
    time_window: str | None = None,
) -> tuple[str, list[Any]]:
    """Yönetim paneli sorguları için parametreli `WHERE` cümlesi üretir."""
    clauses: list[str] = []
    params: list[Any] = []

    if disaster_types is not None:
        valid_types = [item for item in disaster_types if item in INCIDENT_TYPES]
        if not valid_types:
            return "WHERE 1 = 0", []
        placeholders = ", ".join("?" for _ in valid_types)
        clauses.append(f"disaster_type IN ({placeholders})")
        params.extend(valid_types)

    if severities is not None:
        valid_severities = [item for item in severities if item in INCIDENT_SEVERITIES]
        if not valid_severities:
            return "WHERE 1 = 0", []
        placeholders = ", ".join("?" for _ in valid_severities)
        clauses.append(f"severity IN ({placeholders})")
        params.extend(valid_severities)

    if time_window == "Son 24 saat":
        clauses.append("created_at >= datetime('now', '-24 hours')")
    elif time_window == "Son 7 gün":
        clauses.append("created_at >= datetime('now', '-7 days')")
    elif time_window not in (None, "Tüm kayıtlar"):
        raise ValueError(f"Geçersiz zaman aralığı: {time_window}")

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    return where_sql, params


def list_priority_incidents(
    db_path: Path | str | None = None,
    disaster_types: Sequence[str] | None = None,
    severities: Sequence[str] | None = None,
    time_window: str | None = "Tüm kayıtlar",
    limit: int = 100,
) -> list[dict[str, Any]]:
    """İhbarları aciliyet seviyesi, risk puanı ve etkilenen kişi sayısına göre öncelik sırasıyla döndürür."""
    target = init_db(db_path)
    where_sql, params = _build_dashboard_filter_sql(
        disaster_types=disaster_types,
        severities=severities,
        time_window=time_window,
    )
    query_params = [*params, int(limit)]
    query = f"""
        SELECT id, title, disaster_type, location, latitude, longitude,
               affected_people, severity, description, status, risk_score,
               created_at, updated_at
        FROM incidents
        {where_sql}
        ORDER BY
            CASE severity
                WHEN 'Kritik' THEN 4
                WHEN 'Yüksek' THEN 3
                WHEN 'Orta' THEN 2
                WHEN 'Düşük' THEN 1
                ELSE 0
            END DESC,
            COALESCE(risk_score, -1.0) DESC,
            affected_people DESC,
            created_at DESC,
            id DESC
        LIMIT ?;
    """
    with _open_db(target) as conn:
        rows = conn.execute(query, query_params).fetchall()
    return [dict(row) for row in rows]


def get_dashboard_summary(
    db_path: Path | str | None = None,
    disaster_types: Sequence[str] | None = None,
    severities: Sequence[str] | None = None,
    time_window: str | None = "Tüm kayıtlar",
) -> dict[str, Any]:
    """Yönetim paneli KPI metriklerini ve afet türü / aciliyet dağılımlarını hesaplar."""
    target = init_db(db_path)
    where_sql, params = _build_dashboard_filter_sql(
        disaster_types=disaster_types,
        severities=severities,
        time_window=time_window,
    )

    type_stats: dict[str, dict[str, Any]] = {
        dtype: {
            "disaster_type": dtype,
            "incident_count": 0,
            "critical_high_count": 0,
            "affected_people": 0,
        }
        for dtype in INCIDENT_TYPES
    }
    severity_stats: dict[str, dict[str, Any]] = {
        sev: {
            "severity": sev,
            "incident_count": 0,
            "affected_people": 0,
        }
        for sev in SEVERITY_PRIORITY_ORDER
    }

    with _open_db(target) as conn:
        all_row = conn.execute("SELECT COUNT(*) AS all_total FROM incidents;").fetchone()
        all_incidents_count = int(all_row["all_total"]) if all_row is not None else 0

        kpi_row = conn.execute(
            f"""
            SELECT
                COUNT(*) AS total_incidents,
                COALESCE(SUM(CASE WHEN severity = 'Kritik' THEN 1 ELSE 0 END), 0) AS critical_count,
                COALESCE(SUM(CASE WHEN severity = 'Yüksek' THEN 1 ELSE 0 END), 0) AS high_count,
                COALESCE(SUM(CASE WHEN severity = 'Orta' THEN 1 ELSE 0 END), 0) AS medium_count,
                COALESCE(SUM(CASE WHEN severity = 'Düşük' THEN 1 ELSE 0 END), 0) AS low_count,
                COALESCE(SUM(affected_people), 0) AS total_affected_people,
                COALESCE(SUM(CASE WHEN status IN ('Yeni', 'İnceleniyor') THEN 1 ELSE 0 END), 0) AS open_incidents_count,
                COALESCE(SUM(CASE WHEN risk_score IS NOT NULL THEN 1 ELSE 0 END), 0) AS scored_count,
                AVG(risk_score) AS avg_risk_score
            FROM incidents
            {where_sql};
            """,
            params,
        ).fetchone()

        type_rows = conn.execute(
            f"""
            SELECT
                disaster_type,
                COUNT(*) AS incident_count,
                COALESCE(SUM(CASE WHEN severity IN ('Yüksek', 'Kritik') THEN 1 ELSE 0 END), 0) AS critical_high_count,
                COALESCE(SUM(affected_people), 0) AS affected_people
            FROM incidents
            {where_sql}
            GROUP BY disaster_type;
            """,
            params,
        ).fetchall()

        sev_rows = conn.execute(
            f"""
            SELECT
                severity,
                COUNT(*) AS incident_count,
                COALESCE(SUM(affected_people), 0) AS affected_people
            FROM incidents
            {where_sql}
            GROUP BY severity;
            """,
            params,
        ).fetchall()

    for row in type_rows:
        dtype = row["disaster_type"]
        if dtype in type_stats:
            type_stats[dtype] = {
                "disaster_type": dtype,
                "incident_count": int(row["incident_count"]),
                "critical_high_count": int(row["critical_high_count"]),
                "affected_people": int(row["affected_people"]),
            }

    for row in sev_rows:
        sev = row["severity"]
        if sev in severity_stats:
            severity_stats[sev] = {
                "severity": sev,
                "incident_count": int(row["incident_count"]),
                "affected_people": int(row["affected_people"]),
            }

    critical_count = int(kpi_row["critical_count"]) if kpi_row is not None else 0
    high_count = int(kpi_row["high_count"]) if kpi_row is not None else 0
    medium_count = int(kpi_row["medium_count"]) if kpi_row is not None else 0
    low_count = int(kpi_row["low_count"]) if kpi_row is not None else 0
    avg_risk = (
        round(float(kpi_row["avg_risk_score"]), 1)
        if kpi_row is not None and kpi_row["avg_risk_score"] is not None
        else None
    )

    return {
        "all_incidents_count": all_incidents_count,
        "total_incidents": int(kpi_row["total_incidents"]) if kpi_row is not None else 0,
        "critical_count": critical_count,
        "high_count": high_count,
        "medium_count": medium_count,
        "low_count": low_count,
        "high_critical_count": critical_count + high_count,
        "total_affected_people": int(kpi_row["total_affected_people"]) if kpi_row is not None else 0,
        "open_incidents_count": int(kpi_row["open_incidents_count"]) if kpi_row is not None else 0,
        "scored_count": int(kpi_row["scored_count"]) if kpi_row is not None else 0,
        "average_risk_score": avg_risk,
        "by_disaster_type": [type_stats[dtype] for dtype in INCIDENT_TYPES],
        "by_severity": [severity_stats[sev] for sev in SEVERITY_PRIORITY_ORDER],
    }


def seed_sample_incidents(db_path: Path | str | None = None) -> int:
    """Veritabanı boşsa güvenli örnek simülasyon ihbarlarını ekler; eklenen kayıt sayısını döndürür."""
    target = init_db(db_path)
    with _open_db(target) as conn:
        row = conn.execute("SELECT COUNT(*) AS total FROM incidents;").fetchone()
        existing_count = int(row["total"]) if row is not None else 0

    if existing_count > 0:
        return 0

    inserted = 0
    for item in SAMPLE_SIMULATION_INCIDENTS:
        create_incident(
            title=item["title"],
            disaster_type=item["disaster_type"],
            location=item["location"],
            affected_people=item["affected_people"],
            severity=item["severity"],
            description=item["description"],
            status=item["status"],
            db_path=target,
        )
        inserted += 1
    return inserted


def get_incidents_schema(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """`incidents` tablosunun sütun şema bilgisini döndürür."""
    target = init_db(db_path)
    with _open_db(target) as conn:
        rows = conn.execute("PRAGMA table_info(incidents);").fetchall()
    return [
        {
            "Sütun": row["name"],
            "Tip": row["type"],
            "Zorunlu": "Evet" if row["notnull"] else "Hayır",
            "Varsayılan": row["dflt_value"] if row["dflt_value"] is not None else "—",
            "Birincil anahtar": "Evet" if row["pk"] else "Hayır",
        }
        for row in rows
    ]

"""AFETNET SQLite veritabanı bağlantısı ve ihbar (incidents) tablosu altyapısı (FAZ 03 – O2)."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parents[2] / "data" / "afetnet.db"

INCIDENT_TYPES: tuple[str, ...] = ("Deprem", "Sel", "Yangın")
INCIDENT_SEVERITIES: tuple[str, ...] = ("Düşük", "Orta", "Yüksek", "Kritik")
INCIDENT_STATUSES: tuple[str, ...] = ("Yeni", "İnceleniyor", "Planlandı", "Onaylandı")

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


def init_db(db_path: Path | str | None = None) -> Path:
    """Veritabanı dosyasını ve `incidents` tablosunu oluşturur."""
    target = resolve_db_path(db_path)
    with get_connection(target) as conn:
        conn.execute(_CREATE_INCIDENTS_TABLE_SQL)
        for index_sql in _CREATE_INDEXES_SQL:
            conn.execute(index_sql)
        conn.commit()
    return target


def check_db_connection(db_path: Path | str | None = None) -> tuple[bool, int]:
    """SQLite bağlantısını doğrular ve `incidents` tablosundaki kayıt sayısını döndürür."""
    try:
        target = init_db(db_path)
        with get_connection(target) as conn:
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
    db_path: Path | str | None = None,
) -> int:
    """Yeni bir afet ihbarını SQLite `incidents` tablosuna ekler ve kayıt ID'sini döndürür."""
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

    target = init_db(db_path)
    with get_connection(target) as conn:
        cursor = conn.execute(
            """
            INSERT INTO incidents (
                title, disaster_type, location, latitude, longitude,
                affected_people, severity, description, status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                clean_title,
                disaster_type,
                clean_location,
                latitude,
                longitude,
                int(affected_people),
                severity,
                clean_description,
                status,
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
    with get_connection(target) as conn:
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
    with get_connection(target) as conn:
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
    with get_connection(target) as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(row) for row in rows]


def get_incidents_schema(db_path: Path | str | None = None) -> list[dict[str, Any]]:
    """`incidents` tablosunun sütun şema bilgisini döndürür."""
    target = init_db(db_path)
    with get_connection(target) as conn:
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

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


def list_incidents(
    db_path: Path | str | None = None,
    disaster_type: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """`incidents` tablosundaki ihbarları en yeniden eskiye sıralı olarak döndürür."""
    target = init_db(db_path)
    with get_connection(target) as conn:
        if disaster_type and disaster_type in INCIDENT_TYPES:
            rows = conn.execute(
                """
                SELECT id, title, disaster_type, location, latitude, longitude,
                       affected_people, severity, description, status, risk_score,
                       created_at, updated_at
                FROM incidents
                WHERE disaster_type = ?
                ORDER BY created_at DESC, id DESC
                LIMIT ?;
                """,
                (disaster_type, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, title, disaster_type, location, latitude, longitude,
                       affected_people, severity, description, status, risk_score,
                       created_at, updated_at
                FROM incidents
                ORDER BY created_at DESC, id DESC
                LIMIT ?;
                """,
                (limit,),
            ).fetchall()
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

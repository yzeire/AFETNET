"""AFETNET SQLite veritabanı ve `incidents` tablosu testleri (FAZ 03 – O2)."""

import sqlite3
from pathlib import Path

import pytest

from src.db import (
    check_db_connection,
    get_connection,
    get_incidents_schema,
    init_db,
    list_incidents,
)


def test_init_db_creates_incidents_table_and_columns(tmp_path: Path) -> None:
    """`init_db` çağrısının `incidents` tablosunu beklenen sütunlarla oluşturduğunu doğrular."""
    db_path = tmp_path / "afetnet_test.db"
    created_path = init_db(db_path)

    assert created_path == db_path
    assert db_path.exists()

    schema = get_incidents_schema(db_path)
    column_names = {row["Sütun"] for row in schema}
    expected_columns = {
        "id",
        "title",
        "disaster_type",
        "location",
        "latitude",
        "longitude",
        "affected_people",
        "severity",
        "description",
        "status",
        "risk_score",
        "created_at",
        "updated_at",
    }
    assert expected_columns.issubset(column_names)


def test_check_db_connection_and_empty_list(tmp_path: Path) -> None:
    """Boş veritabanında bağlantı kontrolünü ve boş liste dönüşünü doğrular."""
    db_path = tmp_path / "afetnet_empty.db"
    connected, count = check_db_connection(db_path)

    assert connected is True
    assert count == 0
    assert list_incidents(db_path) == []


def test_list_incidents_filters_and_orders_records(tmp_path: Path) -> None:
    """`list_incidents` fonksiyonunun kayıtları sıraladığını ve afet türüne göre filtrelediğini doğrular."""
    db_path = tmp_path / "afetnet_rows.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO incidents (title, disaster_type, location, affected_people, severity, description)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            ("Bornova hasar ihbarı", "Deprem", "İzmir / Bornova", 12, "Yüksek", "Bina hasarı bildirildi."),
        )
        conn.execute(
            """
            INSERT INTO incidents (title, disaster_type, location, affected_people, severity, description)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            ("Dere taşması", "Sel", "Bartın / Merkez", 5, "Orta", "Alt geçit su altında."),
        )
        conn.commit()

    connected, count = check_db_connection(db_path)
    assert connected is True
    assert count == 2

    all_rows = list_incidents(db_path)
    assert len(all_rows) == 2
    assert all_rows[0]["disaster_type"] == "Sel"

    deprem_rows = list_incidents(db_path, disaster_type="Deprem")
    assert len(deprem_rows) == 1
    assert deprem_rows[0]["title"] == "Bornova hasar ihbarı"


def test_incidents_table_enforces_check_constraints(tmp_path: Path) -> None:
    """Geçersiz afet türü veya negatif kişi sayısı için SQLite CHECK kısıtlamalarını doğrular."""
    db_path = tmp_path / "afetnet_constraints.db"
    init_db(db_path)

    with get_connection(db_path) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO incidents (title, disaster_type, location, affected_people, severity, description)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                ("Geçersiz tür", "Fırtına", "Ankara", 1, "Orta", "Test"),
            )

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO incidents (title, disaster_type, location, affected_people, severity, description)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                ("Negatif kişi", "Yangın", "Muğla", -3, "Yüksek", "Test"),
            )

"""AFETNET SQLite veritabanı ve `incidents` tablosu testleri (FAZ 03 – O2)."""

import sqlite3
from pathlib import Path

import pytest

from src.db import (
    SAMPLE_SIMULATION_INCIDENTS,
    check_db_connection,
    create_incident,
    get_connection,
    get_dashboard_summary,
    get_incident_by_id,
    get_incidents_schema,
    init_db,
    list_incidents,
    list_priority_incidents,
    recalculate_all_risk_scores,
    seed_sample_incidents,
    update_incident_risk_score,
    update_incident_status,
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


def test_create_get_and_update_incident_persistence(tmp_path: Path) -> None:
    """`create_incident`, `get_incident_by_id` ve `update_incident_status` kalıcılığını doğrular."""
    db_path = tmp_path / "afetnet_crud.db"
    new_id = create_incident(
        title="Karşıyaka sahil taşkını",
        disaster_type="Sel",
        location="İzmir / Karşıyaka",
        affected_people=24,
        severity="Yüksek",
        description="Ana cadde üzerinde su seviyesi yükseldi.",
        db_path=db_path,
    )
    assert new_id == 1

    fetched = get_incident_by_id(new_id, db_path=db_path)
    assert fetched is not None
    assert fetched["title"] == "Karşıyaka sahil taşkını"
    assert fetched["disaster_type"] == "Sel"
    assert fetched["status"] == "Yeni"
    assert fetched["affected_people"] == 24

    updated = update_incident_status(new_id, "İnceleniyor", db_path=db_path)
    assert updated is True

    refetched = get_incident_by_id(new_id, db_path=db_path)
    assert refetched is not None
    assert refetched["status"] == "İnceleniyor"

    assert update_incident_status(9999, "Planlandı", db_path=db_path) is False
    assert get_incident_by_id(9999, db_path=db_path) is None


def test_create_incident_validation_errors(tmp_path: Path) -> None:
    """Boş alanlar ve geçersiz değerler için `ValueError` fırlatıldığını doğrular."""
    db_path = tmp_path / "afetnet_validation.db"

    with pytest.raises(ValueError, match="başlığı"):
        create_incident("   ", "Deprem", "Ankara", 1, "Orta", "Açıklama", db_path=db_path)

    with pytest.raises(ValueError, match="Konum"):
        create_incident("Başlık", "Deprem", "", 1, "Orta", "Açıklama", db_path=db_path)

    with pytest.raises(ValueError, match="açıklaması"):
        create_incident("Başlık", "Deprem", "Ankara", 1, "Orta", "  ", db_path=db_path)

    with pytest.raises(ValueError, match="Geçersiz afet türü"):
        create_incident("Başlık", "Fırtına", "Ankara", 1, "Orta", "Açıklama", db_path=db_path)

    with pytest.raises(ValueError, match="negatif"):
        create_incident("Başlık", "Yangın", "Muğla", -1, "Yüksek", "Açıklama", db_path=db_path)

    with pytest.raises(ValueError, match="Geçersiz durum"):
        update_incident_status(1, "Bilinmiyor", db_path=db_path)


def test_list_incidents_filters_by_severity(tmp_path: Path) -> None:
    """`list_incidents` fonksiyonunun aciliyet filtresini doğru uyguladığını doğrular."""
    db_path = tmp_path / "afetnet_sev.db"
    create_incident("Olay 1", "Deprem", "Hatay", 50, "Kritik", "Acil destek gerekli.", db_path=db_path)
    create_incident("Olay 2", "Yangın", "Antalya", 3, "Düşük", "Küçük çalılık yangını.", db_path=db_path)

    critical_rows = list_incidents(db_path=db_path, severity="Kritik")
    assert len(critical_rows) == 1
    assert critical_rows[0]["title"] == "Olay 1"


def test_list_priority_incidents_orders_by_severity_and_affected_people(tmp_path: Path) -> None:
    """Öncelikli ihbar listesinin aciliyet kademesi ve etkilenen kişi sayısına göre sıralandığını doğrular."""
    db_path = tmp_path / "afetnet_priority.db"
    create_incident("Düşük yangın", "Yangın", "Urla", 5, "Düşük", "Küçük duman.", db_path=db_path)
    create_incident("Kritik deprem A", "Deprem", "Bayraklı", 12, "Kritik", "Ağır hasar.", db_path=db_path)
    create_incident("Yüksek sel", "Sel", "Karşıyaka", 30, "Yüksek", "Su baskını.", db_path=db_path)
    create_incident("Kritik deprem B", "Deprem", "Bornova", 45, "Kritik", "Enkaz ihbarı.", db_path=db_path)
    create_incident("Orta sel", "Sel", "Menemen", 8, "Orta", "Kanal taşması.", db_path=db_path)

    ordered = list_priority_incidents(db_path=db_path)
    assert [row["title"] for row in ordered] == [
        "Kritik deprem B",
        "Kritik deprem A",
        "Yüksek sel",
        "Orta sel",
        "Düşük yangın",
    ]

    filtered = list_priority_incidents(
        db_path=db_path,
        disaster_types=["Deprem", "Sel"],
        severities=["Kritik", "Yüksek"],
        time_window="Son 24 saat",
    )
    assert [row["title"] for row in filtered] == [
        "Kritik deprem B",
        "Kritik deprem A",
        "Yüksek sel",
    ]

    assert list_priority_incidents(db_path=db_path, disaster_types=[]) == []
    with pytest.raises(ValueError, match="Geçersiz zaman aralığı"):
        list_priority_incidents(db_path=db_path, time_window="Son 30 yıl")


def test_get_dashboard_summary_kpis_and_distributions(tmp_path: Path) -> None:
    """Yönetim paneli KPI özetinin ve afet türü/aciliyet dağılımlarının doğruluğunu test eder."""
    db_path = tmp_path / "afetnet_summary.db"
    create_incident("Deprem 1", "Deprem", "Bayraklı", 40, "Kritik", "Ağır hasar.", status="Yeni", db_path=db_path)
    create_incident("Deprem 2", "Deprem", "Bornova", 10, "Orta", "Çatlak kontrolü.", status="Planlandı", db_path=db_path)
    create_incident("Sel 1", "Sel", "Karşıyaka", 20, "Yüksek", "Tahliye talebi.", status="İnceleniyor", db_path=db_path)

    summary = get_dashboard_summary(db_path=db_path)
    assert summary["all_incidents_count"] == 3
    assert summary["total_incidents"] == 3
    assert summary["critical_count"] == 1
    assert summary["high_count"] == 1
    assert summary["medium_count"] == 1
    assert summary["low_count"] == 0
    assert summary["high_critical_count"] == 2
    assert summary["open_incidents_count"] == 2
    assert summary["total_affected_people"] == 70

    by_type = {item["disaster_type"]: item for item in summary["by_disaster_type"]}
    assert by_type["Deprem"]["incident_count"] == 2
    assert by_type["Deprem"]["critical_high_count"] == 1
    assert by_type["Sel"]["incident_count"] == 1
    assert by_type["Yangın"]["incident_count"] == 0

    filtered_summary = get_dashboard_summary(db_path=db_path, disaster_types=["Sel"])
    assert filtered_summary["all_incidents_count"] == 3
    assert filtered_summary["total_incidents"] == 1
    assert filtered_summary["total_affected_people"] == 20


def test_seed_sample_incidents_is_idempotent(tmp_path: Path) -> None:
    """Örnek simülasyon verisi yükleyicisinin yalnızca boş veritabanına kayıt eklediğini doğrular."""
    db_path = tmp_path / "afetnet_seed.db"
    inserted_first = seed_sample_incidents(db_path=db_path)
    inserted_second = seed_sample_incidents(db_path=db_path)

    assert inserted_first == len(SAMPLE_SIMULATION_INCIDENTS)
    assert inserted_second == 0
    assert len(list_incidents(db_path=db_path)) == len(SAMPLE_SIMULATION_INCIDENTS)


def test_sqlite_risk_score_persistence_and_backfill(tmp_path: Path) -> None:
    """Yeni ihbarlarda `risk_score` kaydını, manuel güncellemeyi ve eksik puan tamamlamayı doğrular."""
    db_path = tmp_path / "afetnet_risk.db"
    inc_id = create_incident(
        title="Bayraklı binada enkaz ve kolon hasarı",
        disaster_type="Deprem",
        location="İzmir / Bayraklı",
        affected_people=40,
        severity="Kritik",
        description="Mahsur kalanlar için arama kurtarma gerekli.",
        db_path=db_path,
    )
    saved = get_incident_by_id(inc_id, db_path=db_path)
    assert saved is not None
    assert saved["risk_score"] is not None
    assert saved["risk_score"] >= 80.0

    assert update_incident_risk_score(inc_id, 72.5, db_path=db_path) is True
    updated = get_incident_by_id(inc_id, db_path=db_path)
    assert updated is not None
    assert updated["risk_score"] == 72.5

    with pytest.raises(ValueError, match="0 ile 100"):
        update_incident_risk_score(inc_id, 120.0, db_path=db_path)

    # Ham SQL ile risk_score=NULL eski kayıt ekleyip backfill fonksiyonunu doğrulayalım
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO incidents (title, disaster_type, location, affected_people, severity, description, risk_score)
            VALUES (?, ?, ?, ?, ?, ?, NULL);
            """,
            ("Eski kayıt su baskını", "Sel", "İzmir / Konak", 15, "Yüksek", "Alt geçit su altında."),
        )
        conn.commit()

    backfilled = recalculate_all_risk_scores(db_path=db_path, only_missing=True)
    assert backfilled == 1
    summary = get_dashboard_summary(db_path=db_path)
    assert summary["scored_count"] == 2
    assert summary["average_risk_score"] is not None



def test_db_closes_sqlite_file_handles_for_clean_tempdir_removal() -> None:
    import tempfile
    from pathlib import Path
    from src.db import create_incident, get_incident_by_id, list_incidents, update_incident_status

    with tempfile.TemporaryDirectory() as tmp_dir:
        dbp = Path(tmp_dir) / "lock_check.db"
        inc_id = create_incident(
            title="Test'; DROP TABLE incidents; --",
            disaster_type="Deprem",
            location="İzmir / Konak",
            affected_people=0,
            severity="Orta",
            description="SQL enjeksiyon ve dosya kilidi kontrolü.",
            db_path=dbp,
        )
        rows = list_incidents(db_path=dbp)
        assert len(rows) == 1
        assert get_incident_by_id(inc_id, db_path=dbp) is not None
        assert update_incident_status(999999, "Onaylandı", db_path=dbp) is False

"""AFETNET ihbar metni ön işleme ve Scikit-learn sınıflandırma modeli birim testleri (FAZ 05)."""

from pathlib import Path

import pytest

from src.db import INCIDENT_TYPES, SAMPLE_SIMULATION_INCIDENTS
from src.models import (
    classify_incidents_batch,
    combine_incident_text,
    load_training_dataset,
    predict_incident_type,
    preprocess_incident_text,
    train_and_evaluate_classifier,
)


def test_preprocess_incident_text_handles_turkish_characters_and_stopwords() -> None:
    """Türkçe büyük/küçük harf dönüşümünü (`İ->i`, `I->ı`), noktalama temizliğini ve durak kelimeleri doğrular."""
    raw = "İZMİR / IŞIKLAR'da 5 katlı binada çok şiddetli sarsıntı ve kolon çatlağı!!!"
    cleaned = preprocess_incident_text(raw)

    assert "izmir" in cleaned.split()
    assert "ışıklar" in cleaned.split()
    assert "ve" not in cleaned.split()
    assert "çok" not in cleaned.split()
    assert "5" not in cleaned
    assert combine_incident_text("Başlık", "Açıklama") == "Başlık. Açıklama"


def test_load_training_dataset_validates_default_and_invalid_csv(tmp_path: Path) -> None:
    """Varsayılan güvenli eğitim veri setinin dengeli yüklendiğini ve hatalı dosyaların reddedildiğini doğrular."""
    df = load_training_dataset()
    assert len(df) >= 90
    counts = df["disaster_type"].value_counts().to_dict()
    for dtype in INCIDENT_TYPES:
        assert counts.get(dtype, 0) >= 30

    with pytest.raises(FileNotFoundError):
        load_training_dataset(tmp_path / "missing.csv")

    bad_cols = tmp_path / "bad_cols.csv"
    bad_cols.write_text("id,title\n1,Deneme\n", encoding="utf-8")
    with pytest.raises(ValueError, match="zorunlu sütunlar eksik"):
        load_training_dataset(bad_cols)

    bad_type = tmp_path / "bad_type.csv"
    rows = "\n".join(f"{i},Çığ,Kar kütlesi yolu kapattı" for i in range(15))
    bad_type.write_text(f"id,disaster_type,text\n{rows}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="geçersiz afet türü"):
        load_training_dataset(bad_type)

    too_small = tmp_path / "too_small.csv"
    too_small.write_text(
        "id,disaster_type,text\n1,Deprem,Bina çöktü\n2,Sel,Dere taştı\n3,Yangın,Orman yandı\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="en az 12 örnek"):
        load_training_dataset(too_small)


def test_train_and_evaluate_classifier_metrics_and_confusion_matrix() -> None:
    """Eğitim/test ayrımı üzerinden hesaplanan doğruluk, F1 ve karışıklık matrisi tutarlılığını doğrular."""
    model = train_and_evaluate_classifier()
    eval_info = model.evaluation

    assert set(model.classes) == set(INCIDENT_TYPES)
    assert eval_info.train_size + eval_info.test_size == eval_info.total_samples
    assert eval_info.accuracy >= 0.85
    assert eval_info.macro_f1 >= 0.85
    assert eval_info.weighted_f1 >= 0.85
    assert len(eval_info.per_class_metrics) == 3

    matrix_sum = sum(sum(row) for row in eval_info.confusion_matrix)
    assert matrix_sum == eval_info.test_size


def test_predict_incident_type_across_all_three_disaster_categories() -> None:
    """Görülmemiş Türkçe ihbar cümlelerinde Deprem, Sel ve Yangın tahminlerini ve olasılık toplamını doğrular."""
    model = train_and_evaluate_classifier()

    cases = [
        (
            "Şiddetli artçı sarsıntı sonrası apartman kolonu patladı, enkaz altında kalanlar için arama kurtarma lazım.",
            "Deprem",
        ),
        (
            "Sağanak yağmur nedeniyle dere taştı, alt geçidi ve bodrum katları su bastı, tahliye botu isteniyor.",
            "Sel",
        ),
        (
            "Kızılçam ormanında rüzgârla büyüyen alevler ve yoğun siyah duman yerleşime yaklaşıyor, arazöz sevk edilmeli.",
            "Yangın",
        ),
    ]

    for sample_text, expected_type in cases:
        pred = predict_incident_type(sample_text, model=model)
        assert pred.predicted_type == expected_type
        assert pred.confidence > 0.5
        assert sum(pred.probabilities.values()) == pytest.approx(1.0, abs=1e-2)
        assert len(pred.top_terms) >= 1

    with pytest.raises(ValueError, match="boş olamaz"):
        predict_incident_type("   ", model=model)

    with pytest.raises(ValueError, match="anlamlı Türkçe kelime"):
        predict_incident_type("12345 !!! ???", model=model)


def test_classify_incidents_batch_enriches_records() -> None:
    """Örnek simülasyon ihbarlarının toplu sınıflandırmada doğru zenginleştirildiğini doğrular."""
    model = train_and_evaluate_classifier()
    enriched = classify_incidents_batch(SAMPLE_SIMULATION_INCIDENTS, model=model)

    assert len(enriched) == len(SAMPLE_SIMULATION_INCIDENTS)
    matched_count = 0
    for row in enriched:
        assert row["predicted_disaster_type"] in INCIDENT_TYPES
        assert 0.0 <= row["prediction_confidence"] <= 1.0
        assert isinstance(row["is_type_match"], bool)
        if row["is_type_match"]:
            matched_count += 1

    assert matched_count >= len(SAMPLE_SIMULATION_INCIDENTS) - 1


def test_classify_incidents_batch_handles_non_word_text_gracefully() -> None:
    from src.models.incident_classifier import classify_incidents_batch

    enriched = classify_incidents_batch(
        [
            {
                "id": 1,
                "title": "12345 !!!",
                "description": "99999 ???",
                "disaster_type": "Deprem",
            }
        ]
    )
    assert len(enriched) == 1
    assert enriched[0]["predicted_disaster_type"] == "Sınıflandırılamadı"
    assert enriched[0]["prediction_confidence"] == 0.0
    assert enriched[0]["is_type_match"] is False

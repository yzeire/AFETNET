"""AFETNET ihbar metni ön işleme ve Scikit-learn afet türü sınıflandırma modeli (FAZ 05)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import re
from typing import Any

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_recall_fscore_support,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import FeatureUnion, Pipeline

INCIDENT_TYPES: tuple[str, ...] = ("Deprem", "Sel", "Yangın")

DEFAULT_DATASET_PATH = Path(__file__).resolve().parents[2] / "data" / "sample_incident_texts.csv"

_TURKISH_CHAR_MAP = str.maketrans(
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

_NON_LETTER_RE = re.compile(r"[^a-zçğıöşü\s]+")
_MULTI_SPACE_RE = re.compile(r"\s+")

TURKISH_STOPWORDS: frozenset[str] = frozenset(
    {
        "acaba",
        "ama",
        "ancak",
        "artık",
        "az",
        "bazı",
        "belki",
        "bile",
        "bir",
        "birçok",
        "biri",
        "birkaç",
        "bu",
        "buna",
        "bunda",
        "bundan",
        "bunu",
        "bunun",
        "burada",
        "çok",
        "çünkü",
        "da",
        "daha",
        "dahi",
        "de",
        "defa",
        "diğer",
        "diye",
        "en",
        "gibi",
        "hem",
        "hep",
        "hepsi",
        "her",
        "hiç",
        "için",
        "ile",
        "ise",
        "işte",
        "kadar",
        "karşı",
        "ki",
        "mı",
        "mi",
        "mu",
        "mü",
        "nasıl",
        "ne",
        "neden",
        "nedeniyle",
        "o",
        "olan",
        "olarak",
        "oldu",
        "olduğu",
        "olup",
        "ona",
        "onlar",
        "onu",
        "onun",
        "öyle",
        "rağmen",
        "sebebiyle",
        "sonra",
        "şu",
        "tüm",
        "üzere",
        "var",
        "ve",
        "veya",
        "ya",
        "yani",
        "yok",
    }
)


@dataclass(frozen=True)
class ClassificationPrediction:
    """Tek bir ihbar metni için afet türü sınıflandırma sonucu."""

    predicted_type: str
    confidence: float
    probabilities: dict[str, float]
    preprocessed_text: str
    top_terms: list[str]


@dataclass(frozen=True)
class ClassifierEvaluation:
    """Eğitim/test ayrımı üzerinden hesaplanan model değerlendirme metrikleri."""

    accuracy: float
    macro_f1: float
    weighted_f1: float
    train_size: int
    test_size: int
    total_samples: int
    per_class_metrics: list[dict[str, Any]]
    confusion_matrix: list[list[int]]
    labels: tuple[str, ...]


@dataclass(frozen=True)
class IncidentClassifierModel:
    """Eğitilmiş Scikit-learn sınıflandırma pipeline'ı ve değerlendirme özeti."""

    pipeline: Pipeline
    classes: tuple[str, ...]
    evaluation: ClassifierEvaluation
    dataset_path: Path


def preprocess_incident_text(text: str) -> str:
    """Türkçe karakter duyarlı küçültme, noktalama temizliği ve durak kelime filtrelemesi uygular."""
    normalized = text.translate(_TURKISH_CHAR_MAP).lower()
    letters_only = _NON_LETTER_RE.sub(" ", normalized)
    collapsed = _MULTI_SPACE_RE.sub(" ", letters_only).strip()
    if not collapsed:
        return ""
    tokens = [
        token
        for token in collapsed.split(" ")
        if len(token) >= 2 and token not in TURKISH_STOPWORDS
    ]
    return " ".join(tokens)


def combine_incident_text(title: str, description: str = "") -> str:
    """İhbar başlığı ve açıklamasını sınıflandırma için tek metinde birleştirir."""
    parts = [part.strip() for part in (title, description) if part and part.strip()]
    return ". ".join(parts)


def load_training_dataset(csv_path: Path | str | None = None) -> pd.DataFrame:
    """Güvenli örnek ihbar metinleri eğitim veri setini yükler ve doğrular."""
    target = Path(csv_path) if csv_path is not None else DEFAULT_DATASET_PATH
    if not target.exists():
        raise FileNotFoundError(f"Eğitim veri seti bulunamadı: {target}")

    df = pd.read_csv(target, encoding="utf-8")
    required_columns = {"disaster_type", "text"}
    missing = required_columns.difference(df.columns)
    if missing:
        missing_str = ", ".join(sorted(missing))
        raise ValueError(f"Veri setinde zorunlu sütunlar eksik: {missing_str}")

    clean_df = df.dropna(subset=["disaster_type", "text"]).copy()
    clean_df["disaster_type"] = clean_df["disaster_type"].astype(str).str.strip()
    clean_df["text"] = clean_df["text"].astype(str).str.strip()
    clean_df = clean_df[clean_df["text"] != ""].reset_index(drop=True)

    invalid_types = set(clean_df["disaster_type"]).difference(INCIDENT_TYPES)
    if invalid_types:
        invalid_str = ", ".join(sorted(invalid_types))
        raise ValueError(f"Veri setinde geçersiz afet türü bulundu: {invalid_str}")

    if len(clean_df) < 12:
        raise ValueError("Sınıflandırma modeli eğitimi için en az 12 örnek gereklidir.")

    clean_df["preprocessed_text"] = clean_df["text"].map(preprocess_incident_text)
    if (clean_df["preprocessed_text"] == "").any():
        raise ValueError("Ön işleme sonrası boş kalan eğitim metni bulundu.")

    return clean_df


def build_classifier_pipeline() -> Pipeline:
    """Kelime ve karakter n-gram TF-IDF birleşimi ile LogisticRegression pipeline'ı oluşturur."""
    features = FeatureUnion(
        transformer_list=[
            (
                "word_tfidf",
                TfidfVectorizer(
                    ngram_range=(1, 2),
                    sublinear_tf=True,
                    min_df=1,
                ),
            ),
            (
                "char_tfidf",
                TfidfVectorizer(
                    analyzer="char_wb",
                    ngram_range=(3, 5),
                    sublinear_tf=True,
                    min_df=2,
                ),
            ),
        ]
    )
    classifier = LogisticRegression(
        C=2.0,
        max_iter=1000,
        random_state=42,
    )
    return Pipeline(
        steps=[
            ("features", features),
            ("classifier", classifier),
        ]
    )


def train_and_evaluate_classifier(
    csv_path: Path | str | None = None,
    test_size: float = 0.25,
    random_state: int = 42,
) -> IncidentClassifierModel:
    """Veri setini katmanlı eğitim/test olarak değerlendirir ve tam veri üzerinde nihai modeli eğitir."""
    target = Path(csv_path) if csv_path is not None else DEFAULT_DATASET_PATH
    df = load_training_dataset(target)

    x_all = df["preprocessed_text"].tolist()
    y_all = df["disaster_type"].tolist()

    x_train, x_test, y_train, y_test = train_test_split(
        x_all,
        y_all,
        test_size=test_size,
        random_state=random_state,
        stratify=y_all,
    )

    eval_pipeline = build_classifier_pipeline()
    eval_pipeline.fit(x_train, y_train)
    y_pred = eval_pipeline.predict(x_test)

    labels = tuple(INCIDENT_TYPES)
    acc = float(accuracy_score(y_test, y_pred))
    macro_f1 = float(f1_score(y_test, y_pred, labels=list(labels), average="macro", zero_division=0))
    weighted_f1 = float(
        f1_score(y_test, y_pred, labels=list(labels), average="weighted", zero_division=0)
    )
    precisions, recalls, f1s, supports = precision_recall_fscore_support(
        y_test,
        y_pred,
        labels=list(labels),
        zero_division=0,
    )
    cm = confusion_matrix(y_test, y_pred, labels=list(labels))

    per_class_metrics = [
        {
            "disaster_type": label,
            "precision": round(float(prec), 4),
            "recall": round(float(rec), 4),
            "f1_score": round(float(f1_val), 4),
            "support": int(sup),
        }
        for label, prec, rec, f1_val, sup in zip(labels, precisions, recalls, f1s, supports)
    ]

    evaluation = ClassifierEvaluation(
        accuracy=round(acc, 4),
        macro_f1=round(macro_f1, 4),
        weighted_f1=round(weighted_f1, 4),
        train_size=len(x_train),
        test_size=len(x_test),
        total_samples=len(x_all),
        per_class_metrics=per_class_metrics,
        confusion_matrix=[[int(cell) for cell in row] for row in cm.tolist()],
        labels=labels,
    )

    final_pipeline = build_classifier_pipeline()
    final_pipeline.fit(x_all, y_all)
    fitted_classes = tuple(str(cls) for cls in final_pipeline.named_steps["classifier"].classes_)

    return IncidentClassifierModel(
        pipeline=final_pipeline,
        classes=fitted_classes,
        evaluation=evaluation,
        dataset_path=target.resolve(),
    )


@lru_cache(maxsize=4)
def get_default_classifier(csv_path: str | None = None) -> IncidentClassifierModel:
    """Varsayılan veya belirtilen veri seti yolu için eğitilmiş modeli önbellekli döndürür."""
    resolved = str(Path(csv_path).resolve()) if csv_path is not None else str(DEFAULT_DATASET_PATH.resolve())
    return train_and_evaluate_classifier(resolved)


def _extract_top_word_terms(
    pipeline: Pipeline,
    preprocessed_text: str,
    predicted_type: str,
    max_terms: int = 4,
) -> list[str]:
    """Tahmin edilen sınıfa pozitif katkı sağlayan en etkili kelime/ifade terimlerini döndürür."""
    features: FeatureUnion = pipeline.named_steps["features"]
    classifier: LogisticRegression = pipeline.named_steps["classifier"]
    word_vectorizer: TfidfVectorizer = dict(features.transformer_list)["word_tfidf"]

    word_vector = word_vectorizer.transform([preprocessed_text])
    nonzero_indices = word_vector.nonzero()[1]
    if len(nonzero_indices) == 0:
        return []

    classes = list(classifier.classes_)
    if predicted_type not in classes:
        return []

    class_idx = classes.index(predicted_type)
    word_coefs = classifier.coef_[class_idx, : len(word_vectorizer.vocabulary_)]
    feature_names = word_vectorizer.get_feature_names_out()

    scored_terms: list[tuple[float, str]] = []
    for feat_idx in nonzero_indices:
        contribution = float(word_vector[0, feat_idx] * word_coefs[feat_idx])
        if contribution > 0:
            scored_terms.append((contribution, str(feature_names[feat_idx])))

    scored_terms.sort(key=lambda item: item[0], reverse=True)
    return [term for _, term in scored_terms[:max_terms]]


def predict_incident_type(
    text: str,
    model: IncidentClassifierModel | None = None,
) -> ClassificationPrediction:
    """Verilen ihbar metnini ön işler ve afet türünü olasılık dağılımıyla tahmin eder."""
    if not text or not text.strip():
        raise ValueError("Sınıflandırma için ihbar metni boş olamaz.")

    preprocessed = preprocess_incident_text(text)
    if not preprocessed:
        raise ValueError("İhbar metni anlamlı Türkçe kelime içermiyor.")

    active_model = model if model is not None else get_default_classifier()
    raw_probs = active_model.pipeline.predict_proba([preprocessed])[0]
    raw_classes = list(active_model.pipeline.named_steps["classifier"].classes_)

    prob_lookup = {str(cls): float(prob) for cls, prob in zip(raw_classes, raw_probs)}
    ordered_probs = {
        dtype: round(prob_lookup.get(dtype, 0.0), 4)
        for dtype in INCIDENT_TYPES
    }

    best_class = max(ordered_probs, key=lambda key: ordered_probs[key])
    confidence = ordered_probs[best_class]
    top_terms = _extract_top_word_terms(active_model.pipeline, preprocessed, best_class)

    return ClassificationPrediction(
        predicted_type=best_class,
        confidence=confidence,
        probabilities=ordered_probs,
        preprocessed_text=preprocessed,
        top_terms=top_terms,
    )


def classify_incidents_batch(
    incidents: Sequence[Mapping[str, Any]],
    model: IncidentClassifierModel | None = None,
) -> list[dict[str, Any]]:
    """Kayıtlı ihbar listesini topluca sınıflandırır ve tahmin alanlarıyla zenginleştirir.

    Anlamlı Türkçe kelime içermeyen (yalnızca sayı/noktalama veya durak kelimeden oluşan)
    ihbar metinlerinde akışı kesmek yerine güvenli `"Belirsiz"` yedek değeri üretir.
    """
    active_model = model if model is not None else get_default_classifier()
    enriched: list[dict[str, Any]] = []

    for item in incidents:
        record = dict(item)
        combined_text = combine_incident_text(
            str(record.get("title", "")),
            str(record.get("description", "")),
        )
        try:
            prediction = predict_incident_type(combined_text, model=active_model)
            record["predicted_disaster_type"] = prediction.predicted_type
            record["prediction_confidence"] = prediction.confidence
            record["is_type_match"] = record.get("disaster_type") == prediction.predicted_type
            record["top_terms"] = prediction.top_terms
        except ValueError:
            record["predicted_disaster_type"] = "Belirsiz"
            record["prediction_confidence"] = 0.0
            record["is_type_match"] = False
            record["top_terms"] = []
        enriched.append(record)

    return enriched

"""Streamlit oturumları arasında paylaşılan önbellekli sınıflandırma modeli yardımcıları (FAZ 05)."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.models.incident_classifier import (
    DEFAULT_DATASET_PATH,
    IncidentClassifierModel,
    train_and_evaluate_classifier,
)


@st.cache_resource(max_entries=2)
def get_cached_classifier(dataset_path: str | None = None) -> IncidentClassifierModel:
    """Eğitilmiş Scikit-learn ihbar sınıflandırma modelini Streamlit kaynak önbelleğinde tutar."""
    target = Path(dataset_path) if dataset_path is not None else DEFAULT_DATASET_PATH
    return train_and_evaluate_classifier(target)

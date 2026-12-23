"""Streamlit oturumları arasında paylaşılan önbellekli model ve simülasyon veri yardımcıları (FAZ 05–13)."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.agents import (
    FieldTeam,
    ResourceDepot,
    RoadNode,
    RoadSegment,
    load_field_teams,
    load_resource_depots,
    load_road_network,
)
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


@st.cache_data(ttl=300, max_entries=4)
def get_cached_field_teams() -> tuple[FieldTeam, ...]:
    """Örnek saha ekipleri veri setini sayfalar arasında ortak önbellekte tutar."""
    return load_field_teams()


@st.cache_data(ttl=300, max_entries=4)
def get_cached_resource_depots() -> tuple[ResourceDepot, ...]:
    """Örnek depo ve stok veri setini sayfalar arasında ortak önbellekte tutar."""
    return load_resource_depots()


@st.cache_data(ttl=300, max_entries=4)
def get_cached_road_network() -> tuple[tuple[RoadNode, ...], tuple[RoadSegment, ...]]:
    """Örnek İzmir yol ağı düğüm ve kenar veri setini sayfalar arasında ortak önbellekte tutar."""
    return load_road_network()

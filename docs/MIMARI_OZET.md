# AFETNET v1.0 – Mimari Özet

**Sürüm:** `1.0.0`  
**Kapsam:** Yapay Zekâ Destekli Afet Yönetimi ve Karar Destek Prototipi (Güvenli Örnek ve Simülasyon Verileri)

---

## 1. Sistem Mimarisi

AFETNET, modüler katmanlı bir Python + Streamlit (`1.68+`) mimarisi üzerine kuruludur. Arayüz (`app.py`, `app_pages/`), kalıcılık (`src/db/`), yapay zekâ / risk modelleri (`src/models/`), uzman karar destek ajanları (`src/agents/`) ve harita / afet simülasyonu (`src/simulation/`) birbirinden temiz sınırlarla ayrılmıştır.

```mermaid
flowchart TD
    UI["Streamlit Çok Sayfalı Arayüz (app.py + app_pages/)"]
    DB["SQLite Veritabanı Katmanı (src/db/database.py)"]
    ML["Scikit-learn Sınıflandırma & Açıklanabilir Risk (src/models/)"]
    LG["LangGraph Çoklu Ajan Koordinasyonu (src/agents/coordinator_graph.py)"]
    SIM["Folium Harita & Afet Simülasyonu (src/simulation/)"]

    A1["Ekip Koordinasyon Ajanı (FAZ 07)"]
    A2["Kaynak Yönetim Ajanı (FAZ 08)"]
    A3["Dijkstra Rota Ajanı (FAZ 09)"]
    A4["Tahmin Ajanı (FAZ 10)"]
    A5["Denetim Ajanı (FAZ 10)"]
    HITL["Yetkili İnsan Onay Kapısı (FAZ 11)"]

    UI --> DB
    UI --> ML
    UI --> LG
    UI --> SIM
    ML --> DB
    LG --> A1 --> A2 --> A3 --> A4 --> A5 --> HITL
    A3 --> SIM
```

---

## 2. Katman ve Modül Özeti

| Katman | Dosya / Klasör | Sorumluluk |
| :--- | :--- | :--- |
| **Giriş & Gezinme** | `app.py`, `src/config.py` | `st.navigation` ve `st.Page` tabanlı 5 sayfalık yapı, ortak oturum durumu ve güvenlik bildirimi |
| **Arayüz Sayfaları** | `app_pages/ana_ekran.py`, `ihbar_sistemi.py`, `yonetim_paneli.py`, `uzman_ajanlar.py`, `harita_simulasyon.py` | İhbar kaydı, canlı KPI ve ECharts panosu, uzman ajan ekranları, LangGraph onay akışı ve Folium harita |
| **Veritabanı** | `src/db/database.py` | SQLite `incidents` tablosu, öncelik sıralama, risk puanı kalıcılığı ve örnek simülasyon verisi yükleme |
| **Yapay Zekâ & Risk** | `src/models/incident_classifier.py`, `risk_analyzer.py`, `streamlit_cache.py` | Türkçe metin ön işleme, TF-IDF + LogisticRegression afet sınıflandırıcısı, `0–100` açıklanabilir risk puanı ve `P1–P4` önceliklendirme |
| **Uzman Ajanlar** | `src/agents/team_coordinator.py`, `resource_manager.py`, `route_planner.py`, `forecast_agent.py`, `audit_agent.py` | Ekip eşleştirme, depo stok tahsisi/eksik tespiti, NetworkX Dijkstra kapalı yol dışlamalı rota, 6–48 saat yoğunluk tahmini ve çapraz tutarlılık denetimi |
| **LangGraph Akışı** | `src/agents/coordinator_graph.py` | `StateGraph` üzerinde 6 düğümlü sıralı koordinasyon ve zorunlu insan onay / revizyon kapısı |
| **Harita & Simülasyon** | `src/simulation/scenarios.py`, `map_builder.py` | Şiddet `1–5` ölçekli Deprem, Sel ve Yangın senaryo üreticileri ile katmanlı Folium haritası |
| **Doğrulama Testleri** | `tests/` | `pytest` birim testleri + Streamlit `AppTest` uçtan uca arayüz testleri |

---

## 3. LangGraph Çoklu Ajan İş Akışı ve İnsan Onayı

`src/agents/coordinator_graph.py` içindeki `StateGraph(OperationPlanState)` şu düğümleri deterministik olarak yürütür:

1. **`team_agent`**: İhbar türü, aciliyet, etkilenen kişi sayısı ve konuma göre en uygun ana ekibi ve destek ekiplerini seçer.
2. **`resource_agent`**: Su, gıda, ilaç ve battaniye ihtiyacını hesaplayarak yerel depolardan tahsis planı ve eksik raporu çıkarır.
3. **`route_agent`**: Seçilen ana ekibin merkez konumundan ihbar bölgesine, kapalı yolları dışlayarak Dijkstra algoritmasıyla ana ve alternatif rotaları hesaplar.
4. **`forecast_agent`**: Tüm aktif ihbarlara göre 6–48 saatlik yoğunluk ve kaynak eğilimini projekte eder.
5. **`audit_agent`**: Ekip kapasitesi, stok açığı, yol kapanması, ETA uyumu ve tahmin baskısı arasındaki çelişkileri denetleyerek `Uyumlu`, `Revizyon Önerilir` veya `Kritik Çelişki` raporu üretir.
6. **`human_approval_gate`**: Planı varsayılan olarak `Onay Bekliyor` durumunda tutar. `ready_for_execution` yalnızca yetkili insan `Onaylandı` kararı verdiğinde **ve** kritik denetim çelişkisi bulunmadığında `True` olur.

---

## 4. Güvenlik, Açıklanabilirlik ve Kapsam Sınırı

- **Yalnızca simülasyon verisi:** Gerçek zamanlı AFAD, 112, GPS, trafik veya meteoroloji entegrasyonu yoktur; tüm veri setleri `data/` altındaki güvenli örnek dosyalardır.
- **Şeffaf ve açıklanabilir kararlar:** Risk puanı faktör bazlı kırılım sunar; her ajan sınırlamalarını ve gerekçesini arayüzde açıkça gösterir.
- **Otomatik icra yok:** Hiçbir ajan veya LangGraph düğümü gerçek saha ekibi sevkiyatı, stok düşümü veya sağlık/kurtarma kararı uygulamaz.

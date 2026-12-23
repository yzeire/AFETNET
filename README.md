# AFETNET – Yapay Zekâ Destekli Afet Yönetimi ve Karar Destek Sistemi

**AFETNET**, afet yönetimi süreçlerinde karar vericilere destek olmak amacıyla geliştirilen, **güvenli örnek ve simülasyon verileri** üzerinde çalışan bir yapay zekâ karar destek prototipidir.

Sistem; deprem, sel ve yangın senaryolarına ait ihbarları toplamayı, yapay zekâ ile sınıflandırmayı, açıklanabilir risk puanı üretmeyi, uzman ajanlar aracılığıyla ekip/kaynak/rota önerileri hazırlamayı ve tüm çıktıları harita ile simülasyonlar üzerinden **insan onayına** sunmayı hedefler.

---

## Temel Özellikler (Hedeflenen Mimari – v1.0)

- **İhbar ve Kayıt Sistemi:** Deprem, sel ve yangın kategorilerinde ihbar ekleme, listeleme, detay inceleme ve SQLite kalıcılığı.
- **Yönetim Paneli:** İhbar istatistikleri, afet türlerine göre dağılım grafikleri ve öncelikli ihbar listesi.
- **İhbar Sınıflandırma Yapay Zekâsı:** Scikit-learn tabanlı metin ön işleme ve afet türü sınıflandırma modeli.
- **Açıklanabilir Risk Analizi:** İhbarlara risk puanı ve öncelik seviyesi atayan, puanı oluşturan etkenleri ve model sınırlamalarını şeffaf biçimde gösteren analiz modülü.
- **Uzman Ajanlar ve Çoklu Ajan Koordinasyonu:**
  - *Ekip Koordinasyon Ajanı:* İhbar ihtiyacına uygun saha ekibini gerekçesiyle önerir.
  - *Kaynak Yönetim Ajanı:* Su, gıda, ilaç ve battaniye stoklarını karşılaştırarak eksik kaynakları raporlar.
  - *Rota Hesaplama Ajanı:* Yol ağı üzerinde Dijkstra algoritması ile kapalı yolları dışlayarak alternatif rota hesaplar.
  - *Tahmin ve Denetim Ajanları:* İhtiyaç/eğilim tahmini üretir ve diğer ajan çıktılarındaki tutarsızlıkları denetler.
  - *LangGraph Koordinasyonu:* Tüm ajan çıktılarını birleştirerek operasyon planı oluşturur ve **insan onay akışına** sunar.
- **Harita ve Afet Simülasyonu:** Folium harita entegrasyonu ile ihbar, ekip ve kaynak konumlarının görselleştirilmesi; deprem, sel ve yangın senaryo simülasyonları.

---

## Güvenlik ve Kapsam Sınırı

> AFETNET ilk sürümde yalnızca güvenli örnek ve simülasyon verileriyle çalışır. Gerçek zamanlı AFAD entegrasyonu ve gerçek saha operasyonları kapsam dışıdır. Sistem gerçek kurtarma, sağlık, sevkiyat veya kaynak tahsisi kararlarını otomatik uygulamaz; kritik operasyon planları yetkili insan onayına sunulur.

---

## Proje Yapısı

```text
afetnet/
├── app.py                     # Streamlit ana giriş noktası ve st.navigation menüsü
├── app_pages/
│   ├── ana_ekran.py           # Sistem özeti, kapsam sınırı ve modül kartları
│   ├── ihbar_sistemi.py       # İhbar ekleme, listeleme, detay, YZ sınıflandırma ve risk özeti (FAZ 03, 05, 06)
│   ├── yonetim_paneli.py      # Canlı KPI, grafikler, YZ tür uyumu ve açıklanabilir risk analizi (FAZ 04–06)
│   ├── uzman_ajanlar.py       # Ekip (FAZ 07), kaynak (FAZ 08), rota (FAZ 09), tahmin/denetim (FAZ 10) ve LangGraph insan onay akışı (FAZ 11)
│   └── harita_simulasyon.py   # Folium operasyon haritası, katman filtreleri ve deprem/sel/yangın simülasyonları (FAZ 12)
├── src/
│   ├── config.py              # Uygulama sabitleri, güvenlik bildirimi ve modül tanımları
│   ├── db/                    # SQLite veritabanı, risk puanı kalıcılığı ve yönetim paneli sorguları (FAZ 03–06)
│   ├── models/                # Scikit-learn sınıflandırma ve açıklanabilir risk modelleri (FAZ 05–06)
│   ├── agents/                # Ekip (FAZ 07), kaynak (FAZ 08), rota (FAZ 09), tahmin/denetim (FAZ 10) ve LangGraph koordinasyon (FAZ 11)
│   └── simulation/            # Afet simülasyonu senaryo üreticileri ve Folium harita oluşturucu (FAZ 12)
├── .streamlit/
│   └── config.toml            # Açık/koyu tema ve görsel yapılandırma
├── data/                      # Örnek ihbar metinleri, saha ekipleri, depolar, yol ağı ve yerel SQLite DB (FAZ 03, 05, 07–09)
├── tests/
│   ├── test_app.py            # Streamlit AppTest arayüz ve sayfa akış testleri
│   ├── test_audit_agent.py    # Çapraz tutarlılık ve güvenlik denetim ajanı testleri (FAZ 10)
│   ├── test_classifier.py     # Metin ön işleme ve Scikit-learn sınıflandırma birim testleri (FAZ 05)
│   ├── test_coordinator_graph.py # LangGraph çoklu ajan koordinasyonu ve insan onay akışı testleri (FAZ 11)
│   ├── test_db.py             # SQLite şema, kalıcılık ve yönetim paneli birim testleri
│   ├── test_demand_forecaster.py # Kısa vadeli ihtiyaç ve yoğunluk tahmin ajanı testleri (FAZ 10)
│   ├── test_risk_analyzer.py  # Açıklanabilir risk puanlama, öncelik ve sınırlama birim testleri (FAZ 06)
│   ├── test_resource_manager.py # Kaynak yönetim ajanı ihtiyaç, stok karşılaştırma ve eksik tespit testleri (FAZ 08)
│   ├── test_route_planner.py  # Dijkstra rota hesaplama, kapalı yol dışlama ve alternatif rota testleri (FAZ 09)
│   ├── test_simulation.py     # Deprem/sel/yangın simülasyonu ve Folium harita render testleri (FAZ 12)
│   └── test_team_coordinator.py # Ekip koordinasyon ajanı eşleştirme ve gerekçe birim testleri (FAZ 07)
├── requirements.txt           # Python bağımlılıkları
├── ROADMAP.md                 # 14 fazlık / 12 oturumluk proje yol haritası
└── GANTT_SEMASI.md            # Çarşamba & Cumartesi çalışma takvimi (Gantt şeması)
```

---

## Kurulum ve Çalıştırma

### Gereksinimler
- Python 3.10+ (proje Python 3.14 ve Streamlit 1.68+ ile test edilmiştir)

### Adımlar

```bash
# Bağımlılıkları yükleyin
pip install -r requirements.txt

# Streamlit uygulamasını başlatın
streamlit run app.py
```

### Testleri Çalıştırma

```bash
python -m pytest -v
```

---

## Geliştirme Planı ve Mevcut Durum

Proje planı [ROADMAP.md](./ROADMAP.md) ve **4 haftalık / 8 oturumluk** (haftada 2 gün: **Çarşamba ve Cumartesi**) takvim [GANTT_SEMASI.md](./GANTT_SEMASI.md) dosyalarında yer almaktadır.

- **Tamamlanan (O1 – 9 Aralık 2026):** Proje kurulumu, tema yapılandırması, `st.navigation` tabanlı çok sayfalı Streamlit ana ekranı, sayfa iskeletleri ve `AppTest` doğrulama testleri.
- **Tamamlanan (O2 – 12 Aralık 2026):** Tüm modüllerin arayüz tasarımının tamamlanması, SQLite veritabanı bağlantısı ve `incidents` (ihbarlar) tablosu altyapısının kurulması.
- **Tamamlanan (O3 / FAZ 03 – 16 Aralık 2026):** İhbar ekleme formu, filtreli listeleme, detay inceleme, durum güncelleme ve SQLite kalıcılık testleri.
- **Tamamlanan (O3 / FAZ 04 – 16 Aralık 2026):** Yönetim paneli canlı KPI metrikleri, afet türü ve aciliyet dağılım grafikleri (`st.echarts_chart`), çoklu filtreler ve öncelikli ihbar listesi.
- **Tamamlanan (O3 / FAZ 05 – 16 Aralık 2026):** Güvenli örnek ihbar eğitim/test veri seti (`data/sample_incident_texts.csv`), Türkçe metin ön işleme, TF-IDF + LogisticRegression ihbar sınıflandırma pipeline'ı, doğruluk/F1 değerlendirme metrikleri ve İhbar Sistemi / Yönetim Paneli entegrasyonu.
- **Tamamlanan (O4 / FAZ 06 – 19 Aralık 2026):** Etkilenen kişi, ön aciliyet, afet türü ve kritik anahtar kelime faktörlerine dayalı açıklanabilir risk puanlama (`0–100`), `P1–P4` öncelik seviyesi ataması, SQLite `risk_score` kalıcılığı, faktör katkı grafiği/tablosu ve model sınırlamaları arayüzü.
- **Tamamlanan (O5 / FAZ 07 – 23 Aralık 2026):** Örnek saha ekipleri veri seti (`data/sample_field_teams.json` – Arama-Kurtarma, Su Tahliye, İtfaiye, Sağlık), uzmanlık/müsaitlik/kapasite/konum yakınlığı puanlamalı ekip koordinasyon ajanı (`src/agents/team_coordinator.py`), destek ekibi ve gerekçe üretimi, `Uzman ajanlar` ekran entegrasyonu ve birim/arayüz testleri.
- **Tamamlanan (O5 / FAZ 08 – 23 Aralık 2026):** Örnek depo ve stok veri seti (`data/sample_resource_depots.json`), ihbar başına su/gıda/ilaç/battaniye ihtiyaç hesabı, yakınlık ve depo durumuna göre tahsis ve eksik kaynak tespiti yapan kaynak yönetim ajanı (`src/agents/resource_manager.py`), `Uzman ajanlar` ekran entegrasyonu ve birim/arayüz testleri.
- **Tamamlanan (O5 / FAZ 09 – 23 Aralık 2026):** NetworkX tabanlı örnek İzmir yol ağı grafı (`data/sample_road_network.json`), kapalı yolları dışlayarak Dijkstra algoritmasıyla en kısa/güvenli ana ve alternatif rotaları ve tahmini süreleri hesaplayan rota hesaplama ajanı (`src/agents/route_planner.py`), `Uzman ajanlar` ekran entegrasyonu ve birim/arayüz testleri.
- **Tamamlanan (O6 / FAZ 10 – 26 Aralık 2026):** Kısa vadeli (6–48 saat) yoğunluk ve kaynak dayanım tahmin ajanı (`src/agents/demand_forecaster.py`), uzman ajan çıktıları arasındaki çelişkileri denetleyen tutarlılık denetim ajanı (`src/agents/audit_agent.py`), `Uzman ajanlar` ekran entegrasyonu ve testler.
- **Tamamlanan (O6 / FAZ 11 – 26 Aralık 2026):** `langgraph` tabanlı `StateGraph` çoklu ajan koordinasyon akışı (`src/agents/coordinator_graph.py`), `MemorySaver` + `interrupt()` / `Command(resume=...)` zorunlu insan onay kapısı (Onayla / Revizyon İste / Reddet), `Uzman ajanlar` ekran entegrasyonu ve birim/arayüz testleri.
- **Tamamlanan (O7 / FAZ 12 – 30 Aralık 2026):** `folium` entegrasyonu, deprem/sel/yangın simülasyon senaryo üreticileri (`src/simulation/scenarios.py`), katmanlı Folium operasyon haritası (`src/simulation/map_builder.py`), `Harita ve simülasyon` ekranı ve harita/simülasyon birim ve arayüz testleri.
- **Sıradaki Adım (O8 / FAZ 13 – Kullanıcı İzni Bekliyor):** Uçtan uca testler, hata giderme ve iyileştirme.

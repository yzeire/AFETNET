# AFETNET – Yapay Zekâ Destekli Afet Yönetimi ve Karar Destek Sistemi (`v1.0.0`)

**AFETNET**, afet yönetimi süreçlerinde karar vericilere destek olmak amacıyla geliştirilen, **güvenli örnek ve simülasyon verileri** üzerinde çalışan bir yapay zekâ karar destek prototipidir.

Sistem; deprem, sel ve yangın senaryolarına ait ihbarları toplar, Scikit-learn ile sınıflandırır, açıklanabilir risk puanı üretir, 5 uzman ajan ve LangGraph çoklu ajan iş akışı aracılığıyla ekip/kaynak/rota/tahmin/denetim çıktıları hazırlar ve tüm operasyon planlarını Folium haritası ve afet simülasyonlarıyla birlikte **yetkili insan onayına** sunar.

---

## Temel Özellikler (`v1.0.0`)

- **İhbar ve Kayıt Sistemi (FAZ 03):** Deprem, sel ve yangın kategorilerinde ihbar ekleme, filtreli listeleme, detay inceleme, durum güncelleme ve SQLite kalıcılığı.
- **Yönetim Paneli (FAZ 04):** Canlı KPI metrikleri, ECharts dağılım grafikleri, çoklu filtreler ve öncelikli ihbar listesi.
- **İhbar Sınıflandırma Yapay Zekâsı (FAZ 05):** Türkçe metin ön işleme, TF-IDF + LogisticRegression afet türü sınıflandırma modeli ve doğruluk/F1 değerlendirme metrikleri.
- **Açıklanabilir Risk Analizi (FAZ 06):** Etkilenen kişi, ön aciliyet, afet türü ve kritik anahtar kelime faktörlerine dayalı `0–100` risk puanı, `P1–P4` öncelik seviyesi, faktör katkı kırılımı ve şeffaf model sınırlamaları.
- **Uzman Ajanlar ve LangGraph Çoklu Ajan Koordinasyonu (FAZ 07–11):**
  - *Ekip Koordinasyon Ajanı (FAZ 07):* Uzmanlık, müsaitlik, kapasite ve konum yakınlığı puanlamasıyla ana/destek saha ekibi önerir.
  - *Kaynak Yönetim Ajanı (FAZ 08):* Su, gıda, ilaç ve battaniye ihtiyacını depo stoklarıyla karşılaştırıp tahsis ve eksikleri raporlar.
  - *Rota Hesaplama Ajanı (FAZ 09):* NetworkX yol ağı üzerinde Dijkstra algoritmasıyla kapalı yolları dışlayarak ana ve alternatif rotaları hesaplar.
  - *Tahmin ve Denetim Ajanları (FAZ 10):* 6–48 saatlik yoğunluk/ihtiyaç eğilimini tahmin eder ve diğer ajan çıktılarındaki çelişkileri çapraz denetler.
  - *LangGraph Koordinasyonu & İnsan Onay Kapısı (FAZ 11):* 6 düğümlü `StateGraph` akışıyla birleşik operasyon planı üretir; yetkili insan onayı (`Onaylandı` / `Revizyon İstendi`) olmadan hiçbir aksiyonu yürütmeye hazır işaretlemez.
- **Harita ve Afet Simülasyonu (FAZ 12):** Katmanlı Folium operasyon haritası (ihbarlar, saha ekipleri, stok depoları, güvenli/kapalı yollar) ile şiddet `1–5` ölçekli Deprem, Sel ve Yangın simülasyonları.

---

## Güvenlik ve Kapsam Sınırı

> AFETNET v1.0 yalnızca güvenli örnek ve simülasyon verileriyle çalışır. Gerçek zamanlı AFAD entegrasyonu ve gerçek saha operasyonları kapsam dışıdır. Sistem gerçek kurtarma, sağlık, sevkiyat veya kaynak tahsisi kararlarını otomatik uygulamaz; kritik operasyon planları yetkili insan onayına sunulur.

---

## Proje Yapısı

```text
afetnet/
├── app.py                         # Streamlit ana giriş noktası ve st.navigation menüsü
├── app_pages/
│   ├── ana_ekran.py               # Sistem özeti, kapsam sınırı ve modül kartları
│   ├── ihbar_sistemi.py           # İhbar ekleme, listeleme, detay, YZ sınıflandırma ve risk özeti
│   ├── yonetim_paneli.py          # Canlı KPI, ECharts grafikleri, YZ tür uyumu ve açıklanabilir risk analizi
│   ├── uzman_ajanlar.py           # Ekip, kaynak, rota, tahmin/denetim ajanları ve LangGraph insan onay akışı
│   └── harita_simulasyon.py       # Katmanlı Folium haritası ve Deprem/Sel/Yangın simülasyonları
├── src/
│   ├── config.py                  # Uygulama sabitleri (v1.0.0), güvenlik bildirimi ve modül tanımları
│   ├── db/                        # SQLite veritabanı, risk puanı kalıcılığı ve yönetim paneli sorguları
│   ├── models/                    # Scikit-learn sınıflandırma ve açıklanabilir risk modelleri
│   ├── agents/                    # Ekip, kaynak, rota, tahmin, denetim ajanları ve LangGraph akışı
│   └── simulation/                # Deprem/Sel/Yangın senaryo üreticileri ve Folium harita oluşturucu
├── docs/
│   ├── MIMARI_OZET.md             # AFETNET v1.0 teknik mimari özeti ve Mermaid akış şeması
│   └── SUNUM_OZETI.md             # 8 slaytlık proje sunumu ve 5 dakikalık canlı demo rehberi
├── .streamlit/
│   └── config.toml                # Açık/koyu tema ve görsel yapılandırma
├── data/                          # Örnek ihbar metinleri, saha ekipleri, depolar, yol ağı ve yerel SQLite DB
├── tests/
│   ├── test_app.py                # Streamlit AppTest uçtan uca arayüz ve sayfa akış testleri
│   ├── test_classifier.py         # Metin ön işleme ve Scikit-learn sınıflandırma birim testleri
│   ├── test_coordinator_graph.py  # LangGraph çoklu ajan koordinasyonu ve insan onay kapısı testleri
│   ├── test_db.py                 # SQLite şema, kalıcılık ve yönetim paneli birim testleri
│   ├── test_forecast_and_audit.py # Tahmin ve çapraz tutarlılık denetim ajanı testleri
│   ├── test_resource_manager.py   # Kaynak yönetim ajanı ihtiyaç, tahsis ve eksik tespit testleri
│   ├── test_risk_analyzer.py      # Açıklanabilir risk puanlama, öncelik ve sınırlama testleri
│   ├── test_route_planner.py      # Dijkstra rota hesaplama, kapalı yol dışlama ve alternatif rota testleri
│   ├── test_simulation.py         # Deprem/Sel/Yangın simülasyon ve Folium harita render testleri
│   └── test_team_coordinator.py   # Ekip koordinasyon ajanı eşleştirme ve gerekçe testleri
├── requirements.txt               # Python bağımlılıkları (v1.0.0)
├── ROADMAP.md                     # 14 fazlık geliştirme yol haritası
└── GANTT_SEMASI.md                # 4 haftalık çalışma takvimi (Gantt şeması)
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

## Dokümantasyon ve Teslim (`v1.0.0`)

- **Teknik Mimari Özet:** [docs/MIMARI_OZET.md](./docs/MIMARI_OZET.md)
- **Sunum ve Canlı Demo Rehberi:** [docs/SUNUM_OZETI.md](./docs/SUNUM_OZETI.md)
- **Yol Haritası ve Takvim:** [ROADMAP.md](./ROADMAP.md) · [GANTT_SEMASI.md](./GANTT_SEMASI.md)

### Tamamlanan Fazlar (14 / 14)

- **FAZ 01–02 (O1–O2):** Proje kurulumu, tema, `st.navigation` çok sayfalı mimari, arayüz tasarımı ve SQLite altyapısı.
- **FAZ 03–05 (O3):** İhbar sistemi ve kalıcılık, canlı yönetim paneli (ECharts) ve Scikit-learn ihbar sınıflandırma modeli.
- **FAZ 06 (O4):** Açıklanabilir risk puanlama (`0–100`), `P1–P4` önceliklendirme, faktör katkıları ve model sınırlamaları.
- **FAZ 07–09 (O5):** Ekip koordinasyon, kaynak yönetim ve NetworkX Dijkstra rota hesaplama ajanları.
- **FAZ 10–11 (O6):** Kısa vadeli tahmin ajanı, çapraz tutarlılık denetim ajanı ve LangGraph çoklu ajan insan onay akışı.
- **FAZ 12 (O7):** Katmanlı Folium harita entegrasyonu ve Deprem, Sel, Yangın afet simülasyonları.
- **FAZ 13–14 (O8):** Uçtan uca `pytest` + `AppTest` doğrulaması, mimari özet, sunum rehberi ve **AFETNET v1.0.0** teslimi.

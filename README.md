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
│   ├── ihbar_sistemi.py       # İhbar ekleme ve listeleme ekranı (iskelet)
│   ├── yonetim_paneli.py      # Yönetim paneli ve risk analizi ekranı (iskelet)
│   ├── uzman_ajanlar.py       # Uzman ajanlar ve onay akışı ekranı (iskelet)
│   └── harita_simulasyon.py   # Harita ve afet simülasyonu ekranı (iskelet)
├── src/
│   ├── config.py              # Uygulama sabitleri, güvenlik bildirimi ve modül tanımları
│   ├── db/                    # Veritabanı katmanı (FAZ 03)
│   ├── models/                # Sınıflandırma ve risk modelleri (FAZ 05–06)
│   ├── agents/                # Uzman ajanlar ve LangGraph koordinasyonu (FAZ 07–11)
│   └── simulation/            # Harita ve afet simülasyonu bileşenleri (FAZ 12)
├── .streamlit/
│   └── config.toml            # Açık/koyu tema ve görsel yapılandırma
├── data/                      # Örnek veri ve yerel veritabanı dizini
├── tests/
│   └── test_app.py            # Streamlit AppTest başlangıç ve gezinme testleri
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
python -m pytest tests/test_app.py -v
```

---

## Geliştirme Planı ve Mevcut Durum

Proje planı [ROADMAP.md](./ROADMAP.md) ve **4 haftalık / 8 oturumluk** (haftada 2 gün: **Çarşamba ve Cumartesi**) takvim [GANTT_SEMASI.md](./GANTT_SEMASI.md) dosyalarında yer almaktadır.

- **Tamamlanan (O1 – 9 Aralık 2026):** Proje kurulumu, tema yapılandırması, `st.navigation` tabanlı çok sayfalı Streamlit ana ekranı, sayfa iskeletleri ve `AppTest` doğrulama testleri.
- **Tamamlanan (O2 – 12 Aralık 2026):** Tüm modüllerin arayüz tasarımının tamamlanması, SQLite veritabanı bağlantısı ve `incidents` (ihbarlar) tablosu altyapısının kurulması.
- **Tamamlanan (O3 / FAZ 03 – 16 Aralık 2026):** İhbar ekleme formu, filtreli listeleme, detay inceleme, durum güncelleme ve SQLite kalıcılık testleri.
- **Sıradaki Adım (O3 / FAZ 04):** Yönetim paneli KPI metrikleri, afet türü dağılım grafiği ve öncelikli ihbar listesinin kurulması.

# AFETNET – Yapay Zekâ Destekli Afet Yönetimi ve Karar Destek Sistemi (`v1.0.0`)

[![Canlı Uygulamayı Aç (Streamlit)](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://yzeire-afetnet-app-faz-fourteen-d7vp0l.streamlit.app/)

**Canlı Demo (Telefon ve Bilgisayar Uyumlu):** https://yzeire-afetnet-app-faz-fourteen-d7vp0l.streamlit.app/

**AFETNET**, afet yönetimi süreçlerinde karar vericilere destek olmak amacıyla geliştirilen, **güvenli örnek ve simülasyon verileri** üzerinde çalışan bir yapay zekâ karar destek platformudur.

Sistem; deprem, sel ve yangın senaryolarına ait ihbarları toplar, yapay zekâ ile sınıflandırır, açıklanabilir risk puanı üretir, uzman ajanlar ve LangGraph çoklu ajan iş akışı aracılığıyla ekip/kaynak/rota/tahmin/denetim önerileri hazırlar ve tüm operasyon planlarını Türkiye geneli il/ilçe konumlarıyla eşleşen etkileşimli harita ve afet simülasyonlarıyla birlikte **yetkili insan onayına** sunar.

---

## Temel Özellikler

- **Komuta Merkezi Ana Ekranı:** Koyu tema, hızlı durum özetleri, 5 adımlı karar destek iş akışı, afet senaryo kartları ve tüm modüllere tek tıkla geçiş.
- **İhbar ve Kayıt Sistemi:** Deprem, sel ve yangın kategorilerinde ihbar ekleme, otomatik il/ilçe koordinat çözümleme, filtreli listeleme, detay inceleme, durum güncelleme ve canlı YZ metin sınıflandırması.
- **Rol Tabanlı Erişim Kontrolü (RBAC) ve Yönetici Paneli:**
  - **Vatandaş (`citizen`)** ve **Yönetici (`admin`)** olmak üzere iki kullanıcı rolü bulunur.
  - Vatandaşlar ihbar oluşturabilir, uzman ajanları, haritayı ve simülasyonları inceleyebilir; **Yönetim paneli** sol menüde yalnızca yönetici girişi yapmış kullanıcılara görünür.
  - Doğrudan `/yonetim_paneli` URL'sine erişim denemeleri sunucu tarafında engellenir ve kullanıcı **Yönetici girişi** ekranına yönlendirilir.
  - PBKDF2-HMAC-SHA256 parola doğrulama, HMAC-SHA256 imzalı ve 60 dakika süreli (TTL) oturum belirteci ile hatalı giriş kilitleme (rate-limit) koruması içerir.
- **Yönetim Paneli ve Açıklanabilir Risk Analizi (Yöneticiye Özel):** Canlı KPI metrikleri, ECharts dağılım grafikleri, çoklu filtreler, `0–100` risk puanı, `P1–P4` önceliklendirme, faktör kırılımı ve model sınırlamaları.
- **Uzman Ajanlar ve İnsan Onaylı Koordinasyon:**
  - **Ekip Koordinasyon Ajanı:** Uzmanlık, müsaitlik, kapasite ve konum yakınlığı puanlamasıyla ana ve destek saha ekibi önerir.
  - **Kaynak Yönetim Ajanı:** Su, gıda, ilaç ve battaniye ihtiyacını depo stoklarıyla karşılaştırıp tahsis planı ve eksikleri raporlar.
  - **Rota Hesaplama Ajanı:** NetworkX yol ağı üzerinde Dijkstra algoritmasıyla kapalı yolları dışlayarak ana ve alternatif rotaları hesaplar.
  - **Tahmin ve Denetim Ajanları:** 6–48 saatlik yoğunluk/ihtiyaç eğilimini tahmin eder ve diğer ajan çıktılarındaki çelişkileri çapraz denetler.
  - **LangGraph Koordinasyonu & İnsan Onay Kapısı:** Birleşik operasyon planı üretir; yetkili insan onayı (`Onaylandı` / `Revizyon İstendi`) olmadan hiçbir aksiyonu yürütmeye hazır işaretlemez.
- **Harita ve Afet Simülasyonu (81 İl / İlçe Entegre):**
  - İhbar kayıtlarındaki il ve ilçe bilgilerini (ör. `Bartın / Merkez`, `İzmir / Bayraklı`, `Ankara / Çankaya`) otomatik olarak gerçek koordinatlarla eşleştirir.
  - Yeni ihbar oluşturulduğunda harita ilgili şehre otomatik odaklanır; birden fazla ihbar afet türü ve aciliyetine göre farklı işaretçilerle gösterilir.
  - Deprem, Sel ve Yangın simülasyonları (şiddet `1–5`) seçilen ihbarın gerçek konumunu merkez alır.

---

## Yönetici Girişi ve Güvenlik Yapılandırması

- Yönetici kimlik bilgileri güvenlik gerekçesiyle dokümantasyonda açık metin olarak paylaşılmaz.
- **Canlı ortamda ve yerelde yapılandırma:** `.streamlit/secrets.toml` dosyasına veya **Streamlit Community Cloud → Manage app → Settings → Secrets** alanına aşağıdaki bölümü ekleyerek (ya da `AFETNET_ADMIN_USERNAME` ve `AFETNET_ADMIN_PASSWORD` / `AFETNET_ADMIN_PASSWORD_HASH` ortam değişkenleriyle) kendi yönetici bilgilerinizi tanımlayabilirsiniz:

```toml
[admin]
username = "admin"
password = "<guclu-bir-parola-belirleyin>"
```

---

## Güvenlik ve Kapsam Sınırı

> AFETNET yalnızca güvenli örnek ve simülasyon verileriyle çalışır. Gerçek zamanlı AFAD entegrasyonu ve gerçek saha operasyonları kapsam dışıdır. Sistem gerçek kurtarma, sağlık, sevkiyat veya kaynak tahsisi kararlarını otomatik uygulamaz; kritik operasyon planları yetkili insan onayına sunulur.

---

## Proje Yapısı

```text
afetnet/
├── app.py                         # Streamlit ana giriş noktası, marka logosu ve rol tabanlı menü
├── app_pages/
│   ├── ana_ekran.py               # Komuta merkezi ana ekranı, hero banner, KPI ve modül kartları
│   ├── ihbar_sistemi.py           # İhbar ekleme, listeleme, detay, YZ sınıflandırma ve risk özeti
│   ├── yonetim_paneli.py          # Yöneticiye özel KPI, ECharts grafikleri ve açıklanabilir risk analizi
│   ├── yonetici_girisi.py         # Güvenli yönetici giriş ekranı ve oturum yönetimi
│   ├── uzman_ajanlar.py           # Ekip, kaynak, rota, tahmin/denetim ajanları ve LangGraph insan onay akışı
│   └── harita_simulasyon.py       # 81 il/ilçe entegre Folium haritası ve Deprem/Sel/Yangın simülasyonları
├── assets/                        # AFETNET SVG logosu, hero banner ve afet senaryo görselleri
├── src/
│   ├── auth/                      # Rol tabanlı erişim kontrolü (RBAC), PBKDF2 ve HMAC oturum yönetimi
│   ├── config.py                  # Uygulama sabitleri (v1.0.0), güvenlik bildirimi ve modül tanımları
│   ├── db/                        # SQLite veritabanı, otomatik koordinat & risk kalıcılığı ve sorgular
│   ├── models/                    # Scikit-learn sınıflandırma ve açıklanabilir risk modelleri
│   ├── agents/                    # Ekip, kaynak, rota, tahmin, denetim ajanları ve LangGraph akışı
│   └── simulation/                # Türkiye 81 il/ilçe geocoding, senaryo üreticileri ve Folium harita
├── docs/
│   ├── MIMARI_OZET.md             # Teknik mimari özeti ve Mermaid akış şeması
│   └── SUNUM_OZETI.md             # Proje sunumu ve canlı demo rehberi
├── .streamlit/
│   └── config.toml                # Koyu komuta merkezi teması ve görsel yapılandırma
├── data/                          # Örnek ihbar metinleri, saha ekipleri, depolar ve yol ağı veri setleri
├── tests/                         # Pytest birim, RBAC ve Streamlit AppTest arayüz testleri (87 test)
├── requirements.txt               # Python bağımlılıkları
├── ROADMAP.md                     # Proje geliştirme yol haritası
└── GANTT_SEMASI.md                # Proje çalışma takvimi
```

---

## Kurulum ve Yerel Çalıştırma

### Gereksinimler
- Python 3.10+ (Streamlit 1.68+ ile test edilmiştir)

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

## Dokümantasyon

- **Canlı Uygulama:** https://yzeire-afetnet-app-faz-fourteen-d7vp0l.streamlit.app/
- **Teknik Mimari Özet:** [docs/MIMARI_OZET.md](./docs/MIMARI_OZET.md)
- **Sunum ve Canlı Demo Rehberi:** [docs/SUNUM_OZETI.md](./docs/SUNUM_OZETI.md)
- **Yol Haritası ve Takvim:** [ROADMAP.md](./ROADMAP.md) · [GANTT_SEMASI.md](./GANTT_SEMASI.md)

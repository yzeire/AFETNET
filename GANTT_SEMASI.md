# AFETNET – Gantt Şeması (4 Haftalık Çalışma Planı)

Bu plan, [ROADMAP.md](./ROADMAP.md) içindeki **12 oturumluk (O1–O12)** ve **14 fazlık** geliştirme yol haritasının, **4 haftalık** ve haftada **3 oturum (Çarşamba, Cumartesi, Pazartesi)** çalışma düzenine göre hazırlanmış takvimidir.

- **Başlangıç:** 9 Aralık 2026 (Çarşamba)
- **Bitiş:** 4 Ocak 2027 (Pazartesi)
- **Toplam Süre:** 4 hafta / 12 oturum (~36 saat, oturum başı ~3 saat)
- **Hedef:** AFETNET v1.0

---

## Mermaid Gantt Şeması

```mermaid
gantt
    title AFETNET v1.0 Geliştirme Takvimi (4 Hafta / 12 Oturum)
    dateFormat  YYYY-MM-DD
    axisFormat  %d %b

    section 1. Hafta – Temel Altyapı (O1–O3)
    O1 | FAZ 01 Kurulum + FAZ 02 Arayüz Başlangıç        :o1, 2026-12-09, 1d
    O2 | FAZ 02 Arayüz Tamamlama + FAZ 03 DB Altyapısı    :o2, 2026-12-12, 1d
    O3 | FAZ 03 İhbar Ekleme/Listeleme/Kalıcılık          :o3, 2026-12-14, 1d
    M1 | Temel Uygulama ve İhbar Sistemi Hazır            :milestone, m1, 2026-12-14, 0d

    section 2. Hafta – Panel ve İlk YZ Modülleri (O4–O6)
    O4 | FAZ 04 Yönetim Paneli ve Öncelikli Liste         :o4, 2026-12-16, 1d
    O5 | FAZ 05 İhbar Sınıflandırma YZ (Scikit-learn)     :o5, 2026-12-19, 1d
    O6 | FAZ 06 Açıklanabilir Risk Analizi                :o6, 2026-12-21, 1d
    M2 | Sınıflandırma ve Risk Analizi Çalışır            :milestone, m2, 2026-12-21, 0d

    section 3. Hafta – Uzman Ajanlar (O7–O9)
    O7 | FAZ 07 Ekip Ajanı + FAZ 08 Kaynak Yönetim Ajanı  :o7, 2026-12-23, 1d
    O8 | FAZ 09 Rota Hesaplama Ajanı (Dijkstra)           :o8, 2026-12-26, 1d
    O9 | FAZ 10 Tahmin ve Denetim Ajanları                :o9, 2026-12-28, 1d
    M3 | Uzman Ajanlar Tamamlandı                         :milestone, m3, 2026-12-28, 0d

    section 4. Hafta – Entegrasyon, Harita ve Teslim (O10–O12)
    O10 | FAZ 11 Çoklu Ajan Koordinasyonu (LangGraph)     :o10, 2026-12-30, 1d
    M4 | Çoklu Ajan Akışı İnsan Onayına Plan Sunar        :milestone, m4, 2026-12-30, 0d
    O11 | FAZ 12 Folium Harita ve Afet Simülasyonları     :o11, 2027-01-02, 1d
    M5 | Harita ve 3 Afet Simülasyonu Çalışır             :milestone, m5, 2027-01-02, 0d
    O12 | FAZ 13 Test/İyileştirme + FAZ 14 Dokümantasyon  :o12, 2027-01-04, 1d
    M6 | AFETNET v1.0 Teslimi                             :milestone, m6, 2027-01-04, 0d
```

---

## Oturum Bazlı Çalışma Takvimi

| Oturum | Tarih | Gün | Faz(lar) | Odak / Yapılacaklar | Kilometre Taşı |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **O1** | 2026-12-09 | Çarşamba | FAZ 01, FAZ 02 | Python ortamı, GitHub, `app.py`, Streamlit ana ekran ve menü iskeleti | — |
| **O2** | 2026-12-12 | Cumartesi | FAZ 02, FAZ 03 | Arayüz tasarımı tamamlama, SQLite bağlantısı ve ihbar tablosu | — |
| **O3** | 2026-12-14 | Pazartesi | FAZ 03 | Deprem/sel/yangın ihbar formu, listeleme, detay ve kalıcılık testleri | Temel uygulama ve ihbar sistemi çalışır |
| **O4** | 2026-12-16 | Çarşamba | FAZ 04 | Toplam ihbar sayısı, afet türü dağılım grafiği, öncelikli ihbar listesi | — |
| **O5** | 2026-12-19 | Cumartesi | FAZ 05 | Örnek veri seti, metin ön işleme, Scikit-learn sınıflandırma modeli | — |
| **O6** | 2026-12-21 | Pazartesi | FAZ 06 | Risk faktörleri, açıklanabilir puanlama, öncelik seviyesi ve gerekçe gösterimi | Sınıflandırma ve risk analizi çalışır |
| **O7** | 2026-12-23 | Çarşamba | FAZ 07, FAZ 08 | Saha ekipleri eşleştirme ajanı + stok takip ve eksik kaynak ajanı | — |
| **O8** | 2026-12-26 | Cumartesi | FAZ 09 | Yol ağı verisi, Dijkstra algoritması, kapalı yol ve alternatif rota hesabı | — |
| **O9** | 2026-12-28 | Pazartesi | FAZ 10 | İhtiyaç/eğilim tahmin ajanı + ajan çıktısı tutarlılık denetim ajanı | Uzman ajanlar tamamlanır |
| **O10** | 2026-12-30 | Çarşamba | FAZ 11 | LangGraph iş akışı, tüm ajanların bağlanması, insan onay akışı | Çoklu ajan akışı insan onayına plan sunar |
| **O11** | 2027-01-02 | Cumartesi | FAZ 12 | Folium harita entegrasyonu; deprem, sel ve yangın simülasyonları | Harita ve üç afet simülasyonu çalışır |
| **O12** | 2027-01-04 | Pazartesi | FAZ 13, FAZ 14 | Uçtan uca testler, hata giderme, README, mimari belge, sunum, `v1.0` | Testler, dokümantasyon ve v1.0 tamamlanır |

---

## Haftalık Görünüm (Gantt Çubuğu)

```text
Faz / Aşama                  | H1 (9-14 Ara) | H2 (16-21 Ara) | H3 (23-28 Ara) | H4 (30 Ara-4 Oca)
-----------------------------|---------------|----------------|----------------|------------------
FAZ 01: Proje Kurulumu       | █             |                |                |
FAZ 02: Arayüz Tasarımı      | ██            |                |                |
FAZ 03: Veritabanı & İhbar   |  ██           |                |                |
FAZ 04: Yönetim Paneli       |               | █              |                |
FAZ 05: Sınıflandırma YZ     |               |  █             |                |
FAZ 06: Risk Analizi         |               |   █            |                |
FAZ 07: Ekip Ajanı           |               |                | █              |
FAZ 08: Kaynak Yönetim Ajanı |               |                | █              |
FAZ 09: Rota Hesaplama Ajanı |               |                |  █             |
FAZ 10: Tahmin & Denetim     |               |                |   █            |
FAZ 11: Çoklu Ajan (LangGr.) |               |                |                | █
FAZ 12: Harita & Simülasyon  |               |                |                |  █
FAZ 13: Test & İyileştirme   |               |                |                |   █
FAZ 14: Dokümantasyon & v1.0 |               |                |                |   █
```

# AFETNET – Gantt Şeması (4 Haftalık Çarşamba & Cumartesi Planı)

Bu plan, [ROADMAP.md](./ROADMAP.md) içindeki **14 fazlık** geliştirme yol haritasının, **4 hafta** boyunca haftada **2 gün (Çarşamba ve Cumartesi)** çalışma düzenine göre **8 oturuma (O1–O8)** uyarlanmış takvimidir.

- **Başlangıç:** 9 Aralık 2026 (Çarşamba)
- **Bitiş:** 2 Ocak 2027 (Cumartesi)
- **Toplam Süre:** 4 hafta / 8 oturum (haftada 2 oturum: Çarşamba & Cumartesi)
- **Güncel Oturum:** O8 – 2 Ocak 2027 (Cumartesi) (FAZ 13 tamamlandı, FAZ 14 onay bekliyor)
- **Hedef:** AFETNET v1.0 (`13 / 14 faz tamamlandı`)

---

## Mermaid Gantt Şeması

```mermaid
gantt
    title AFETNET v1.0 Geliştirme Takvimi (4 Hafta / Çarşamba & Cumartesi)
    dateFormat  YYYY-MM-DD
    axisFormat  %d %b

    section 1. Hafta – Temel Altyapı (O1–O2)
    O1 | FAZ 01 Kurulum + FAZ 02 Arayüz Başlangıç              :done, o1, 2026-12-09, 1d
    O2 | FAZ 02 Arayüz Tamamlama + FAZ 03 DB Altyapısı          :done, o2, 2026-12-12, 1d

    section 2. Hafta – İhbar, Panel ve YZ Modülleri (O3–O4)
    O3 | FAZ 03 İhbar + FAZ 04 Panel + FAZ 05 Sınıflandırma YZ  :done, o3, 2026-12-16, 1d
    M1 | İhbar, Yönetim Paneli ve Sınıflandırma YZ Hazır        :done, milestone, m1, 2026-12-16, 0d
    O4 | FAZ 06 Açıklanabilir Risk Analizi                      :done, o4, 2026-12-19, 1d
    M2 | Açıklanabilir Risk Analizi Çalışır                     :done, milestone, m2, 2026-12-19, 0d

    section 3. Hafta – Uzman Ajanlar ve Koordinasyon (O5–O6)
    O5 | FAZ 07 Ekip + FAZ 08 Kaynak + FAZ 09 Rota Ajanı        :done, o5, 2026-12-23, 1d
    O6 | FAZ 10 Tahmin/Denetim + FAZ 11 LangGraph Akışı         :done, o6, 2026-12-26, 1d
    M3 | Uzman Ajanlar ve İnsan Onaylı Akış Tamamlandı          :done, milestone, m3, 2026-12-26, 0d

    section 4. Hafta – Harita, Test ve Teslim (O7–O8)
    O7 | FAZ 12 Folium Harita ve Afet Simülasyonları            :done, o7, 2026-12-30, 1d
    M4 | Harita ve 3 Afet Simülasyonu Çalışır                   :done, milestone, m4, 2026-12-30, 0d
    O8 | FAZ 13 Test/İyileştirme + FAZ 14 Dokümantasyon         :active, o8, 2027-01-02, 1d
    M5 | AFETNET v1.0 Teslimi                                   :milestone, m5, 2027-01-02, 0d
```

---

## Oturum Bazlı Çalışma Takvimi

| Oturum | Tarih | Gün | Faz(lar) | Odak / Yapılacaklar | Kilometre Taşı | Durum |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **O1** | 2026-12-09 | Çarşamba | FAZ 01, FAZ 02 | Python ortamı, GitHub, `app.py`, Streamlit ana ekran ve menü iskeleti | — | Tamamlandı |
| **O2** | 2026-12-12 | Cumartesi | FAZ 02, FAZ 03 | Arayüz tasarımı tamamlama, SQLite bağlantısı ve `incidents` tablosu | — | Tamamlandı |
| **O3** | 2026-12-16 | Çarşamba | FAZ 03, FAZ 04, FAZ 05 | İhbar formu, listeleme, detay/kalıcılık testleri + yönetim paneli ve öncelikli liste + Scikit-learn ihbar sınıflandırma modeli | İhbar sistemi, yönetim paneli ve sınıflandırma YZ hazır | Tamamlandı |
| **O4** | 2026-12-19 | Cumartesi | FAZ 06 | Açıklanabilir risk puanlama, faktör katkıları, model sınırlamaları arayüzü ve testler | Açıklanabilir risk analizi çalışır | Tamamlandı |
| **O5** | 2026-12-23 | Çarşamba | FAZ 07, FAZ 08, FAZ 09 | Ekip eşleştirme ajanı + kaynak/stok ajanı + Dijkstra rota hesaplama ajanı | — | Tamamlandı |
| **O6** | 2026-12-26 | Cumartesi | FAZ 10, FAZ 11 | Tahmin & denetim ajanları + LangGraph çoklu ajan koordinasyonu ve insan onay akışı | Uzman ajanlar ve insan onaylı akış tamamlanır | Tamamlandı |
| **O7** | 2026-12-30 | Çarşamba | FAZ 12 | Folium harita entegrasyonu; deprem, sel ve yangın simülasyonları | Harita ve üç afet simülasyonu çalışır | Tamamlandı |
| **O8** | 2027-01-02 | Cumartesi | FAZ 13, FAZ 14 | Uçtan uca testler, hata giderme, README, mimari belge, sunum, `v1.0` | AFETNET v1.0 teslimi | Devam ediyor (FAZ 13 Tamamlandı) |

---

## Haftalık Görünüm (Gantt Çubuğu)

```text
Durum | Faz / Aşama                  | H1 (9-12 Ara) | H2 (16-19 Ara) | H3 (23-26 Ara) | H4 (30 Ara-2 Oca)
------|------------------------------|---------------|----------------|----------------|------------------
[✓]   | FAZ 01: Proje Kurulumu       | █             |                |                |
[✓]   | FAZ 02: Arayüz Tasarımı      | ██            |                |                |
[✓]   | FAZ 03: Veritabanı & İhbar   |  █            | █              |                |
[✓]   | FAZ 04: Yönetim Paneli       |               | █              |                |
[✓]   | FAZ 05: Sınıflandırma YZ     |               | █              |                |
[✓]   | FAZ 06: Risk Analizi         |               |  █             |                |
[✓]   | FAZ 07: Ekip Ajanı           |               |                | █              |
[✓]   | FAZ 08: Kaynak Yönetim Ajanı |               |                | █              |
[✓]   | FAZ 09: Rota Hesaplama Ajanı |               |                | █              |
[✓]   | FAZ 10: Tahmin & Denetim     |               |                |  █             |
[✓]   | FAZ 11: Çoklu Ajan (LangGr.) |               |                |  █             |
[✓]   | FAZ 12: Harita & Simülasyon  |               |                |                | █
[✓]   | FAZ 13: Test & İyileştirme   |               |                |                |  █
[ ]   | FAZ 14: Dokümantasyon & v1.0 |               |                |                |  █
```

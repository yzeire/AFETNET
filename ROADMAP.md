# AFETNET – 4 Haftalık Proje Yol Haritası

**Proje:** Yapay Zekâ Destekli Afet Yönetimi ve Karar Destek Sistemi  
**Süre:** 4 hafta (9 Aralık 2026 – 2 Ocak 2027)  
**Çalışma düzeni:** Haftada 2 oturum (Çarşamba ve Cumartesi)  
**Toplam:** 8 oturum  
**Durum:** **Tamamlandı – AFETNET `v1.0.0` (`14 / 14` faz)**

## Genel hedef
Güvenli örnek/simülasyon verileri üzerinde çalışan; afet ihbarlarını sınıflandıran, açıklanabilir risk puanı üreten, ekip/kaynak/rota önerileri hazırlayan, harita ve simülasyon sunan bir karar destek prototipi geliştirmek.

## 1. Hafta – Temel altyapı (O1–O2)
- **O1 (Çarşamba):** FAZ 1 – Proje kurulumu; FAZ 2 – Arayüz tasarımına başlangıç. *(Tamamlandı)*
- **O2 (Cumartesi):** FAZ 2 – Arayüzün tamamlanması; FAZ 3 – SQLite veritabanı bağlantısı ve ihbar tablosu altyapısı. *(Tamamlandı)*

**Hafta çıktısı:** Çalışan uygulama iskeleti, tamamlanmış arayüz tasarımı ve SQLite veritabanı altyapısı.

## 2. Hafta – İhbar sistemi, panel ve ilk yapay zekâ modülleri (O3–O4)
- **O3 (Çarşamba):** FAZ 3 – İhbar ekleme, listeleme, detay ve kalıcılık testleri; FAZ 4 – Yönetim paneli, grafikler ve öncelikli ihbar listesi; FAZ 5 – İhbar metni sınıflandırma modeli. *(Tamamlandı)*
- **O4 (Cumartesi):** FAZ 6 – Açıklanabilir risk puanlama ve değerlendirme. *(Tamamlandı)*

**Hafta çıktısı:** Çalışan ihbar sistemi, yönetim paneli, afet türü sınıflandırması ve açıklamalı risk analizi.

## 3. Hafta – Uzman ajanlar ve çoklu ajan koordinasyonu (O5–O6)
- **O5 (Çarşamba):** FAZ 7 – Ekip koordinasyon ajanı; FAZ 8 – Kaynak yönetim ajanı; FAZ 9 – Dijkstra tabanlı rota hesaplama ajanı. *(Tamamlandı)*
- **O6 (Cumartesi):** FAZ 10 – Tahmin ve denetim ajanları; FAZ 11 – LangGraph ile çoklu ajan koordinasyonu ve insan onay akışı. *(Tamamlandı)*

**Hafta çıktısı:** Ekip, kaynak, rota önerileri; ihtiyaç tahmini, denetim ve insan onayına sunulan LangGraph planı.

## 4. Hafta – Harita, simülasyon, test ve teslim (O7–O8)
- **O7 (Çarşamba):** FAZ 12 – Folium harita entegrasyonu ve deprem, sel, yangın simülasyonları. *(Tamamlandı)*
- **O8 (Cumartesi):** FAZ 13 – Test ve iyileştirme; FAZ 14 – Dokümantasyon ve teslim (`v1.0.0`). *(Tamamlandı)*

**Hafta çıktısı:** Entegre AFETNET `v1.0.0` prototipi, test kayıtları, `README.md`, [docs/MIMARI_OZET.md](./docs/MIMARI_OZET.md) ve [docs/SUNUM_OZETI.md](./docs/SUNUM_OZETI.md).

## Faz sırası (14 / 14 Tamamlandı)
1. [✓] **FAZ 1 – Proje kurulumu**
2. [✓] **FAZ 2 – Arayüz tasarımı**
3. [✓] **FAZ 3 – Veritabanı ve ihbar sistemi**
4. [✓] **FAZ 4 – Yönetim paneli**
5. [✓] **FAZ 5 – İhbar sınıflandırma yapay zekâsı**
6. [✓] **FAZ 6 – Açıklanabilir risk analizi**
7. [✓] **FAZ 7 – Ekip koordinasyon ajanı**
8. [✓] **FAZ 8 – Kaynak yönetim ajanı**
9. [✓] **FAZ 9 – Rota hesaplama ajanı**
10. [✓] **FAZ 10 – Tahmin ve denetim ajanları**
11. [✓] **FAZ 11 – Çoklu ajan koordinasyonu (LangGraph)**
12. [✓] **FAZ 12 – Harita ve afet simülasyonu (Folium)**
13. [✓] **FAZ 13 – Test ve iyileştirme**
14. [✓] **FAZ 14 – Dokümantasyon ve teslim (`v1.0.0`)**

## Kilometre taşları
- **O3:** Temel uygulama, ihbar sistemi, yönetim paneli ve sınıflandırma YZ çalışır. *(Tamamlandı)*
- **O4:** Açıklanabilir risk analizi çalışır. *(Tamamlandı)*
- **O6:** Uzman ajanlar ve insan onaylı LangGraph akışı tamamlanır. *(Tamamlandı)*
- **O7:** Harita ve üç afet simülasyonu çalışır. *(Tamamlandı)*
- **O8:** Testler, dokümantasyon ve `v1.0.0` teslimi tamamlanır. *(Tamamlandı)*

## Güvenlik ve kapsam sınırı
AFETNET ilk sürümde güvenli örnek/simülasyon verileriyle çalışır. Gerçek zamanlı AFAD entegrasyonu ve gerçek saha operasyonları kapsam dışıdır. Sistem gerçek kurtarma, sağlık, sevkiyat veya kaynak tahsisi kararlarını otomatik uygulamaz. Kritik operasyon planları yetkili insan onayına sunulur.

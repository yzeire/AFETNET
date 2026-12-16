# AFETNET – 4 Haftalık Proje Yol Haritası

**Proje:** Yapay Zekâ Destekli Afet Yönetimi ve Karar Destek Sistemi  
**Süre:** 4 hafta (9 Aralık 2026 – 2 Ocak 2027)  
**Çalışma düzeni:** Haftada 2 oturum (Çarşamba ve Cumartesi)  
**Toplam:** 8 oturum  
**Hedef:** AFETNET v1.0

## Genel hedef
Güvenli örnek/simülasyon verileri üzerinde çalışan; afet ihbarlarını sınıflandıran, açıklanabilir risk puanı üreten, ekip/kaynak/rota önerileri hazırlayan, harita ve simülasyon sunan bir karar destek prototipi geliştirmek.

## 1. Hafta – Temel altyapı (O1–O2)
- **O1 (Çarşamba):** FAZ 1 – Proje kurulumu; FAZ 2 – Arayüz tasarımına başlangıç.
- **O2 (Cumartesi):** FAZ 2 – Arayüzün tamamlanması; FAZ 3 – SQLite veritabanı bağlantısı ve ihbar tablosu altyapısı.

**Hafta çıktısı:** Çalışan uygulama iskeleti, tamamlanmış arayüz tasarımı ve SQLite veritabanı altyapısı.

## 2. Hafta – İhbar sistemi, panel ve ilk yapay zekâ modülleri (O3–O4)
- **O3 (Çarşamba):** FAZ 3 – İhbar ekleme, listeleme, detay ve kalıcılık testleri; FAZ 4 – Yönetim paneli, grafikler ve öncelikli ihbar listesi.
- **O4 (Cumartesi):** FAZ 5 – İhbar metni sınıflandırma modeli; FAZ 6 – Açıklanabilir risk puanlama ve değerlendirme.

**Hafta çıktısı:** Çalışan ihbar sistemi, yönetim paneli, afet türü sınıflandırması ve açıklamalı risk analizi.

## 3. Hafta – Uzman ajanlar ve çoklu ajan koordinasyonu (O5–O6)
- **O5 (Çarşamba):** FAZ 7 – Ekip koordinasyon ajanı; FAZ 8 – Kaynak yönetim ajanı; FAZ 9 – Dijkstra tabanlı rota hesaplama ajanı.
- **O6 (Cumartesi):** FAZ 10 – Tahmin ve denetim ajanları; FAZ 11 – LangGraph ile çoklu ajan koordinasyonu ve insan onay akışı.

**Hafta çıktısı:** Ekip, kaynak, rota önerileri; ihtiyaç tahmini, denetim ve insan onayına sunulan LangGraph planı.

## 4. Hafta – Harita, simülasyon, test ve teslim (O7–O8)
- **O7 (Çarşamba):** FAZ 12 – Folium harita entegrasyonu ve deprem, sel, yangın simülasyonları.
- **O8 (Cumartesi):** FAZ 13 – Test ve iyileştirme; FAZ 14 – Dokümantasyon ve teslim (`v1.0`).

**Hafta çıktısı:** Entegre AFETNET v1.0 prototipi, test kayıtları, README, mimari belge ve sunum.

## Faz sırası (ayrıntılı dosyalar)
Her fazın kapsamı, yapılacaklar listesi ve ilgili dosyaları bağlamı şişirmemek için `fazlar/` klasöründe ayrı dosyalarda tutulur:

1. [FAZ 1 – Proje kurulumu](./fazlar/faz-1.md)
2. [FAZ 2 – Arayüz tasarımı](./fazlar/faz-2.md)
3. [FAZ 3 – Veritabanı ve ihbar sistemi](./fazlar/faz-3.md)
4. [FAZ 4 – Yönetim paneli](./fazlar/faz-4.md)
5. [FAZ 5 – İhbar sınıflandırma yapay zekâsı](./fazlar/faz-5.md)
6. [FAZ 6 – Açıklanabilir risk analizi](./fazlar/faz-6.md)
7. [FAZ 7 – Ekip koordinasyon ajanı](./fazlar/faz-7.md)
8. [FAZ 8 – Kaynak yönetim ajanı](./fazlar/faz-8.md)
9. [FAZ 9 – Rota hesaplama ajanı](./fazlar/faz-9.md)
10. [FAZ 10 – Tahmin ve denetim ajanları](./fazlar/faz-10.md)
11. [FAZ 11 – Çoklu ajan koordinasyonu](./fazlar/faz-11.md)
12. [FAZ 12 – Harita ve afet simülasyonu](./fazlar/faz-12.md)
13. [FAZ 13 – Test ve iyileştirme](./fazlar/faz-13.md)
14. [FAZ 14 – Dokümantasyon ve teslim](./fazlar/faz-14.md)

## Kilometre taşları
- **O3:** Temel uygulama, ihbar sistemi ve yönetim paneli çalışır.
- **O4:** Sınıflandırma ve risk analizi çalışır.
- **O6:** Uzman ajanlar ve insan onaylı LangGraph akışı tamamlanır.
- **O7:** Harita ve üç afet simülasyonu çalışır.
- **O8:** Testler, dokümantasyon ve `v1.0` etiketi tamamlanır.

## Her oturumun sonunda
1. Değişiklikleri çalıştır ve test et.
2. Hataları düzelt veya açıkça kaydet.
3. Yalnızca tamamlanan işleri commit/push et.
4. Bir sonraki oturum için kalan işleri not et.

## Güvenlik ve kapsam sınırı
AFETNET ilk sürümde güvenli örnek/simülasyon verileriyle çalışır. Gerçek zamanlı AFAD entegrasyonu ve gerçek saha operasyonları kapsam dışıdır. Sistem gerçek kurtarma, sağlık, sevkiyat veya kaynak tahsisi kararlarını otomatik uygulamaz. Kritik operasyon planları yetkili insan onayına sunulur.

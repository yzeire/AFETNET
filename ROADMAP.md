# AFETNET – 4 Haftalık Proje Yol Haritası

**Proje:** Yapay Zekâ Destekli Afet Yönetimi ve Karar Destek Sistemi  
**Süre:** 4 hafta  
**Çalışma düzeni:** Haftada 3 oturum  
**Toplam:** 12 oturum / yaklaşık 36 saat  
**Hedef:** AFETNET v1.0

## Genel hedef
Güvenli örnek/simülasyon verileri üzerinde çalışan; afet ihbarlarını sınıflandıran, açıklanabilir risk puanı üreten, ekip/kaynak/rota önerileri hazırlayan, harita ve simülasyon sunan bir karar destek prototipi geliştirmek.

## 1. Hafta – Temel altyapı (O1–O3)
- **O1:** FAZ 1 – Proje kurulumu; FAZ 2 – Arayüz tasarımına başlangıç.
- **O2:** FAZ 2 – Arayüzün tamamlanması; FAZ 3 – Veritabanı altyapısı.
- **O3:** FAZ 3 – İhbar ekleme, listeleme, detay ve kalıcılık testleri.

**Hafta çıktısı:** Çalışan uygulama iskeleti, temel arayüz ve SQLite tabanlı ihbar sistemi.

## 2. Hafta – Panel ve ilk yapay zekâ modülleri (O4–O6)
- **O4:** FAZ 4 – Yönetim paneli, grafikler ve öncelikli ihbar listesi.
- **O5:** FAZ 5 – İhbar metni sınıflandırma modeli.
- **O6:** FAZ 6 – Açıklanabilir risk puanlama ve değerlendirme.

**Hafta çıktısı:** Yönetim paneli, afet türü sınıflandırması ve açıklamalı risk analizi.

## 3. Hafta – Uzman ajanlar (O7–O9)
- **O7:** FAZ 7 – Ekip koordinasyon ajanı; FAZ 8 – Kaynak yönetim ajanı.
- **O8:** FAZ 9 – Dijkstra tabanlı rota hesaplama ajanı.
- **O9:** FAZ 10 – Tahmin ve denetim ajanları.

**Hafta çıktısı:** Ekip, kaynak, rota önerileri; ihtiyaç tahmini ve ajan çıktısı denetimi.

## 4. Hafta – Entegrasyon, harita ve teslim (O10–O12)
- **O10:** FAZ 11 – LangGraph ile çoklu ajan koordinasyonu ve insan onay akışı.
- **O11:** FAZ 12 – Folium harita entegrasyonu ve deprem, sel, yangın simülasyonları.
- **O12:** FAZ 13 – Test ve iyileştirme; FAZ 14 – Dokümantasyon ve teslim.

**Hafta çıktısı:** Entegre AFETNET v1.0 prototipi, test kayıtları, README, mimari belge ve sunum.

## Faz sırası
1. FAZ 1 – Proje kurulumu
2. FAZ 2 – Arayüz tasarımı
3. FAZ 3 – Veritabanı ve ihbar sistemi
4. FAZ 4 – Yönetim paneli
5. FAZ 5 – İhbar sınıflandırma yapay zekâsı
6. FAZ 6 – Açıklanabilir risk analizi
7. FAZ 7 – Ekip koordinasyon ajanı
8. FAZ 8 – Kaynak yönetim ajanı
9. FAZ 9 – Rota hesaplama ajanı
10. FAZ 10 – Tahmin ve denetim ajanları
11. FAZ 11 – Çoklu ajan koordinasyonu
12. FAZ 12 – Harita ve afet simülasyonu
13. FAZ 13 – Test ve iyileştirme
14. FAZ 14 – Dokümantasyon ve teslim

## Kilometre taşları
- **O3:** Temel uygulama ve ihbar sistemi çalışır.
- **O6:** Sınıflandırma ve risk analizi çalışır.
- **O9:** Uzman ajanlar tamamlanır.
- **O10:** Çoklu ajan akışı insan onayına plan sunar.
- **O11:** Harita ve üç afet simülasyonu çalışır.
- **O12:** Testler, dokümantasyon ve v1.0 etiketi tamamlanır.

## Her oturumun sonunda
1. Değişiklikleri çalıştır ve test et.
2. Hataları düzelt veya açıkça kaydet.
3. Yalnızca tamamlanan işleri commit/push et.
4. Bir sonraki oturum için kalan işleri not et.

## Güvenlik ve kapsam sınırı
AFETNET ilk sürümde güvenli örnek/simülasyon verileriyle çalışır. Gerçek zamanlı AFAD entegrasyonu ve gerçek saha operasyonları kapsam dışıdır. Sistem gerçek kurtarma, sağlık, sevkiyat veya kaynak tahsisi kararlarını otomatik uygulamaz. Kritik operasyon planları yetkili insan onayına sunulur.

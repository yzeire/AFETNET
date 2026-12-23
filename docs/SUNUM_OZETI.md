# AFETNET v1.0 – Sunum ve Demo Rehberi

Bu doküman, **AFETNET v1.0** prototipinin jüri, paydaş veya ekip sunumu için 8 slayttan oluşan özet anlatımını ve canlı demo akışını içerir.

---

## Slayt 1 – Problem ve Motivasyon
- Deprem, sel ve yangın gibi afetlerde ihbarların hızla artması, ekip/stok/rota bilgisinin dağınık olması ve karar baskısı koordinasyonu zorlaştırır.
- Karar vericilerin yalnızca "kara kutu" skorlara değil, **açıklanabilir risk analizine** ve **insan onaylı** bütüncül operasyon taslaklarına ihtiyacı vardır.

## Slayt 2 – AFETNET Çözüm Özeti
- **AFETNET**, güvenli simülasyon verileri üzerinde çalışan yapay zekâ destekli bir afet yönetimi ve karar destek prototipidir.
- İhbar toplama → YZ sınıflandırma → açıklanabilir risk analizi → 5 uzman ajan → LangGraph koordinasyonu & insan onayı → Folium harita ve simülasyon zincirini tek arayüzde birleştirir.

## Slayt 3 – Güvenlik ve Etik İlkeler (Kapsam Sınırı)
- Gerçek zamanlı AFAD entegrasyonu veya gerçek saha operasyonu yapılmaz.
- Otomatik sevkiyat, kurtarma veya stok düşümü yoktur; tüm kritik planlar **yetkili insan onayı** gerektirir.
- Her yapay zekâ ve ajan modülü kendi **model sınırlamalarını** kullanıcıya şeffaf biçimde gösterir.

## Slayt 4 – Mimari ve Teknoloji Yığını
- **Arayüz:** Streamlit (`st.navigation`, `st.echarts_chart`, `st.iframe`)
- **Veri & Kalıcılık:** SQLite (`src/db/database.py`) ve `data/` simülasyon veri setleri
- **Yapay Zekâ:** Scikit-learn (TF-IDF + LogisticRegression) + faktör bazlı açıklanabilir risk modeli
- **Çoklu Ajan & Graf:** NetworkX (Dijkstra) + LangGraph (`StateGraph`)
- **Harita:** Folium (katmanlı operasyon haritası ve 3 afet simülasyonu)

## Slayt 5 – Uzman Ajanlar ve LangGraph Akışı
- **Ekip Ajanı (FAZ 07):** Uzmanlık, müsaitlik, kapasite ve yakınlık puanlaması.
- **Kaynak Ajanı (FAZ 08):** Su, gıda, ilaç, battaniye ihtiyacı, depo tahsisi ve eksik tespiti.
- **Rota Ajanı (FAZ 09):** Kapalı yolları dışlayan Dijkstra ana ve alternatif rota hesabı.
- **Tahmin & Denetim Ajanları (FAZ 10):** 6–48 saat yoğunluk tahmini ve çapraz çelişki kontrolü.
- **LangGraph & İnsan Onayı (FAZ 11):** 6 düğümlü koordinasyon akışı ve `Onaylandı` / `Revizyon İstendi` kapısı.

## Slayt 6 – Canlı Demo Akışı (5 Dakika)
1. **Ana Ekran:** Kapsam sınırı bildirimi ve modül durum kartları.
2. **İhbar Sistemi:** Yeni bir ihbar girip Scikit-learn ile otomatik afet türü sınıflandırmasını ve risk özetini gösterin.
3. **Yönetim Paneli:** Canlı KPI metrikleri, ECharts dağılım grafikleri, öncelik tablosu ve açıklanabilir risk faktör kırılımını açın.
4. **Uzman Ajanlar:** Ekip, Kaynak, Rota ve Tahmin/Denetim görünümlerini gezip altta **LangGraph Operasyon Planı Oluştur → Planı Onayla** akışını çalıştırın.
5. **Harita ve Simülasyon:** Deprem, Sel veya Yangın senaryosunu şiddet 4 ile başlatıp Folium haritada etki alanını, kapalı yolları ve güvenli rotayı gösterin.

## Slayt 7 – Test ve Doğrulama Sonuçları
- Tüm katmanlar (DB, sınıflandırıcı, risk analizi, 5 uzman ajan, LangGraph akışı, Folium simülasyonları ve Streamlit `AppTest` akışları) `pytest` ile otomatik olarak doğrulanır.
- Boş veri, ulaşılamaz rota, eksik stok ve kritik denetim çelişkisi gibi kenar durumlar test kapsamındadır.

## Slayt 8 – Sınırlamalar ve Gelecek Çalışmalar (v2.0 Vizyonu)
- Sentetik İzmir veri setlerinin gerçek açık veri / Coğrafi Bilgi Sistemi (CBS) katmanlarıyla genişletilmesi.
- Gerçek zamanlı sensör / hava durumu beslemeleri ve yetki bazlı çok kullanıcılı onay günlüğü.

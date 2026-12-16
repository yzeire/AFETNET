# FAZ 3 – Veritabanı ve İhbar Sistemi

- **Oturum / Tarih:** O2 (12 Aralık 2026, Cumartesi) & O3 (16 Aralık 2026, Çarşamba)
- **Durum:** Devam ediyor (O2 DB altyapısı tamamlandı; O3 form & CRUD işlemleri yapılacak)

## Amaç
SQLite veritabanı bağlantısını kurmak; deprem, sel ve yangın kategorilerinde ihbar ekleme, listeleme, detay inceleme ve kalıcılık akışını tamamlamak.

## Yapılacaklar
- [x] **O2:** `src/db/database.py` SQLite bağlantısı ve `incidents` tablosu şeması
- [x] **O2:** `tests/test_db.py` şema, bağlantı ve `CHECK` kısıtlama testleri
- [ ] **O3:** `create_incident`, `get_incident_by_id`, `update_incident_status` fonksiyonları
- [ ] **O3:** `app_pages/ihbar_sistemi.py` üzerinde aktif ihbar ekleme formu ve detay görünümü
- [ ] **O3:** Kalıcılık ve uçtan uca ihbar ekleme/listeleme `AppTest` testleri

## İlgili Dosyalar
- `src/db/database.py`
- `src/db/__init__.py`
- `app_pages/ihbar_sistemi.py`
- `tests/test_db.py`

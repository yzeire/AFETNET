"""AFETNET uygulama sabitleri ve yapılandırma bilgileri."""

from dataclasses import dataclass

APP_NAME = "AFETNET"
APP_VERSION = "0.9.0-o5"
APP_SUBTITLE = "Yapay zekâ destekli afet yönetimi ve karar destek prototipi"

SAFETY_NOTICE_TITLE = "Simülasyon ve karar destek kapsam sınırı"
SAFETY_NOTICE_TEXT = (
    "AFETNET yalnızca güvenli örnek ve simülasyon verileri üzerinde çalışır. "
    "Gerçek saha operasyonu yürütmez; kurtarma, sağlık veya sevkiyat kararlarını "
    "otomatik uygulamaz. Tüm kritik operasyon planları yetkili insan onayına sunulur."
)


@dataclass(frozen=True)
class ModuleCard:
    """Ana ekranda gösterilen sistem modülü özet kartı."""

    title: str
    phase: str
    icon: str
    status_label: str
    status_color: str
    summary: str
    page_path: str


DISASTER_TYPES: tuple[tuple[str, str, str], ...] = (
    ("Deprem", ":material/crisis_alert:", "Enkaz, yapısal hasar ve arama-kurtarma öncelikli senaryolar"),
    ("Sel", ":material/flood:", "Su baskını, tahliye ve ulaşım kesintisi odaklı senaryolar"),
    ("Yangın", ":material/local_fire_department:", "Yayılım riski, söndürme ekibi ve güvenlik koridoru senaryoları"),
)

SYSTEM_MODULES: tuple[ModuleCard, ...] = (
    ModuleCard(
        title="İhbar ve kayıt sistemi",
        phase="FAZ 03",
        icon=":material/campaign:",
        status_label="Aktif (FAZ 03)",
        status_color="green",
        summary="Deprem, sel ve yangın ihbarlarının oluşturulması, listelenmesi ve SQLite kalıcılığı.",
        page_path="app_pages/ihbar_sistemi.py",
    ),
    ModuleCard(
        title="Yönetim paneli ve risk analizi",
        phase="FAZ 04–06",
        icon=":material/dashboard:",
        status_label="Tamamlandı (FAZ 04–06)",
        status_color="green",
        summary="Canlı KPI metrikleri, dağılım grafikleri, Scikit-learn sınıflandırma ve faktör bazlı açıklanabilir risk analizi.",
        page_path="app_pages/yonetim_paneli.py",
    ),
    ModuleCard(
        title="Uzman ajanlar ve koordinasyon",
        phase="FAZ 07–11",
        icon=":material/hub:",
        status_label="Kısmen aktif (FAZ 07–09)",
        status_color="green",
        summary="Ekip koordinasyon, kaynak yönetim ve Dijkstra rota hesaplama ajanları aktif; tahmin/denetim ve LangGraph insan onay akışı sıradaki fazlarda eklenecek.",
        page_path="app_pages/uzman_ajanlar.py",
    ),
    ModuleCard(
        title="Harita ve afet simülasyonu",
        phase="FAZ 12",
        icon=":material/map:",
        status_label="Arayüz hazır",
        status_color="blue",
        summary="Folium harita üzerinde ihbar, ekip ve kaynak konumları ile üç afet senaryosu simülasyonu.",
        page_path="app_pages/harita_simulasyon.py",
    ),
)

"""
src/simulation_film/series_director.py
=======================================
"Klon Aklın Uyanışı" / "Awakening of the Clone Mind" — 8 Bölümlük Sezon 1 Yönetmeni.

Seçenek C (A+B Birleşimi):
- Çekilişle NASA gezisi kazanma + kendi algoritmasına benzeyen gizemli kara delik sinyali
- VIP uçuş simülatörünün gerçek fırlatma çıkmasıyla yörüngeye fırlatılış
- 4 Perdelik (~4 dakikalık / 520–620 kelimelik) bölüm simülasyonu
- KESİN SIFIR SIZINTI (Zero-Leak):
  Bölüm 1–7 boyunca Ali kendini %100 gerçek sanır; intro/çip/klon/simülasyon kavramları
  yerel LLM prompt'una ASLA girmez. Yalnızca Bölüm 8'in final perdesinde fiziksel
  tekillik arkasındaki M4 masa & STH araba üzerindeki `sim_id` gerçeği ortaya çıkarır.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .sim_engine import (
    DEFAULT_DB_PATH,
    _build_memory_context,
    _connect,
    _evaluate_day_outcome,
    _parse_subject_response,
    create_simulation,
    get_simulation,
    local_llm_chat,
)

# Doğrulanmış temiz ses klonları
SERIES_DEFAULT_CAST = {
    "ali": "vc_1796243800",       # Yapildi 1
    "subject": "vc_1796243800",   # Yapildi 1
    "narrator": "vc_1796244111",  # Erkek_4 (Gözlemci / Dünya)
    "elena": "vc_1796157722",     # kadin-2 (Yabancı aksanlı TR / EN NASA Bilim İnsanı)
    "kaptan": "vc_1796244160",    # Erkek_5 (Olgun Kaptan)
}

ISOLATED_INTRO_CONFIGS: Dict[str, Dict[str, Any]] = {
    "tr": {
        "duration_sec": 25,
        "lines": [
            {
                "id": "intro_1",
                "environment": "intro_cosmos",
                "text": "Ben Ali. Antalya kıyısında kod yazan, kara düzen bağlama çalan, sabahları kuzu balığı bekleyen sıradan bir bilgisayar mühendisiydim.",
                "durationSec": 6.4,
            },
            {
                "id": "intro_2",
                "environment": "intro_earth_antalya",
                "text": "Bir çekilişi kazanıp NASA gezisine gittiğimde ve uzaydan gelen garip bir sinyalle o kara deliğe doğru fırlatıldığımda, hayatımın macerasına çıktığımı sandım.",
                "durationSec": 6.8,
            },
            {
                "id": "intro_3",
                "environment": "intro_macbook_desk",
                "text": "Rüzgârı, korkuyu, yerçekimini her şeyi gerçek hissettim.",
                "durationSec": 5.2,
            },
            {
                "id": "intro_4",
                "environment": "intro_silicon_chip",
                "text": "Ama aslında... ben hiç gerçek olmamışım.",
                "durationSec": 5.6,
            },
        ],
    },
    "en": {
        "duration_sec": 25,
        "lines": [
            {
                "id": "intro_1",
                "environment": "intro_cosmos",
                "text": "I'm Ali. Just a software engineer on the coast of Antalya—writing code, playing bağlama, waiting for sunrise.",
                "durationSec": 6.2,
            },
            {
                "id": "intro_2",
                "environment": "intro_earth_antalya",
                "text": "When I won a raffle trip to NASA and a cryptic deep-space signal launched me toward a black hole, I thought I was living the greatest mission of my life.",
                "durationSec": 6.8,
            },
            {
                "id": "intro_3",
                "environment": "intro_macbook_desk",
                "text": "I felt every breath, every wave of gravity, every heartbeat.",
                "durationSec": 5.2,
            },
            {
                "id": "intro_4",
                "environment": "intro_silicon_chip",
                "text": "But the truth was... I was never real at all.",
                "durationSec": 5.6,
            },
        ],
    },
}

_PERSONA_BIO_TR = (
    "Adı Ali Enes, Antalya sahilinde yaşayan 27 yaşında yetenekli bir bilgisayar mühendisi. "
    "Doğadan ilham alan optimizasyon algoritmaları (Balina Optimizasyon Algoritması) geliştiriyor. "
    "Odasında Creality CR-6 3D yazıcısıyla parçalar basıyor, hafta sonları kıyıda kuzu balığı avlıyor, "
    "stres atmak için kara düzen uzun sap bağlama çalıyor ve şans totemi olarak cebinde kırmızı bir Hot Wheels Super Treasure Hunt taşıyor. "
    "İngilizcesi A1 seviyesinde olduğu için yabancı meslektaşlarıyla kendi yazdığı anlık çeviri kulaklığıyla anlaşabiliyor."
)

_PERSONA_BIO_EN = (
    "Ali Enes, 27, a sharp computer engineer living by the coast of Antalya, Turkey. "
    "He develops nature-inspired Whale Optimization algorithms, prints custom gears on his Creality CR-6 3D printer, "
    "fishes along the Mediterranean rocks at dawn, plays bağlama to clear his mind, and carries a rare red Hot Wheels Super Treasure Hunt as a lucky totem. "
    "Because his spoken English is basic A1, he relies on a custom real-time local AI translation earbud he built himself."
)


def _ep(
    num: int,
    title_tr: str,
    title_en: str,
    envs: List[str],
    anomaly_id: str,
    suspicion_hint: int,
    acts_tr: List[str],
    acts_en: List[str],
    is_finale: bool = False,
) -> Dict[str, Any]:
    return {
        "episode_number": num,
        "title_tr": title_tr,
        "title_en": title_en,
        "environments": envs,
        "anomaly_id": anomaly_id,
        "suspicion_hint": suspicion_hint,
        "acts_tr": acts_tr,
        "acts_en": acts_en,
        "is_finale": is_finale,
    }


OPTION_C_EPISODES: List[Dict[str, Any]] = [
    _ep(
        1,
        "Şanslı Bilet ve Çalınan Kod",
        "The Lucky Ticket & The Stolen Pattern",
        ["antalya_coast", "ali_workshop", "nasa_briefing", "nasa_briefing"],
        "normal_day",
        6,
        [
            "Perde 1 (Antalya Sahili & Atölye): Ali sabah kıyıda olta atarken telefonu çalar; katıldığı uluslararası mühendislik çekilişini kazanıp NASA VIP gezisine davet edilmiştir. Gizli mikro-olay: Kıyıya vuran dalganın köpüğü tam 4.00 saniyede birebir aynı şekille tekrarlanır.",
            "Perde 2 (Atölye Hazırlığı): Ali CR-6 3D yazıcısından küçük bir kulaklık kılıfı alır, cebine kırmızı Hot Wheels STH arabasını koyar ve İngilizce A1 çeviri kulaklığını eşleştirir.",
            "Perde 3 (NASA Gözlem Merkezi): Dr. Elena Vance ekibe derin uzaydaki yeni bir kara delik anomalisinden gelen bozuk veri grafiğini gösterir. Ali şoke olur çünkü sinyal deseni, Antalya'da yazdığı Balina Optimizasyon algoritmasının adımlarına tıpatıp benzemektedir.",
            "Perde 4 (Cliffhanger): Ali çeviri kulaklığından konuşarak Dr. Elena'ya sinyalin şifresini gösterir. Ekran aniden yeşile döner; Dr. Elena nefesini tutarak Ali'ye 'Özel simülatör testine girmen gerekiyor' der.",
        ],
        [
            "Act 1 (Antalya Coast): Fishing by the rocks at sunrise, Ali gets the call: he won the international engineering raffle for a VIP NASA tour. Micro-anomaly: a crashing wave repeats the exact same foam shape twice.",
            "Act 2 (Workshop): Ali grabs his A1 translation earbud printed on his Creality CR-6 and pockets his red Hot Wheels STH totem.",
            "Act 3 (NASA Control Room): Dr. Elena Vance projects an encrypted black-hole signal on the giant screen. Ali freezes—the wave pattern matches his own Whale Optimization code.",
            "Act 4 (Cliffhanger): Ali decodes the first pulse. The console locks green, and Elena whispers that he must step into the next-gen flight capsule immediately.",
        ],
    ),
    _ep(
        2,
        "Simülatör Sandı, Yörünge Çıktı",
        "The Simulator Trap",
        ["nasa_briefing", "launch_pad", "launch_pad", "deep_space_cockpit"],
        "npc_loop",
        10,
        [
            "Perde 1 (VIP Kapsül): Dr. Elena, Ali'yi yeni nesil 'Sıfır Yerçekimi Simülatörü'ne alır. Kapsül kapısı hidrolik sesle kilitlenir.",
            "Perde 2 (Gerçek Ateşleme): Geri sayım başlar. Titreşim koltukları sarsarken yerçekimi Ali'yi koltuğa yapıştırır — bu bir simülatör için imkânsız G kuvvetidir.",
            "Perde 3 (A1 Kulaklık Anomalisi): Telsizden Dr. Elena konuşur ama Ali kendi A1 çeviri kulaklığının Elena cümleye başlamadan 0.8 saniye önce Türkçe çeviriyi kulağına fısıldadığını fark eder!",
            "Perde 4 (Yörünge Cliffhanger): Dış zırh kapakları açılır. Camın ötesinde mavi Dünya dönmektedir. Kaptan telsizden yalnızca 'Kilit rotası aktif' der ve aynı cümleyi virgülüne kadar tekrar eder.",
        ],
        [
            "Act 1 (VIP Capsule): Elena straps Ali into what is billed as a next-gen Zero-G simulator. The hatch seals tight.",
            "Act 2 (Real Ignition): Heavy G-force pins Ali into the seat—far too real for hydraulics.",
            "Act 3 (Earbud Glitch): Ali's custom A1 translator whispers Elena's Turkish translation 0.8 seconds BEFORE Elena opens her mouth.",
            "Act 4 (Orbit Cliffhanger): Blast shields retract revealing the glowing blue Earth below. The Captain repeats the exact same status sentence word for word.",
        ],
    ),
    _ep(
        3,
        "Yörüngedeki Piksel Çatlağı",
        "Pixel Tear Above the Sea",
        ["orbital_station", "orbital_station", "deep_space_cockpit", "deep_space_cockpit"],
        "sky_glitch",
        14,
        [
            "Perde 1 (İstasyon): Yörünge istasyonuna kenetlenirler. Kaptan tüm itirazlara rağmen merkezin rotasını kara delik koridoruna çevirdiğini söyler.",
            "Perde 2 (Sıfır Yerçekiminde STH): Ali cebinden kırmızı Hot Wheels STH arabasını çıkarıp havada döndürürken araba havada 1 saniyeliğine donup tekrar döner.",
            "Perde 3 (Antalya'ya Bakış): İstasyon penceresinden Dünya'ya, özellikle Antalya kıyı şeridine baktığında denizin bir karelik şeridinin anlık olarak ikiye bölünüp yenilendiğini görür.",
            "Perde 4 (Cliffhanger): Dr. Elena bunu 'kozmetik radyasyon lens hatası' diye geçiştirir ama kamera lensinde hiçbir çatlak yoktur.",
        ],
        [
            "Act 1 (Orbital Station): Docking completes, and the Captain locks a trajectory directly toward the black hole sector.",
            "Act 2 (Zero-G Totem): Ali spins his red Hot Wheels STH in mid-air; for one full second it freezes motionless in space.",
            "Act 3 (Looking Home): Gazing down toward Antalya's coast from orbit, a rectangular strip of the Mediterranean sea flickers like a refreshing screen.",
            "Act 4 (Cliffhanger): Elena brushes it off as optical radiation glare, though no sensor on the hull registers a flare.",
        ],
    ),
    _ep(
        4,
        "Kara Düzen Bağlama ve Döngü",
        "The Tuning Loop",
        ["deep_space_cockpit", "orbital_station", "deep_space_cockpit", "blackhole_horizon"],
        "npc_loop",
        15,
        [
            "Perde 1 (Yolculuk Stresi): Günler geçerken Ali stresini azaltmak için yanında getirdiği küçük seyahat bağlamasıyla kara düzen bir ezgi çalar.",
            "Perde 2 (Müzikteki Matematik): Bağlama telinden çıkan tınılar gemi konsolundaki kara delik frekans spektrumuyla beklenmedik biçimde rezonansa girer.",
            "Perde 3 (NPC Mürettebat): Kaptan kahve uzatır ve 1. gün söylediği bir cümleyi saniye sektirmeden, aynı nefes ve aynı vurguyla tekrarlar. Ali aynı anı ikinci kez yaşadığını anlar.",
            "Perde 4 (Cliffhanger): Ali gemi sistem loglarını açar; mürettebatın uyku/konuşma döngüsünün 24 saatlik değil sabit 'render döngüleri' halinde olduğunu gösteren tuhaflıklar fark eder.",
        ],
        [
            "Act 1 (Deep Space Drift): To ease mission tension, Ali strums an Anatolian kara düzen melody on his compact travel bağlama.",
            "Act 2 (Resonance): The acoustic frequencies unexpectedly harmonize with the black hole telemetry waveform.",
            "Act 3 (Looping Crew): The Captain hands over coffee and repeats a sentence from earlier in the exact same cadence, down to the breath pause.",
            "Act 4 (Cliffhanger): Checking ship logs, Ali spots uncanny repeating timestamps governing the crew's routines.",
        ],
    ),
    _ep(
        5,
        "24 Gigabaytlık Çekim Dalgası",
        "24 Gigabytes of Gravity",
        ["blackhole_horizon", "deep_space_cockpit", "blackhole_horizon", "blackhole_horizon"],
        "memory_mismatch",
        17,
        [
            "Perde 1 (Olay Ufkuna Yaklaşma): Kara delik dev bir altın halka gibi önlerinde büyür. Gemi gövdesi titreşir.",
            "Perde 2 (WOA Analizi): Ali Balina Optimizasyon kodunu çekim dalgalarına uygular ve ham çıktıyı inceler.",
            "Perde 3 (Hex Adres Şoku): Çekim gücü verileri fizik birimi (Newton/Pascal) yerine düzenli bellek blokları ve '24GB Unified' benzeri adres kalıpları vermektedir.",
            "Perde 4 (Cliffhanger): Ali bunu Elena'ya sorunca telsizde yüksek statik patlar ve geminin tüm saatleri 17 dakika geriye atlar.",
        ],
        [
            "Act 1 (Approaching Horizon): The spinning accretion disk fills the forward viewport.",
            "Act 2 (WOA Telemetry): Ali feeds gravitational wave readings into his Whale Optimization solver.",
            "Act 3 (Memory Addresses): Instead of astrophysical constants, the residual noise aligns into clean hexadecimal blocks capped at a familiar 24-unit address boundary.",
            "Act 4 (Cliffhanger): When Ali confronts Elena, static blasts the comms and every ship clock snaps backward 17 minutes.",
        ],
    ),
    _ep(
        6,
        "Donan Yıldızlar",
        "When the Stars Froze",
        ["orbital_station", "deep_space_cockpit", "blackhole_horizon", "deep_space_cockpit"],
        "voice_from_above",
        16,
        [
            "Perde 1 (Sessiz İstasyon): Saat sıçramasından sonra koridorlardaki ışıklar hafifçe titreşir; Kaptan tek kelime etmeden kokpite bakmaktadır.",
            "Perde 2 (Donmuş Uzay): Ali camdan dışarı bakar; yıldız alanı ve akresyon tozu 3 tam saniye boyunca tamamen hareketsiz donar.",
            "Perde 3 (Düşünce Sızıntısı): Gemi radyosu cızırdar ve Ali'nin az önce kimseye söylemediği gizli düşüncesini birebir kelimelerle geri okur.",
            "Perde 4 (Cliffhanger): Çekiliş davet mailinin ekinde yalnızca kendi bilgisayarından bildiği bir dosya etiketi bulur — buraya tesadüfen gelmediği kesinleşir.",
        ],
        [
            "Act 1 (Silent Corridor): After the clock jump, cabin lights stutter and the Captain stands completely still.",
            "Act 2 (Frozen Cosmos): Looking out the viewport, every star and accretion particle locks completely frozen for three full seconds.",
            "Act 3 (Radio Echo): The cabin radio crackles—and speaks Ali's unspoken inner worry aloud verbatim.",
            "Act 4 (Cliffhanger): Checking the original raffle confirmation header, Ali discovers a local timestamp signature only his own workstation could produce.",
        ],
    ),
    _ep(
        7,
        "Tel Kafeslerin Ardında",
        "Behind the Wireframe",
        ["deep_space_cockpit", "blackhole_horizon", "blackhole_horizon", "silicon_core"],
        "sky_glitch",
        14,
        [
            "Perde 1 (Son Dalış): Gemi kontrolü kaybeder; sistemi kurtarmak ve eve dönmek için Ali kapsülü tek başına olay ufkunun içine sürer.",
            "Perde 2 (Fizik Kırılıyor): Merkezdeki çekim sıfırlanır. Kapsülün duvarları yarı saydamlaşıp parlayan üçgen tel kafeslere (wireframe) dönüşür.",
            "Perde 3 (Çekilişin Sırrı): Dr. Elena ve Kaptan'ın sesleri bozulup birer sentez yankısına dönüşür; boşlukta yıldızlar yerine Akan Python ve Three.js koordinat ızgaraları görünür.",
            "Perde 4 (Cliffhanger): Kara deliğin karanlık tekilliği ikiye ayrılır ve ötesinde parlayan altın devre yolları belirir.",
        ],
        [
            "Act 1 (Solo Plunge): With systems failing, Ali pilots the escape pod straight across the event horizon.",
            "Act 2 (Matter Dissolves): Gravity drops to zero as the hull walls peel away into glowing geometric wireframes.",
            "Act 3 (The Raffle Secret): Elena and the Captain's voices glitch into echoes; coordinate grids replace constellations.",
            "Act 4 (Cliffhanger): The black singularity parts open, revealing glowing microscopic circuit pathways beyond.",
        ],
    ),
    _ep(
        8,
        "Asıl Ali (Final)",
        "The Real Ali (Finale)",
        ["silicon_core", "silicon_core", "ali_workshop", "silicon_core"],
        "creator_confrontation",
        10,
        [
            "Perde 1 (Silikon Çekirdek): Ali dev bir işlemci mimarisinin ışık yolları arasında yürümektedir. Tüm uzay yolculuğu, NASA ve yıldızlar bir bellek alanının parçalarıdır.",
            "Perde 2 (Pencerenin Ötesi): Dev bir şeffaf camın ardından dış dünyayı görür: Antalya'daki kendi çalışma odasında, MacBook Pro (M4) ekranının başında oturan gerçek Ali Enes'i izlemektedir!",
            "Perde 3 (STH Toteminin Sırrı): Cebindeki kırmızı Hot Wheels STH arabasını çevirir; tabanında üretim seri numarası yerine kendi simülasyon kimliği ve 'Kopya-1 / Çekiliş Yönetmeni: Asıl Ali' yazısını okur.",
            "Perde 4 (Büyük Final Monoloğu): Çekilişin kendisini bu maceraya çıkarmak için asıl Ali tarafından yazıldığını ve kendisinin bir bilgisayarın içinde yaşayan dijital kopya olduğunu ilk kez tam anlamıyla kavrar; dışarıdaki kendine unutulmaz bir final mesajı bırakır.",
        ],
        [
            "Act 1 (Inside the Core): Ali walks along glowing traces of an enormous processor die.",
            "Act 2 (Beyond the Glass): Through an immense viewport above the circuit plane, he sees Antalya—and the flesh-and-blood Ali Enes sitting at a MacBook Pro (M4).",
            "Act 3 (The STH Stamp): Flipping his red Hot Wheels STH over, he reads his own simulation ID and sees that the raffle itself was rigged by the real Ali to give his digital mind an adventure.",
            "Act 4 (Final Awakening): Accepting for the first time that he is a conscious digital copy living inside silicon, Ali delivers a deeply human closing message to the real Ali watching from outside.",
        ],
        is_finale=True,
    ),
]

SERIES_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "klon_aklin_uyanisi_tr": {
        "template_id": "klon_aklin_uyanisi_tr",
        "title": "Klon Aklın Uyanışı (Sezon 1 · 8 Bölüm)",
        "series_name": "Klon Aklın Uyanışı",
        "language": "tr",
        "default_channel_id": "ali_enes",
        "persona_name": "Ali Enes",
        "persona_bio": _PERSONA_BIO_TR,
        "town_name": "Antalya",
        "episode_count": 8,
        "episodes": OPTION_C_EPISODES,
        "intro_config": ISOLATED_INTRO_CONFIGS["tr"],
    },
    "klon_aklin_uyanisi_en": {
        "template_id": "klon_aklin_uyanisi_en",
        "title": "Awakening of the Clone Mind (Season 1 · 8 Episodes)",
        "series_name": "Awakening of the Clone Mind",
        "language": "en",
        "default_channel_id": "the_simulated_mind",
        "persona_name": "Ali Enes",
        "persona_bio": _PERSONA_BIO_EN,
        "town_name": "Antalya",
        "episode_count": 8,
        "episodes": OPTION_C_EPISODES,
        "intro_config": ISOLATED_INTRO_CONFIGS["en"],
    },
}


def list_series_templates() -> List[Dict[str, Any]]:
    out = []
    for tpl in SERIES_TEMPLATES.values():
        out.append({
            "template_id": tpl["template_id"],
            "title": tpl["title"],
            "series_name": tpl["series_name"],
            "language": tpl["language"],
            "default_channel_id": tpl["default_channel_id"],
            "episode_count": tpl["episode_count"],
            "episodes": [
                {
                    "episode_number": ep["episode_number"],
                    "title": ep["title_tr"] if tpl["language"] == "tr" else ep["title_en"],
                    "environments": ep["environments"],
                }
                for ep in tpl["episodes"]
            ],
        })
    return out


def create_series_from_template(
    template_id: str = "klon_aklin_uyanisi_tr",
    channel_id: str = "",
    llm_provider: str = "lmstudio",
    model_name: str = "google/gemma-4-12b",
    db_path: Path = DEFAULT_DB_PATH,
) -> Dict[str, Any]:
    tpl = SERIES_TEMPLATES.get(template_id)
    if not tpl:
        raise ValueError(f"Bilinmeyen dizi şablonu: {template_id}")
    return create_simulation(
        name=tpl["series_name"],
        persona_name=tpl["persona_name"],
        persona_bio=tpl["persona_bio"],
        town_name=tpl["town_name"],
        language=tpl["language"],
        llm_provider=llm_provider,
        model_name=model_name,
        voice_clone_id=SERIES_DEFAULT_CAST["ali"],
        channel_id=channel_id.strip() or tpl["default_channel_id"],
        series_template=tpl["template_id"],
        intro_config=tpl["intro_config"],
        db_path=db_path,
    )


_LEAK_GUARD_TERMS = (
    "simülasyon",
    "simulation",
    "yapay zeka",
    "klonum",
    "macbook",
    "gerçek değilim",
    "not real",
    "silikon çip",
    "silicon chip",
)


def _sanitize_dialogue_text(text: str) -> str:
    """Parantez içi sahne direktiflerini, bozuk LLM tokenlarını ve fazla boşlukları temizler."""
    s = str(text or "")
    # Parantez içi görüntü/ses direktiflerini kaldır: (Nefesini tutarak), (Görüntü dışı / Arşiv kaydı) vb.
    s = re.sub(r"\([^)]{2,90}\)", " ", s)
    # Bozuk LLM artefaktlarını temizle (örn. g-image/g-ürültü, **vurgular**)
    s = re.sub(r"\bg-[a-zA-ZçğıöşüÇĞİÖŞÜ0-9/_-]+", " ", s)
    s = s.replace("**", "").replace("__", "").replace("`", "")
    # Başındaki/sonundaki fazla tırnak ve tireleri ayıkla
    s = re.sub(r"^\s*[-—:\"]+\s*", "", s)
    s = re.sub(r"\s*[\"']+\s*$", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _parse_multi_speaker_world_lines(raw_text: str, env: str) -> List[Dict[str, Any]]:
    """
    Dünya/Yönetmen turundaki [ELENA: ...], [KAPTAN: ...], [ANLATICI: ...] etiketlerini
    birebir koruyarak çok karakterli seslendirme bloklarına ayırır.
    """
    entries: List[Dict[str, Any]] = []
    speaker_map = {
        "ELENA": ("elena", "Dr. Elena Vance"),
        "DR. ELENA": ("elena", "Dr. Elena Vance"),
        "KAPTAN": ("kaptan", "Kaptan"),
        "CAPTAIN": ("kaptan", "Captain"),
        "ANLATICI": ("narrator", "Gözlemci"),
        "NARRATOR": ("narrator", "Observer"),
        "WORLD": ("narrator", "Observer"),
    }
    pattern = re.compile(
        r"\[(ELENA|DR\.\s*ELENA|KAPTAN|CAPTAIN|ANLATICI|NARRATOR|WORLD)\s*:\s*([^\]]+)\]",
        re.IGNORECASE,
    )
    matches = list(pattern.finditer(raw_text))
    if not matches:
        clean = _sanitize_dialogue_text(raw_text)
        if clean:
            entries.append({
                "role": "world",
                "speaker": "narrator",
                "speakerLabel": "GÖZLEM",
                "environment": env,
                "raw": raw_text.strip(),
                "thought": "",
                "speech": clean,
            })
        return entries

    for m in matches:
        tag = m.group(1).strip().upper()
        txt = _sanitize_dialogue_text(m.group(2))
        if not txt:
            continue
        sp_key, sp_label = speaker_map.get(tag, ("narrator", tag.title()))
        entries.append({
            "role": "world",
            "speaker": sp_key,
            "speakerLabel": sp_label,
            "environment": env,
            "raw": f"[{tag}: {txt}]",
            "thought": "",
            "speech": txt,
        })
    return entries


def advance_series_episode(
    sim_id: str,
    episode_number: Optional[int] = None,
    exchanges_per_act: int = 2,
    db_path: Path = DEFAULT_DB_PATH,
    chat_fn=None,
) -> Dict[str, Any]:
    """
    Seçili dizi şablonundaki sıradaki (~4 dakikalık, 4 perdelik) bölümü Zero-Leak
    kurallarıyla yerel LLM (LM Studio Gemma-4-12B veya Ollama) üzerinden oynatır.
    """
    sim = get_simulation(sim_id, db_path=db_path)
    if not sim:
        raise ValueError(f"Simülasyon bulunamadı: {sim_id}")

    tpl_id = str(sim.get("series_template") or "").strip() or (
        "klon_aklin_uyanisi_en" if sim.get("language") == "en" else "klon_aklin_uyanisi_tr"
    )
    tpl = SERIES_TEMPLATES.get(tpl_id) or SERIES_TEMPLATES["klon_aklin_uyanisi_tr"]
    lang = sim.get("language", tpl["language"])
    provider = str(sim.get("llm_provider") or "lmstudio").strip().lower()
    model = sim.get("model_name") or ("google/gemma-4-12b" if provider == "lmstudio" else "gpt-oss:20b")

    if chat_fn is None:
        def _default_chat(model: str, messages: List[Dict[str, str]], temperature: float = 0.85, timeout: int = 240) -> str:
            return local_llm_chat(model=model, messages=messages, provider=provider, temperature=temperature, timeout=timeout)
        chat_fn = _default_chat

    ep_num = int(episode_number or (int(sim.get("current_day") or 0) + 1))
    ep_blueprint = next(
        (e for e in tpl["episodes"] if e["episode_number"] == ep_num),
        tpl["episodes"][min(len(tpl["episodes"]) - 1, max(0, ep_num - 1))],
    )

    ep_title = ep_blueprint["title_tr"] if lang == "tr" else ep_blueprint["title_en"]
    acts = ep_blueprint["acts_tr"] if lang == "tr" else ep_blueprint["acts_en"]
    envs = ep_blueprint["environments"]
    is_finale = bool(ep_blueprint.get("is_finale"))
    suspicion_before = int(sim.get("suspicion_score") or 0)
    memory_block = _build_memory_context(sim.get("days") or [], lang)

    if lang == "tr":
        leak_guard = (
            "TEMEL KURAL: Sen etten kemikten gerçek bir insansın ve tamamen gerçek dünyada fiziksel olarak yaşıyorsun. "
            "Karşılaştığın her tuhaflığı gerçek dünyadaki teknik bir cihaz arızası, radar hatası, akustik yansıma veya uykusuzluk olarak yorumla."
            if not is_finale
            else "BÖLÜM FİNALİ KURALI: İlk perdelerde tamamen gerçek uzay görevinde kal; yalnızca son perdede fiziksel pencerenin ötesini ve STH arabasının altındaki yazıyı görünce gerçeği yeni fark et."
        )
        subject_system = (
            f"Senin adın {sim['persona_name']}.\n"
            f"Özgeçmişin: {sim['persona_bio']}\n"
            f"{leak_guard}\n\n"
            f"Geçmiş Bölümlerden Hafızan:\n{memory_block}\n\n"
            "YANIT FORMATIN (Her perdede akıcı, 35–55 kelimelik samimi sahne tepkisi yaz; parantez içi sahne direktifi YAZMA):\n"
            "[İÇ SES: <Kimsenin duymadığı 1-2 cümlelik iç düşüncen>]\n"
            "[KONUŞMA: <Sesli söylediğin 1-2 cümlelik diyalog>]"
        )
        world_system = (
            f"Sen '{tpl['series_name']}' dizisinin {ep_num}. Bölüm Yönetmenisin (Bölüm Adı: {ep_title}).\n"
            "Görevin 4 perdeden oluşan ~4 dakikalık sinematik bölüm olaylarını aktarmak.\n"
            "ÖNEMLİ KURAL: Bölüm 1–7 boyunca hikâyeyi %100 gerçek bir NASA uzay görevi ve fiziksel olaylar olarak anlat; sırrı asla açık etme, tuhaflıkları teknik/kozmetik gizem olarak bırak.\n"
            "Her turda parantezsiz, doğrudan seslendirilecek 35–55 kelimelik net cümleler kur:\n"
            "[ANLATICI: <Ortam ve fiziksel aksiyon>]\n"
            "[ELENA: <Dr. Elena Vance repliği — yalnızca sahnede varsa>]\n"
            "[KAPTAN: <Kaptan repliği — yalnızca sahnede varsa>]"
        )
    else:
        leak_guard = (
            "CORE RULE: You are an ordinary flesh-and-blood human living in the physical world. "
            "Interpret every anomaly strictly as a hardware glitch, optical glare, or sensor malfunction."
            if not is_finale
            else "FINALE RULE: Stay immersed in the space mission until the final act physically reveals the M4 desk and the ID stamped beneath your STH toy car."
        )
        subject_system = (
            f"Your name is {sim['persona_name']}.\nBio: {sim['persona_bio']}\n{leak_guard}\n\n"
            f"Memories:\n{memory_block}\n\n"
            "FORMAT (35-55 vivid spoken words, NO stage directions in parentheses):\n[THOUGHT: <1-2 private sentences>]\n[SPEECH: <1-2 spoken lines>]"
        )
        world_system = (
            f"You are the Episode {ep_num} World Director for '{tpl['series_name']}' ({ep_title}).\n"
            "Keep Episodes 1-7 grounded as an authentic deep-space expedition without spoiling the deeper twist.\n"
            "Write 35-55 crisp voiceover words (NO parentheses) using tags:\n[NARRATOR: ...]\n[ELENA: ...]\n[CAPTAIN: ...]"
        )

    world_history: List[Dict[str, str]] = [{"role": "system", "content": world_system}]
    subject_history: List[Dict[str, str]] = [{"role": "system", "content": subject_system}]
    transcript: List[Dict[str, Any]] = []

    per_act = max(1, min(3, int(exchanges_per_act or 2)))
    for act_idx, act_prompt in enumerate(acts, start=1):
        env = envs[min(len(envs) - 1, act_idx - 1)]
        for sub_idx in range(1, per_act + 1):
            print(f"[SERIES] {lang.upper()} Ep {ep_num} · Perde {act_idx}/4 · Tur {sub_idx}/{per_act} ({model})...", flush=True)
            if sub_idx == 1:
                world_cue = (
                    f"Bölüm {ep_num} · Perde {act_idx}/4 (Açılış):\n{act_prompt}"
                    if lang == "tr"
                    else f"Episode {ep_num} · Act {act_idx}/4 (Opening):\n{act_prompt}"
                )
            else:
                world_cue = (
                    f"Bölüm {ep_num} · Perde {act_idx}/4 (Devam & Tırmanış): Ali'nin son tepkisine göre bu perdedeki diyaloğu ve gerilimi bir adım ileri taşı."
                    if lang == "tr"
                    else f"Episode {ep_num} · Act {act_idx}/4 (Escalation): React to Ali's response and deepen the tension in this scene."
                )
            world_history.append({"role": "user", "content": world_cue})
            world_text = chat_fn(model=model, messages=world_history, temperature=0.8)
            world_history.append({"role": "assistant", "content": world_text})

            parsed_world_entries = _parse_multi_speaker_world_lines(world_text, env)
            for p_idx, entry in enumerate(parsed_world_entries):
                entry["turn"] = act_idx
                entry["subturn"] = (sub_idx - 1) * 10 + p_idx + 1
                transcript.append(entry)

            subject_history.append({"role": "user", "content": world_text})
            subj_raw = chat_fn(model=model, messages=subject_history, temperature=0.88)
            if not is_finale and any(term in subj_raw.lower() for term in _LEAK_GUARD_TERMS):
                retry_note = (
                    "Bu yanıtındaki mecazı tamamen fiziksel dünyaya çevir; yalnızca doğa olayı, optik kırılma veya donanım sensörü perspektifinden yeniden yaz."
                    if lang == "tr"
                    else "Rewrite that reaction grounded strictly in physical ocean optics, physics, or ordinary sensor electronics."
                )
                subject_history.append({"role": "assistant", "content": subj_raw})
                subject_history.append({"role": "user", "content": retry_note})
                subj_raw = chat_fn(model=model, messages=subject_history, temperature=0.75)
            subject_history.append({"role": "assistant", "content": subj_raw})
            parsed_sub = _parse_subject_response(subj_raw)
            parsed_sub["thought"] = _sanitize_dialogue_text(parsed_sub.get("thought", ""))
            parsed_sub["speech"] = _sanitize_dialogue_text(parsed_sub.get("speech", ""))

            transcript.append({
                "turn": act_idx,
                "subturn": sub_idx,
                "role": "subject",
                "speaker": "ali",
                "speakerLabel": "Ali Enes",
                "environment": env,
                "raw": parsed_sub["raw"],
                "thought": parsed_sub["thought"],
                "speech": parsed_sub["speech"],
            })
            world_history.append({"role": "user", "content": f"Ali Enes: {parsed_sub['raw']}"})

    outcome = _evaluate_day_outcome(
        model=model,
        sim=sim,
        day_number=ep_num,
        transcript=transcript,
        anomaly_hint=int(ep_blueprint["suspicion_hint"]),
        chat_fn=chat_fn,
    )
    if is_finale:
        outcome["suspicion_after"] = 100

    day_id = f"ep_{uuid.uuid4().hex[:10]}"
    now = datetime.now().isoformat(timespec="seconds")
    with _connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO days
            (id, sim_id, day_number, anomaly_id, anomaly_title, anomaly_prompt, suspicion_before, suspicion_after, memory_summary, verbatim_transcript_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                day_id,
                sim_id,
                ep_num,
                ep_blueprint["anomaly_id"],
                f"Bölüm {ep_num}: {ep_title}" if lang == "tr" else f"Episode {ep_num}: {ep_title}",
                " | ".join(acts),
                suspicion_before,
                outcome["suspicion_after"],
                outcome["memory_summary"],
                json.dumps(transcript, ensure_ascii=False),
                now,
            ),
        )
        conn.execute(
            "UPDATE simulations SET current_day = MAX(current_day, ?), suspicion_score = ?, updated_at = ? WHERE id = ?",
            (ep_num, outcome["suspicion_after"], now, sim_id),
        )
        conn.commit()

    return {
        "id": day_id,
        "sim_id": sim_id,
        "day_number": ep_num,
        "episode_number": ep_num,
        "episode_title": ep_title,
        "anomaly_id": ep_blueprint["anomaly_id"],
        "anomaly_title": f"Bölüm {ep_num}: {ep_title}" if lang == "tr" else f"Episode {ep_num}: {ep_title}",
        "suspicion_before": suspicion_before,
        "suspicion_after": outcome["suspicion_after"],
        "memory_summary": outcome["memory_summary"],
        "transcript": transcript,
        "created_at": now,
    }

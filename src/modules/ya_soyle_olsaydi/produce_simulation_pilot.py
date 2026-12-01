"""
produce_simulation_pilot.py
===========================
End-to-End Autonomous Video Producer for "Ya Şöyle Olsaydı?".
Topic: "Eğer Tüm Evren Bir Simülasyonsa, Tanrının Bilgisayarı Kaç RTX Ekran Kartı Gerektirir?"
Produces:
1. 9 Bespoke scenes with dynamic thematic backgrounds & ARDY 3D characters.
2. Authentic Turkish Edge-TTS narration.
3. Broadcast-grade 1080p final assembled video.
"""

import os
import sys
import json
import asyncio
import subprocess
from pathlib import Path
from typing import Dict, Any, List

# Add parent project root to path
PROJECT_ROOT = Path("/Users/alienes/yt-oto-video/files")
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

import edge_tts
from src.modules.ya_soyle_olsaydi.dynamic_scene_synthesizer import DynamicSceneSynthesizer

OUTPUT_DIR = PROJECT_ROOT / "output" / "ya_soyle_olsaydi" / "pilot_evren_simulasyon"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# 9 Scenically Varied, Thematic Educational Satire Scenes
SCENES: List[Dict[str, Any]] = [
    {
        "scene_index": 0,
        "chapter_title": "Giriş: Matristeki Piksel",
        "visual_theme": "cosmic_void",
        "character": "filozof_ahmet",
        "motion": "philosopher_thinker",
        "emotion": "existential_dread",
        "narration": "Şu an bu videoyu izlerken gözünüze çarpan ışık fotonları, aslında devasa bir kuantum GPU'sunun render ettiği piksellerden ibaret olabilir. Peki evren bir bilgisayar oyunuysa, bu sistemi çalıştıran ana kartın özellikleri neye benziyor?",
        "character_dialogue": "Gözünü kırpma... Render gecikmesine yakalanabilirsin.",
        "infographic": {
            "title": "GÖZLEMLENEBİLİR EVREN BOYUTU",
            "primary_metric": "93 Milyar Işık Yılı Çap",
            "secondary_metric": "Tahmini Piksel Sayısı: 10^185 Voksel"
        }
    },
    {
        "scene_index": 1,
        "chapter_title": "Kuantum Hesaplama: Atom Sayımı",
        "visual_theme": "quantum_blackboard",
        "character": "dr_copman",
        "motion": "scientist_eureka",
        "emotion": "excited",
        "narration": "Gözlemlenebilir evrende yaklaşık 10 üzeri 80 adet atom bulunuyor. Her atomun kuantum durumunu Planck zamanı ölçeğinde yani saniyede 10 üzeri 43 kez hesaplamanız gerekir. Bu da saniyede 10 üzeri 123 işlem anlamına gelir.",
        "character_dialogue": "Tüm atomları simüle etmek için 10^123 FLOP gerekiyor!",
        "infographic": {
            "title": "ATOMİK İŞLEMCİ YÜKÜ",
            "primary_metric": "10^123 YottaFLOPs / sn",
            "secondary_metric": "Referans: Dünya Süperbilgisayarları: 10^18 FLOP"
        }
    },
    {
        "scene_index": 2,
        "chapter_title": "Mühendislik Kabusu: Enerji & Donanım",
        "visual_theme": "supercomputer_datacenter",
        "character": "muhendis_hasan",
        "motion": "engineer_computing",
        "emotion": "calculating",
        "narration": "Saniyede 10 üzeri 123 işlem yapacak bir bilgisayar, bilinen tüm galaksilerin yaydığı toplam enerjinin 4.8 trilyon katını tüketir. Bu sistemi soğutmak için evrendeki tüm yıldızların etrafına Dyson Küresi inşa etseniz dahi ana kart aşırı ısınmadan erir.",
        "character_dialogue": "Hocam bu kasayı soğutmaya evrenin tüm enerjisi yetmiyor!",
        "infographic": {
            "title": "DONANIM GÜÇ İHTİYACI",
            "primary_metric": "4.8 Trilyon Galaksi Enerjisi",
            "secondary_metric": "Gerekli Soğutma: -273.15°C Sıvı Helyum"
        }
    },
    {
        "scene_index": 3,
        "chapter_title": "Kuantum Fiziği: Render Optimizasyonu",
        "visual_theme": "quantum_blackboard",
        "character": "dr_copman",
        "motion": "scientist_eureka",
        "emotion": "excited",
        "narration": "İşte tam burada fizikçilerin kafasını karıştıran muazzam bir hile devreye giriyor: Kuantum süperpozisyonu. Çift yarık deneyinde atomlar, kimse bakmadığı sürece dalga gibi davranır. Yani sistem işlemci tasarrufu yapmak için sadece baktığınız yeri render ediyor!",
        "character_dialogue": "Bakmadığın an dalga fonksiyonuna geçiyor, GPU dinleniyor!",
        "infographic": {
            "title": "RENDER OPTİMİZASYON PROTOKOLÜ",
            "primary_metric": "Gözlem Yoksa = Düşük LOD",
            "secondary_metric": "Tasarruf Oranı: %99.999999 İşlemci Kazancı"
        }
    },
    {
        "scene_index": 4,
        "chapter_title": "Işık Hızı: Evrenin FPS Sınırı",
        "visual_theme": "cosmic_void",
        "character": "filozof_ahmet",
        "motion": "philosopher_thinker",
        "emotion": "existential_dread",
        "narration": "Işık hızı saniyede yaklaşık 300 bin kilometre ile neden sınırlıdır? Çünkü evrenin ana kartının saat frekansı bu kadarına izin veriyor. Bir foton bir Planck uzunluğundan diğerine ancak bir saat döngüsünde geçebiliyor. Yani ışık hızı, evrenin ekran tazeleme hızıdır.",
        "character_dialogue": "Işık hızı aslında evrenin FPS sınırıdır.",
        "infographic": {
            "title": "SİSTEM SAAT FREKANSI (CLOCK RATE)",
            "primary_metric": "Max Hız: 299,792 km/sn",
            "secondary_metric": "Donanım Limiti: 1 Planck Zamanı / Çevrim"
        }
    },
    {
        "scene_index": 5,
        "chapter_title": "Sistem Çöküşü: RAM Taşması",
        "visual_theme": "blue_screen_crash",
        "character": "filozof_ahmet",
        "motion": "facepalm_disbelief",
        "emotion": "panic",
        "narration": "Eğer dünyadaki 8 milyar insan aynı anda kuantum bilgisayarlar çalıştırıp karadelik simülasyonları yaparsa, simülasyon sunucusunun belleği tükenir. Fizik kuralları askıya alınır ve gerçeklik mavi ekran verir.",
        "character_dialogue": "Mavi ekran verdik... Demek ki hiçbirimiz gerçek değiliz.",
        "infographic": {
            "title": "KRİTİK SİSTEM HATASI",
            "primary_metric": "0xUNIVERSE_RAM_OVERFLOW",
            "secondary_metric": "Bellek Sızıntısı: 8 Milyar Bilinç Çöküşü"
        }
    },
    {
        "scene_index": 6,
        "chapter_title": "Canlı Yayın: Bilim Dünyası Şokta",
        "visual_theme": "news_room",
        "character": "muhendis_hasan",
        "motion": "bureaucrat_panic",
        "emotion": "panic",
        "narration": "Son Dakika haberi: CERN laboratuvarındaki parçacık hızlandırıcıda beklenmedik bir piksel kayması tespit edildi. Bilim insanları sistem yöneticisinin sunucuya format atmasından endişe ediyor.",
        "character_dialogue": "Son dakika! Sunucuya reset atarlarsa hepimiz siliniriz!",
        "infographic": {
            "title": "CERN TELEMETRİ ALARMI",
            "primary_metric": "Piksel Kayması: 0.0004 Angstrom",
            "secondary_metric": "Durum: Sunucu Format Tehdidi"
        }
    },
    {
        "scene_index": 7,
        "chapter_title": "Evrensel Mahkeme: İnsanlık vs Admin",
        "visual_theme": "courtroom",
        "character": "muhendis_hasan",
        "motion": "war_room_slam",
        "emotion": "angry",
        "narration": "İnsanlık simülasyon yöneticisine karşı dava açtı. İddianamede yetersiz kare hızı, haksız fizik kuralları ve pazartesi sabahlarının gereksiz yere uzun tutulması suçlamaları yer alıyor.",
        "character_dialogue": "Pazartesi günlerini kim kodladıysa derhal hesap versin!",
        "infographic": {
            "title": "DAVA DOSYASI: İNSANLIK vs ADMİN",
            "primary_metric": "Suçlama: Yetersiz FPS & Pazartesi Sendromu",
            "secondary_metric": "Talep: Sınırsız RAM & Yaşlanma Patch'i"
        }
    },
    {
        "scene_index": 8,
        "chapter_title": "Kapanış & Nihai Soru: Matrix İçi Matrix",
        "visual_theme": "simulation_matrix",
        "character": "dr_copman",
        "motion": "scientist_eureka",
        "emotion": "excited",
        "narration": "Fakat en rahatsız edici olasılık şu: Ya bizi çalıştıran o devasa kuantum bilgisayar da daha üst bir medeniyetin lise öğrencisi tarafından ödev olarak çalıştırılıyorsa? Peki ya şöyle olsaydı... Yeni simülasyonlarda görüşmek üzere.",
        "character_dialogue": "Ya bu ödevi yapan çocuk bilgisayarı kapatırsa?!",
        "infographic": {
            "title": "REKÜRSİF SİMÜLASYON SEVİYESİ",
            "primary_metric": "Katman N+1: Lise Fen Projesi",
            "secondary_metric": "Kanal: Ya Şöyle Olsaydı?"
        }
    }
]


async def synthesize_audio_for_scene(text: str, output_path: Path, voice: str = "tr-TR-AhmetNeural"):
    """Synthesizes high-fidelity Turkish narration using Edge-TTS."""
    comm = edge_tts.Communicate(text, voice, rate="+8%", pitch="+0Hz")
    await comm.save(str(output_path))


async def main():
    print(f"🎬 [YA ŞÖYLE OLSAYDI] Pilot video üretimi başlatıldı...")
    print(f"📂 Çıktı Dizini: {OUTPUT_DIR}")

    synthesizer = DynamicSceneSynthesizer(width=1920, height=1080, fps=25)
    rendered_clips = []

    for sc in SCENES:
        idx = sc["scene_index"]
        title = sc["chapter_title"]
        print(f"\n🎙️ [Sahne {idx+1}/{len(SCENES)}] '{title}' işleniyor...")

        # 1. Ses sentezleme
        audio_file = OUTPUT_DIR / f"scene_{idx:02d}_audio.mp3"
        await synthesize_audio_for_scene(sc["narration"], audio_file)

        # 2. Süre tespiti
        ff_probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(audio_file)],
            capture_output=True, text=True, check=True
        )
        dur = float(ff_probe.stdout.strip()) + 0.4  # Küçük nefes payı
        print(f"   ⏱️ Ses Süresi: {dur:.2f}s | Tema: {sc['visual_theme']} | Karakter: {sc['character']}")

        # 3. Görsel sahne renderı
        clip_file = OUTPUT_DIR / f"clip_{idx:02d}.mp4"
        synthesizer.render_scene(
            output_path=str(clip_file),
            scene_data=sc,
            duration_sec=dur,
            audio_path=str(audio_file)
        )
        print(f"   ✨ Render tamamlandı: {clip_file.name} ({clip_file.stat().st_size / (1024*1024):.2f} MB)")
        rendered_clips.append(clip_file)

    # 4. Final Video Birleştirme (Concat)
    print(f"\n🎞️ Tüm sahneler birleştiriliyor (Concat)...")
    concat_list_file = OUTPUT_DIR / "concat_list.txt"
    with open(concat_list_file, "w", encoding="utf-8") as f:
        for c in rendered_clips:
            f.write(f"file '{c.resolve()}'\n")

    final_video = OUTPUT_DIR / "final_video.mp4"
    concat_cmd = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0",
        "-i", str(concat_list_file),
        "-c", "copy",
        str(final_video)
    ]
    subprocess.run(concat_cmd, check=True)
    print(f"🎉 [BAŞARILI] Ya Şöyle Olsaydı Pilot Videosu Üretildi!")
    print(f"🎥 Final Video: {final_video} ({final_video.stat().st_size / (1024*1024):.2f} MB)")

    # 5. Metadata & YouTube Bölümleri
    chapters_file = OUTPUT_DIR / "youtube_chapters.txt"
    curr_time = 0.0
    with open(chapters_file, "w", encoding="utf-8") as f:
        for sc in SCENES:
            idx = sc["scene_index"]
            c_audio = OUTPUT_DIR / f"scene_{idx:02d}_audio.mp3"
            ff_p = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(c_audio)], capture_output=True, text=True)
            dur = float(ff_p.stdout.strip()) + 0.4
            mins = int(curr_time // 60)
            secs = int(curr_time % 60)
            f.write(f"{mins:02d}:{secs:02d} - {sc['chapter_title']}\n")
            curr_time += dur

    print(f"📝 YouTube Bölüm Zaman Kodları: {chapters_file}")


if __name__ == "__main__":
    asyncio.run(main())

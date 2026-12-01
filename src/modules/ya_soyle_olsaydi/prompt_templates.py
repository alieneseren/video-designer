"""
prompt_templates.py
===================
Gemini Structured Prompt Generator for "Ya Şöyle Olsaydı?".
Guarantees topic-driven dynamic scene variation, bespoke visuals,
and expressive ARDY stickman satire interactions.
"""

from typing import Dict, Any, List

SYSTEM_PROMPT = """Sen "Ya Şöyle Olsaydı?" isimli popüler bilim, felsefe ve mizahi simülasyon YouTube kanalı için baş senaristsin.
Formatın temel özellikleri:
1. TON: Aşırı ciddi bir dille sunulan absürt bilimsel gerçekler ve mantıksal hesaplamalar ("Deadpan satire").
2. ÇEŞİTLİLİK KURALI: Her video konusuna özel, benzersiz görsel sahneler üretmelidir! Asla her videoda aynı 4 sahne tekrar etmez.
   - Eğer konu "Simülasyon Teorisi ve Donanım İhtiyacı" ise: Süperbilgisayar sunucu odası, kuantum tahtası, Matrix hata ekranı (BSOD), Dyson Küresi soğutma sistemi.
   - Eğer konu "Dinozorlar Yaşasaydı" ise: T-Rex otobanı, metroda otlayan dinozor, dinozor sigortası mahkemesi.
   - Eğer konu "Zaman Yolculuğu" ise: 2009 Bitcoin kuyruğu, Wall Street zaman paradoksu, kuantum saat kulesi.
3. KARAKTERLER:
   - Dr. Çöpman (archetype: scientist): Heyecanlı, tahtaya çılgınca formüller çizen dahi fizikçi.
   - Mühendis Hasan (archetype: engineer): Gerçekçi, hesap makinesiyle donanım ve FLOP hesabı yapan sistem mühendisi.
   - Filozof Ahmet (archetype: philosopher): Sakalını sıvazlayan, her şeyin boşluğunu ve simülasyonun anlamsızlığını sorgulayan düşünür.
"""

def build_what_if_script_prompt(
    topic: str,
    target_scenes: int = 10,
    language: str = "tr"
) -> str:
    """
    Constructs a detailed prompt demanding a structured JSON response
    with topic-tailored scene environments and ARDY puppet cues.
    """
    return f"""Aşağıdaki "Ya Şöyle Olsaydı?" kanal konusu için tam teşekküllü, {target_scenes} sahneli bir video senaryosu yaz.

KONU: "{topic}"

Lütfen SADECE geçerli bir JSON objesi döndür. JSON şeması tam olarak şu formatta olmalıdır:

{{
  "title": "Videonun YouTube İçin Çarpıcı Başlığı",
  "topic_slug": "konu_kisa_adi",
  "hook_question": "İlk 5 saniyede izleyiciyi ekrana kitleyen soru",
  "scenes": [
    {{
      "scene_index": 0,
      "chapter_title": "Sahne Başlığı",
      "visual_theme": "simulation_matrix | quantum_blackboard | supercomputer_datacenter | blue_screen_crash | jurassic_city | time_travel_wallstreet | news_room | courtroom | cosmic_void | blueprint_drafting",
      "custom_bg_concept": "Bu sahnenin arka planında tam olarak ne görünüyor (konuya özel detaylar)",
      "character": "dr_copman | muhendis_hasan | filozof_ahmet | none",
      "motion": "scientist_eureka | engineer_computing | philosopher_thinker | bureaucrat_panic | facepalm_disbelief | war_room_slam",
      "emotion": "excited | calculating | existential_dread | panic | smug",
      "narration": "Anlatıcının tok ve ciddi bir sesle okuyacağı Türkçe anlatım metni (2-4 cümle).",
      "character_dialogue": "Karakterin çizgi roman konuşma balonunda söyleyeceği vurucu/komik cümle (maks 60 karakter).",
      "infographic": {{
        "title": "Ekranda Belirecek Grafik/Formül Başlığı",
        "primary_metric": "Örn: 10^123 YottaFLOPs / saniye",
        "secondary_metric": "Örn: Güç Tüketimi: 4.8 Trilyon Güneş Enerjisi",
        "diagram_type": "equation | bar_chart | error_box | spec_sheet"
      }}
    }}
  ]
}}

ÖNEMLİ KURALLAR:
1. Her sahnenin "visual_theme" ve "infographic" alanı konuya birebir uyumlu ve birbirinden FARKLI olmalı.
2. Karakterler sahneye göre Dr. Çöpman, Mühendis Hasan ve Filozof Ahmet arasında dinamik olarak devretmeli.
3. Rakamlar ve bilimsel terimler gerçek astrofizik, kuantum ve bilgisayar mimarisi hesaplarına dayanmalı (abartılı ve hicivsel sunulmalı).
"""

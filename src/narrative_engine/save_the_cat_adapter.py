"""
save_the_cat_adapter.py
=======================
Blake Snyder "Save the Cat!" (15 Beats) Narrative Architecture for YouTube Shorts / Reels.
Scales 15 canonical screenplay beats into 6 viral YouTube micro-phases across 15.0 - 60.0s timelines.
Provides speech rate budgeting, LLM prompt engineering, schema generation, and script validation routines.
"""

from __future__ import annotations
from enum import Enum
import math
from typing import Any, Dict, List, Optional, Tuple, Union
from pydantic import BaseModel, Field, field_validator


# ============================================================================
# 1. ENUMS
# ============================================================================

class SaveTheCatBeatType(str, Enum):
    """The 15 canonical screenplay beats defined by Blake Snyder."""
    OPENING_IMAGE = "opening_image"                    # Beat 1: %0 - %2.5
    THEME_STATED = "theme_stated"                      # Beat 2: %2.5 - %5.0
    SETUP = "setup"                                    # Beat 3: %5.0 - %10.0
    CATALYST = "catalyst"                              # Beat 4: %10.0 - %15.0
    DEBATE = "debate"                                  # Beat 5: %15.0 - %20.0
    BREAK_INTO_TWO = "break_into_two"                  # Beat 6: %20.0 - %25.0
    B_STORY = "b_story"                                # Beat 7: %25.0 - %30.0
    FUN_AND_GAMES = "fun_and_games"                    # Beat 8: %30.0 - %35.0
    MIDPOINT = "midpoint"                              # Beat 9: %35.0 - %60.0
    BAD_GUYS_CLOSE_IN = "bad_guys_close_in"            # Beat 10: %60.0 - %70.0
    ALL_IS_LOST = "all_is_lost"                        # Beat 11: %70.0 - %75.0
    DARK_NIGHT_OF_THE_SOUL = "dark_night_of_the_soul"  # Beat 12: %75.0 - %80.0
    BREAK_INTO_THREE = "break_into_three"              # Beat 13: %80.0 - %85.0
    FINALE = "finale"                                  # Beat 14: %85.0 - %95.0
    FINAL_IMAGE = "final_image"                        # Beat 15: %95.0 - %100.0


class ShortMicroPhase(str, Enum):
    """The 6 clustered micro-phases optimized for YouTube Shorts retention."""
    VISUAL_HOOK = "visual_hook"          # Phase 1: %0 - %5 (Beats 1, 2)
    CATALYST = "catalyst"                # Phase 2: %5 - %15 (Beats 3, 4)
    DEBATE_AND_FUN = "debate_and_fun"    # Phase 3: %15 - %35 (Beats 5, 6, 7, 8)
    MIDPOINT_TWIST = "midpoint_twist"    # Phase 4: %35 - %60 (Beat 9)
    CRISIS_PEAK = "crisis_peak"          # Phase 5: %60 - %80 (Beats 10, 11, 12)
    CATHARSIS = "catharsis"              # Phase 6: %80 - %100 (Beats 13, 14, 15)


# ============================================================================
# 2. PYDANTIC MODELS
# ============================================================================

class BeatTimingSpec(BaseModel):
    """Detailed mathematical timing and narrative specification for a single beat."""
    beat_id: int = Field(..., ge=1, le=15, description="1-based beat index (1 to 15)")
    beat_type: SaveTheCatBeatType = Field(..., description="Canonical beat identifier")
    beat_name_en: str = Field(..., description="English beat name")
    beat_name_tr: str = Field(..., description="Turkish beat name")
    micro_phase: ShortMicroPhase = Field(..., description="Associated 6-phase cluster")
    start_pct: float = Field(..., ge=0.0, le=100.0, description="Start percentage in timeline")
    end_pct: float = Field(..., ge=0.0, le=100.0, description="End percentage in timeline")
    start_sec: float = Field(..., ge=0.0, description="Calculated start time in seconds")
    end_sec: float = Field(..., ge=0.0, description="Calculated end time in seconds")
    duration_sec: float = Field(..., gt=0.0, description="Calculated duration in seconds")
    target_word_count: int = Field(..., ge=1, description="Target narration word count")
    recommended_emotion: str = Field(..., description="Recommended emotional delivery")
    dramatic_role_tr: str = Field(..., description="Turkish description of dramatic function")
    dramatic_role_en: str = Field(..., description="English description of dramatic function")


class MicroPhaseCluster(BaseModel):
    """High-level YouTube Shorts act grouping 15 beats into 6 production phases."""
    phase: ShortMicroPhase = Field(..., description="Cluster micro-phase enum")
    phase_index: int = Field(..., ge=1, le=6, description="Sequential phase index (1 to 6)")
    title_tr: str = Field(..., description="Turkish display title")
    title_en: str = Field(..., description="English display title")
    start_pct: float = Field(..., ge=0.0, le=100.0, description="Start percentage in timeline")
    end_pct: float = Field(..., ge=0.0, le=100.0, description="End percentage in timeline")
    start_sec: float = Field(..., ge=0.0, description="Start time in seconds")
    end_sec: float = Field(..., ge=0.0, description="End time in seconds")
    duration_sec: float = Field(..., gt=0.0, description="Duration in seconds")
    target_word_count: int = Field(..., ge=1, description="Word count budget for this phase")
    constituent_beats: List[int] = Field(..., description="List of beat_ids in this phase")
    core_prompt_directive: str = Field(..., description="Directive for LLM script prompt")
    recommended_emotion: str = Field(..., description="Primary emotional tone")


class ShortsSceneOutput(BaseModel):
    """Schema for individual scene in generated Shorts script."""
    scene_id: int = Field(..., ge=1, description="Sequential scene index")
    micro_phase: ShortMicroPhase = Field(..., description="Phase assigned to this scene")
    beat_types: List[SaveTheCatBeatType] = Field(default_factory=list, description="Beats covered")
    time_range: str = Field(..., description="Formatted timing e.g. '00:00 - 00:02.5'")
    narration: str = Field(..., description="Spoken narration text")
    image_prompt: str = Field(..., description="Visual scene prompt in English")
    emotion: str = Field(..., description="Emotional tone")
    word_count: Optional[int] = Field(default=None, description="Actual word count")


class ShortsScriptOutput(BaseModel):
    """Full structured output schema for Gemini JSON mode."""
    title: str = Field(..., description="Engaging hook title")
    description: str = Field(..., description="Video description")
    tags: List[str] = Field(default_factory=list, description="Tags")
    duration_sec: float = Field(..., ge=15.0, le=60.0, description="Total planned duration")
    language: str = Field(..., description="Language code")
    cliffhanger: bool = Field(default=False, description="Cliffhanger active")
    scenes: List[ShortsSceneOutput] = Field(..., description="List of script scenes")


# ============================================================================
# 3. ADAPTER ENGINE CLASS
# ============================================================================

class SaveTheCatAdapter:
    """
    Blake Snyder 'Save the Cat!' adapter for YouTube Shorts (15.0 - 60.0s).
    Scales 15 canonical screenplay beats into 6 viral YouTube micro-phases.
    """

    MIN_DURATION_SEC: float = 15.0
    MAX_DURATION_SEC: float = 60.0

    WORDS_PER_SEC: Dict[str, float] = {
        "tr": 2.8,
        "en": 3.2,
        "ja": 3.0,
        "ko": 3.0,
        "zh": 3.0,
        "default": 3.0,
    }

    CANONICAL_BEATS: List[Dict[str, Any]] = [
        {
            "beat_id": 1,
            "beat_type": SaveTheCatBeatType.OPENING_IMAGE,
            "beat_name_en": "Opening Image",
            "beat_name_tr": "Açılış Resmi",
            "micro_phase": ShortMicroPhase.VISUAL_HOOK,
            "start_pct": 0.0,
            "end_pct": 2.5,
            "recommended_emotion": "mysterious",
            "dramatic_role_tr": "Karakterin ve dünyanın ilk durumunu, kusurunu ve merak kancasını gösteren görsel fotoğraf.",
            "dramatic_role_en": "Visual hook displaying initial state, protagonist flaw, and curiosity gap.",
        },
        {
            "beat_id": 2,
            "beat_type": SaveTheCatBeatType.THEME_STATED,
            "beat_name_en": "Theme Stated",
            "beat_name_tr": "Tema İfadesi",
            "micro_phase": ShortMicroPhase.VISUAL_HOOK,
            "start_pct": 2.5,
            "end_pct": 5.0,
            "recommended_emotion": "intrigued",
            "dramatic_role_tr": "Hikayenin öğrenilmesi gereken ana dersi veya izleyiciye yöneltilen temel soru.",
            "dramatic_role_en": "Central thematic premise or philosophical question posed to the viewer.",
        },
        {
            "beat_id": 3,
            "beat_type": SaveTheCatBeatType.SETUP,
            "beat_name_en": "Set-Up",
            "beat_name_tr": "Kurulum",
            "micro_phase": ShortMicroPhase.CATALYST,
            "start_pct": 5.0,
            "end_pct": 10.0,
            "recommended_emotion": "neutral",
            "dramatic_role_tr": "Statükonun, karakter eksikliklerinin ve risklerin hızla izleyiciye aktarılması.",
            "dramatic_role_en": "Rapid establishment of status quo, character flaw, and stakes.",
        },
        {
            "beat_id": 4,
            "beat_type": SaveTheCatBeatType.CATALYST,
            "beat_name_en": "Catalyst",
            "beat_name_tr": "Katalizör",
            "micro_phase": ShortMicroPhase.CATALYST,
            "start_pct": 10.0,
            "end_pct": 15.0,
            "recommended_emotion": "shocked",
            "dramatic_role_tr": "Sıradan dünyayı yıkan, ana çatışmayı başlatan şoke edici olay veya bulgu.",
            "dramatic_role_en": "Inciting disruption or shocking discovery that shatters the ordinary world.",
        },
        {
            "beat_id": 5,
            "beat_type": SaveTheCatBeatType.DEBATE,
            "beat_name_en": "Debate",
            "beat_name_tr": "Tartışma",
            "micro_phase": ShortMicroPhase.DEBATE_AND_FUN,
            "start_pct": 15.0,
            "end_pct": 20.0,
            "recommended_emotion": "hesitant",
            "dramatic_role_tr": "Çağrıya direnç, risklerin tartılması, eyleme geçme tereddüdü ve korku.",
            "dramatic_role_en": "Hesitation, fear of consequences, or resistance to the call.",
        },
        {
            "beat_id": 6,
            "beat_type": SaveTheCatBeatType.BREAK_INTO_TWO,
            "beat_name_en": "Break into Two",
            "beat_name_tr": "2. Perdeye Geçiş",
            "micro_phase": ShortMicroPhase.DEBATE_AND_FUN,
            "start_pct": 20.0,
            "end_pct": 25.0,
            "recommended_emotion": "determined",
            "dramatic_role_tr": "Geri dönüşü olmayan aktif adımla yeni / bilinmeyen dünyaya (antitez) geçiş.",
            "dramatic_role_en": "Decisive commitment to enter the upside-down or unfamiliar reality.",
        },
        {
            "beat_id": 7,
            "beat_type": SaveTheCatBeatType.B_STORY,
            "beat_name_en": "B Story",
            "beat_name_tr": "B Hikayesi",
            "micro_phase": ShortMicroPhase.DEBATE_AND_FUN,
            "start_pct": 25.0,
            "end_pct": 30.0,
            "recommended_emotion": "thoughtful",
            "dramatic_role_tr": "Tematik derinliği taşıyan duygusal bağ, akıl hocası veya alt önerme boyutu.",
            "dramatic_role_en": "Introduction of emotional connection, mentor, or secondary theme.",
        },
        {
            "beat_id": 8,
            "beat_type": SaveTheCatBeatType.FUN_AND_GAMES,
            "beat_name_en": "Fun and Games",
            "beat_name_tr": "Eğlence ve Oyunlar",
            "micro_phase": ShortMicroPhase.DEBATE_AND_FUN,
            "start_pct": 30.0,
            "end_pct": 35.0,
            "recommended_emotion": "excited",
            "dramatic_role_tr": "Önermenin vaadinin gerçekleştirildiği, konseptin en çekici ve meraklı anları.",
            "dramatic_role_en": "Delivery of the core premise promise; entertaining exploration of new reality.",
        },
        {
            "beat_id": 9,
            "beat_type": SaveTheCatBeatType.MIDPOINT,
            "beat_name_en": "Midpoint",
            "beat_name_tr": "Orta Nokta",
            "micro_phase": ShortMicroPhase.MIDPOINT_TWIST,
            "start_pct": 35.0,
            "end_pct": 60.0,
            "recommended_emotion": "surprised",
            "dramatic_role_tr": "Beklenmedik büyük ters köşe, sahte zafer veya yenilgi; hikaye ekseninin kökten değişmesi.",
            "dramatic_role_en": "Massive plot twist, false victory/defeat; shift from passive want to active need.",
        },
        {
            "beat_id": 10,
            "beat_type": SaveTheCatBeatType.BAD_GUYS_CLOSE_IN,
            "beat_name_en": "Bad Guys Close In",
            "beat_name_tr": "Kötü Adamlar Yaklaşıyor",
            "micro_phase": ShortMicroPhase.CRISIS_PEAK,
            "start_pct": 60.0,
            "end_pct": 70.0,
            "recommended_emotion": "threatened",
            "dramatic_role_tr": "Dış baskıların ve içsel şüphelerin hızla tırmanması, çemberin daralması.",
            "dramatic_role_en": "External opposition accelerates; internal doubts and stakes escalate rapidly.",
        },
        {
            "beat_id": 11,
            "beat_type": SaveTheCatBeatType.ALL_IS_LOST,
            "beat_name_en": "All Is Lost",
            "beat_name_tr": "Her Şey Kaybedildi",
            "micro_phase": ShortMicroPhase.CRISIS_PEAK,
            "start_pct": 70.0,
            "end_pct": 75.0,
            "recommended_emotion": "devastated",
            "dramatic_role_tr": "Mutlak dip nokta, ölüm kokusu (whiff of death) ve eski taktiğin tamamen çöküşü.",
            "dramatic_role_en": "Whiff of death; total collapse of the initial plan; rock-bottom moment.",
        },
        {
            "beat_id": 12,
            "beat_type": SaveTheCatBeatType.DARK_NIGHT_OF_THE_SOUL,
            "beat_name_en": "Dark Night of the Soul",
            "beat_name_tr": "Ruhun Karanlık Gecesi",
            "micro_phase": ShortMicroPhase.CRISIS_PEAK,
            "start_pct": 75.0,
            "end_pct": 80.0,
            "recommended_emotion": "hopeless",
            "dramatic_role_tr": "Yıkıntı ortasında içsel kusurla dürüst yüzleşme ve en derin umutsuzluk anı.",
            "dramatic_role_en": "Deep despair and internal confrontation with the core flaw before rebirth.",
        },
        {
            "beat_id": 13,
            "beat_type": SaveTheCatBeatType.BREAK_INTO_THREE,
            "beat_name_en": "Break into Three",
            "beat_name_tr": "3. Perdeye Geçiş",
            "micro_phase": ShortMicroPhase.CATHARSIS,
            "start_pct": 80.0,
            "end_pct": 85.0,
            "recommended_emotion": "enlightened",
            "dramatic_role_tr": "B Hikayesinden ve tema dersinden ilhamla yeni ve cesur çözüm fikrinin doğuşu.",
            "dramatic_role_en": "Breakthrough synthesis combining thematic lesson into a decisive new solution.",
        },
        {
            "beat_id": 14,
            "beat_type": SaveTheCatBeatType.FINALE,
            "beat_name_en": "Finale",
            "beat_name_tr": "Final",
            "micro_phase": ShortMicroPhase.CATHARSIS,
            "start_pct": 85.0,
            "end_pct": 95.0,
            "recommended_emotion": "triumphant",
            "dramatic_role_tr": "Eski dünyanın yıkıldığı, yeni benlikle nihai hesaplaşmanın yaşandığı doruk noktası.",
            "dramatic_role_en": "High-octane climax resolving conflict (or dramatic cliffhanger cutoff).",
        },
        {
            "beat_id": 15,
            "beat_type": SaveTheCatBeatType.FINAL_IMAGE,
            "beat_name_en": "Final Image",
            "beat_name_tr": "Son Resim",
            "micro_phase": ShortMicroPhase.CATHARSIS,
            "start_pct": 95.0,
            "end_pct": 100.0,
            "recommended_emotion": "cathartic",
            "dramatic_role_tr": "Açılış resminin aynalanması; dönüşümün kanıtı ve izleyiciyi yorumlara yönelten kapanış.",
            "dramatic_role_en": "Mirror of opening image proving character transformation & audience call to comment.",
        },
    ]

    CANONICAL_CLUSTERS: List[Dict[str, Any]] = [
        {
            "phase": ShortMicroPhase.VISUAL_HOOK,
            "phase_index": 1,
            "title_tr": "Görsel Kanca ve Tema İfadesi",
            "title_en": "Visual Hook & Stated Premise",
            "start_pct": 0.0,
            "end_pct": 5.0,
            "constituent_beats": [1, 2],
            "core_prompt_directive": "İlk 3 saniyede izleyiciyi durdur. Merak uyandıran, kural dışı veya şoke edici bir görsel kanca ile hikayenin temel sorusunu ortaya at.",
            "recommended_emotion": "shocked",
        },
        {
            "phase": ShortMicroPhase.CATALYST,
            "phase_index": 2,
            "title_tr": "Statüko ve Katalizör Olay",
            "title_en": "Set-Up & Inciting Disruption",
            "start_pct": 5.0,
            "end_pct": 15.0,
            "constituent_beats": [3, 4],
            "core_prompt_directive": "Statükoyu ve karakterin temel eksikliğini tek bir nefeste kur, hemen ardından düzeni altüst eden katalizör olayı patlat.",
            "recommended_emotion": "disrupted",
        },
        {
            "phase": ShortMicroPhase.DEBATE_AND_FUN,
            "phase_index": 3,
            "title_tr": "Tartışma, Eşik ve Eğlence/Oyunlar",
            "title_en": "Debate, Threshold & Fun & Games",
            "start_pct": 15.0,
            "end_pct": 35.0,
            "constituent_beats": [5, 6, 7, 8],
            "core_prompt_directive": "Karakter çağrıya direnir ama yeni dünyaya adımı atar; B hikayesiyle duygusal bağ kurulur ve ana önermenin vaat ettiği eğlenceli/ilginç sahneler akar.",
            "recommended_emotion": "intrigued",
        },
        {
            "phase": ShortMicroPhase.MIDPOINT_TWIST,
            "phase_index": 4,
            "title_tr": "Orta Nokta Şoku ve Ters Köşe",
            "title_en": "Midpoint Reversal & Escalation",
            "start_pct": 35.0,
            "end_pct": 60.0,
            "constituent_beats": [9],
            "core_prompt_directive": "Sahte zafer veya şok edici ters köşe; izleyicinin beklediği yön tamamen değişir, riskler tavan yapar ve hikaye yeni bir vitese geçer.",
            "recommended_emotion": "surprised",
        },
        {
            "phase": ShortMicroPhase.CRISIS_PEAK,
            "phase_index": 5,
            "title_tr": "Kriz Zirvesi, Her Şey Kaybedildi & Karanlık Gece",
            "title_en": "Crisis Peak, All Is Lost & Dark Night",
            "start_pct": 60.0,
            "end_pct": 80.0,
            "constituent_beats": [10, 11, 12],
            "core_prompt_directive": "Düşmanlar ve engeller her koldan saldırır; tam çöküş (ölüm kokusu). Karakter en karanlık gecesinde içsel kusuruyla yüzleşir.",
            "recommended_emotion": "tense",
        },
        {
            "phase": ShortMicroPhase.CATHARSIS,
            "phase_index": 6,
            "title_tr": "Final, Atılım ve Son Resim",
            "title_en": "Climax, Breakthrough & Final Image",
            "start_pct": 80.0,
            "end_pct": 100.0,
            "constituent_beats": [13, 14, 15],
            "core_prompt_directive": "Yeni aydınlanmayla nihai zafer kazanılır; açılış resmi tersine çevrilerek dönüşüm kanıtlanır ve izleyiciye düşündürücü bir soruyla yorum çağrısı yapılır (Cliffhanger modunda ise zirvede kesilir).",
            "recommended_emotion": "cathartic",
        },
    ]

    @classmethod
    def get_speech_rate(cls, language: Optional[str]) -> float:
        """Resolves spoken words per second based on ISO-639 language code."""
        if not language:
            return cls.WORDS_PER_SEC["default"]
        lang = str(language).lower().strip()
        return cls.WORDS_PER_SEC.get(lang, cls.WORDS_PER_SEC["default"])

    def calculate_beat_timings(
        self,
        total_duration_sec: float,
        language: str = "tr"
    ) -> List[BeatTimingSpec]:
        """
        Calculates precise start/end seconds and word counts for all 15 beats.
        Enforces 15.0 <= total_duration_sec <= 60.0.
        Uses cumulative word budgeting so sum(target_word_count) == round(total_duration_sec * wps).
        """
        if math.isnan(total_duration_sec) or math.isinf(total_duration_sec):
            raise ValueError(f"total_duration_sec must be a finite number (got {total_duration_sec})")
        if total_duration_sec < self.MIN_DURATION_SEC:
            raise ValueError(
                f"Total duration {total_duration_sec}s is below minimum {self.MIN_DURATION_SEC}s for Save the Cat Shorts"
            )
        if total_duration_sec > self.MAX_DURATION_SEC:
            raise ValueError(
                f"Total duration {total_duration_sec}s exceeds maximum {self.MAX_DURATION_SEC}s for Save the Cat Shorts"
            )

        wps = self.get_speech_rate(language)
        specs: List[BeatTimingSpec] = []
        prev_cum_words = 0

        for idx, b in enumerate(self.CANONICAL_BEATS):
            s_sec = round(b["start_pct"] / 100.0 * total_duration_sec, 3)
            if idx == len(self.CANONICAL_BEATS) - 1:
                e_sec = round(total_duration_sec, 3)
            else:
                e_sec = round(b["end_pct"] / 100.0 * total_duration_sec, 3)

            dur = round(e_sec - s_sec, 3)
            cum_words = round(e_sec * wps)
            target_words = max(1, cum_words - prev_cum_words)
            prev_cum_words = cum_words

            specs.append(
                BeatTimingSpec(
                    beat_id=b["beat_id"],
                    beat_type=b["beat_type"],
                    beat_name_en=b["beat_name_en"],
                    beat_name_tr=b["beat_name_tr"],
                    micro_phase=b["micro_phase"],
                    start_pct=b["start_pct"],
                    end_pct=b["end_pct"],
                    start_sec=s_sec,
                    end_sec=e_sec,
                    duration_sec=dur,
                    target_word_count=target_words,
                    recommended_emotion=b["recommended_emotion"],
                    dramatic_role_tr=b["dramatic_role_tr"],
                    dramatic_role_en=b["dramatic_role_en"],
                )
            )

        return specs

    def calculate_micro_clusters(
        self,
        total_duration_sec: float,
        language: str = "tr"
    ) -> List[MicroPhaseCluster]:
        """
        Aggregates 15 beats into 6 production-ready micro-phases.
        Enforces 15.0 <= total_duration_sec <= 60.0.
        Uses cumulative word budgeting so sum(target_word_count) == round(total_duration_sec * wps).
        """
        if math.isnan(total_duration_sec) or math.isinf(total_duration_sec):
            raise ValueError(f"total_duration_sec must be a finite number (got {total_duration_sec})")
        if total_duration_sec < self.MIN_DURATION_SEC:
            raise ValueError(
                f"Total duration {total_duration_sec}s is below minimum {self.MIN_DURATION_SEC}s for Save the Cat Shorts"
            )
        if total_duration_sec > self.MAX_DURATION_SEC:
            raise ValueError(
                f"Total duration {total_duration_sec}s exceeds maximum {self.MAX_DURATION_SEC}s for Save the Cat Shorts"
            )

        wps = self.get_speech_rate(language)
        clusters: List[MicroPhaseCluster] = []
        prev_cum_words = 0

        for idx, c in enumerate(self.CANONICAL_CLUSTERS):
            s_sec = round(c["start_pct"] / 100.0 * total_duration_sec, 3)
            if idx == len(self.CANONICAL_CLUSTERS) - 1:
                e_sec = round(total_duration_sec, 3)
            else:
                e_sec = round(c["end_pct"] / 100.0 * total_duration_sec, 3)

            dur = round(e_sec - s_sec, 3)
            cum_words = round(e_sec * wps)
            target_words = max(1, cum_words - prev_cum_words)
            prev_cum_words = cum_words

            clusters.append(
                MicroPhaseCluster(
                    phase=c["phase"],
                    phase_index=c["phase_index"],
                    title_tr=c["title_tr"],
                    title_en=c["title_en"],
                    start_pct=c["start_pct"],
                    end_pct=c["end_pct"],
                    start_sec=s_sec,
                    end_sec=e_sec,
                    duration_sec=dur,
                    target_word_count=target_words,
                    constituent_beats=c["constituent_beats"],
                    core_prompt_directive=c["core_prompt_directive"],
                    recommended_emotion=c["recommended_emotion"],
                )
            )

        return clusters

    def build_system_prompt(self, language: str = "tr") -> str:
        """Constructs a Hollywood narrative architect system prompt for YouTube Shorts."""
        is_tr = (language or "").lower().strip() == "tr"
        if is_tr:
            return (
                "Sen Hollywood senaryo mimarisi ve viral YouTube Shorts/Reels alanında uzmanlaşmış "
                "kıdemli bir anlatı mimarısın. Blake Snyder'ın 'Save the Cat!' 15 Vuruşlu (Beat) modelini "
                "dikey video formatlarına (15-60 saniye) ve 6 Mikro-Faza uyarlayarak izleyici tutma "
                "(retention) oranını maksimize eden kusursuz senaryolar üretirsin.\n"
                "Her saniyenin ve her kelimenin dramatik bir işlevi olmalıdır; gereksiz dolgu veya "
                "yavaş girişlere asla izin verilmez."
            )
        return (
            "You are a Senior Narrative Architect and Viral YouTube Shorts Screenwriter specializing in "
            "Hollywood dramatic structures. You adapt Blake Snyder's 15-Beat 'Save the Cat!' methodology "
            "into fast-paced, high-retention 15-60 second vertical video formats clustered into 6 Micro-Phases.\n"
            "Every second and every word must advance the premise with maximum psychological tension; "
            "slow exposition and conversational fluff are strictly forbidden."
        )

    def build_user_prompt(
        self,
        topic: str,
        total_duration_sec: float = 50.0,
        language: str = "tr",
        category: str = "story",
        cliffhanger: bool = False,
        part_info: Optional[Dict[str, int]] = None
    ) -> str:
        """
        Constructs a detailed user prompt enforcing Blake Snyder 15 beats and 6 micro-phases.
        """
        wps = self.get_speech_rate(language)
        clusters = self.calculate_micro_clusters(total_duration_sec, language=language)
        total_words = int(round(total_duration_sec * wps))
        is_tr = (language or "").lower().strip() == "tr"

        # Multi-part handling
        part_str = ""
        if part_info:
            p_idx = part_info.get("part_index", 1)
            p_cnt = part_info.get("part_count", 1)
            part_str = f" [Bölüm / Part {p_idx} / {p_cnt}]"
            if p_idx < p_cnt:
                cliffhanger = True

        # Phase breakdown text
        breakdown_lines = []
        for c in clusters:
            beat_nums = ", ".join(f"Beat {b}" for b in c.constituent_beats)
            if is_tr:
                breakdown_lines.append(
                    f"- Sahne {c.phase_index} ({c.title_tr} | {c.phase.value}): "
                    f"[{c.start_sec:.1f}s - {c.end_sec:.1f}s] (~{c.target_word_count} kelime) [{beat_nums}]. "
                    f"Yönerge: {c.core_prompt_directive}"
                )
            else:
                breakdown_lines.append(
                    f"- Scene {c.phase_index} ({c.title_en} | {c.phase.value}): "
                    f"[{c.start_sec:.1f}s - {c.end_sec:.1f}s] (~{c.target_word_count} words) [{beat_nums}]. "
                    f"Directive: {c.core_prompt_directive}"
                )
        breakdown_text = "\n".join(breakdown_lines)

        # Cliffhanger directive
        if cliffhanger:
            if is_tr:
                cliffhanger_directive = (
                    "⚠️ [UÇURUM / CLIFFHANGER MODU AKTİF]: Bu video bir serinin parçasıdır. "
                    "Son sahnede (6. Faz / Beat 14-15) çatışmayı kesinlikle nihai çözüme kavuşturma! "
                    "Anlatıyı en yüksek gerilim / şok anında aniden kes ve izleyicide bir sonraki bölümü "
                    "izleme arzusu uyandıracak çarpıcı bir soru veya merak kancası bırak."
                )
            else:
                cliffhanger_directive = (
                    "⚠️ [CLIFFHANGER MODE ACTIVE]: This video is part of a serialized narrative. "
                    "In the final scene (Phase 6 / Beats 14-15), DO NOT provide definitive resolution! "
                    "Cut the narration abruptly at peak peril or revelation, leaving the audience "
                    "with an irresistible curiosity cliffhanger for the next episode."
                )
        else:
            if is_tr:
                cliffhanger_directive = (
                    "✓ [TAM ÇÖZÜM & KATARSİS]: Hikaye kendi içinde eksiksiz bir anlatı eğrisine sahip olmalıdır. "
                    "Açılış resmi finalde dönüştürülmeli, ahlaki/tematik ders tamamlanmalıdır. "
                    "Son cümle izleyiciyi yorumlara çekecek açık uçlu, kışkırtıcı bir soru içermelidir. "
                    "ASLA '2. Bölüm', 'Devamı gelecek' gibi yarım kalan ifadeler kullanma."
                )
            else:
                cliffhanger_directive = (
                    "✓ [COMPLETE RESOLUTION & CATHARSIS]: Deliver a complete, closed narrative arc. "
                    "The opening image must be inverted in the finale to prove transformation. "
                    "The final sentence must pose a provocative dilemma question directing viewers to comment. "
                    "NO 'Part 2' or unresolved cliffhangers."
                )

        if is_tr:
            return f"""Aşağıdaki konu ve parametrelere uygun, Blake Snyder "Save the Cat!" (15 Vuruş) ve 6 Mikro-Faz mimarisinde viral bir YouTube Shorts senaryosu yaz.

KONU: "{topic}"{part_str}
KATEGORİ: {category}
HEDEF SÜRE: {total_duration_sec:.1f} saniye
HEDEF KELİME BÜTÇESİ: Toplam yaklaşık {total_words} kelime (Türkçe seslendirme hızı ~{wps} kelime/sn)
DİL: Türkçe

{cliffhanger_directive}

6 MİKRO-FAZ DAĞILIMI VE SAHNE KURALLARI:
{breakdown_text}

GENEL KURALLAR:
1. Senaryo tam olarak 6 sahneden oluşmalıdır (Sahne 1'den Sahne 6'ya kadar her biri yukarıdaki fazları karşılar).
2. Her sahne için:
   - "scene_id": 1'den 6'ya tamsayı.
   - "micro_phase": visual_hook | catalyst | debate_and_fun | midpoint_twist | crisis_peak | catharsis.
   - "time_range": Örn: "00:00 - 00:02.5"
   - "narration": Akıcı, yüksek tempolu, görselle senkron Türkçe seslendirme metni (hedef kelime sayısına uygun).
   - "image_prompt": Midjourney / Stable Diffusion / Imagen 3 için İngilizce, son derece ayrıntılı sinematik görsel istemi.
   - "emotion": Sahnenin duygu tonu.
3. Kök nesnede "title" (merak uyandıran viral Shorts başlığı), "description" ve "tags" anahtarlarını ekle.

Yalnızca istenen JSON formatında yanıt ver."""

        return f"""Write a viral YouTube Shorts script based on Blake Snyder's "Save the Cat!" (15 Beats) and 6 Micro-Phase architecture.

TOPIC: "{topic}"{part_str}
CATEGORY: {category}
TARGET DURATION: {total_duration_sec:.1f} seconds
TARGET WORD BUDGET: Approximately {total_words} words ({language} speech rate ~{wps} words/sec)
LANGUAGE: {language}

{cliffhanger_directive}

6 MICRO-PHASE BREAKDOWN & SCENE DIRECTIVES:
{breakdown_text}

GENERAL RULES:
1. The script must contain exactly 6 scenes matching the 6 micro-phases.
2. For each scene:
   - "scene_id": Integer 1 to 6.
   - "micro_phase": visual_hook | catalyst | debate_and_fun | midpoint_twist | crisis_peak | catharsis.
   - "time_range": Formatted timing string (e.g. "00:00 - 00:02.5").
   - "narration": Engaging, natural spoken voiceover text meeting the word budget.
   - "image_prompt": Highly detailed cinematic visual prompt in English.
   - "emotion": Emotional tone for voiceover delivery.
3. Include root keys: "title", "description", and "tags".

Respond ONLY with the JSON object."""

    def build_shorts_prompt(
        self,
        topic: str,
        total_duration_sec: float = 50.0,
        language: str = "tr",
        category: str = "story",
        cliffhanger: bool = False,
        part_info: Optional[Dict[str, int]] = None
    ) -> str:
        """Unified convenience method returning complete prompt for ScriptWriter."""
        return self.build_user_prompt(
            topic=topic,
            total_duration_sec=total_duration_sec,
            language=language,
            category=category,
            cliffhanger=cliffhanger,
            part_info=part_info
        )

    def build_gemini_response_schema(self, use_genai_types: bool = False) -> Any:
        """
        Returns JSON schema or google.genai types.Schema for structured output generation.
        """
        if use_genai_types:
            try:
                from google.genai import types
                return types.Schema(
                    type=types.Type.OBJECT,
                    properties={
                        "title": types.Schema(type=types.Type.STRING),
                        "description": types.Schema(type=types.Type.STRING),
                        "tags": types.Schema(type=types.Type.ARRAY, items=types.Schema(type=types.Type.STRING)),
                        "duration_sec": types.Schema(type=types.Type.NUMBER),
                        "cliffhanger": types.Schema(type=types.Type.BOOLEAN),
                        "scenes": types.Schema(
                            type=types.Type.ARRAY,
                            items=types.Schema(
                                type=types.Type.OBJECT,
                                properties={
                                    "scene_id": types.Schema(type=types.Type.INTEGER),
                                    "micro_phase": types.Schema(type=types.Type.STRING),
                                    "time_range": types.Schema(type=types.Type.STRING),
                                    "narration": types.Schema(type=types.Type.STRING),
                                    "image_prompt": types.Schema(type=types.Type.STRING),
                                    "emotion": types.Schema(type=types.Type.STRING),
                                },
                                required=["scene_id", "micro_phase", "narration", "image_prompt", "emotion"]
                            )
                        )
                    },
                    required=["title", "description", "scenes"]
                )
            except Exception:
                pass

        return {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": "string"},
                "tags": {"type": "array", "items": {"type": "string"}},
                "duration_sec": {"type": "number"},
                "cliffhanger": {"type": "boolean"},
                "scenes": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "scene_id": {"type": "integer"},
                            "micro_phase": {
                                "type": "string",
                                "enum": [p.value for p in ShortMicroPhase]
                            },
                            "time_range": {"type": "string"},
                            "narration": {"type": "string"},
                            "image_prompt": {"type": "string"},
                            "emotion": {"type": "string"},
                        },
                        "required": ["scene_id", "micro_phase", "narration", "image_prompt", "emotion"]
                    }
                }
            },
            "required": ["title", "description", "scenes"]
        }

    def validate_script(
        self,
        script_data: Dict[str, Any],
        total_duration_sec: float,
        language: str = "tr",
        cliffhanger: bool = False,
        tolerance_pct: float = 0.25
    ) -> Tuple[bool, List[str]]:
        """
        Validates script output against 15-beat/6-phase constraints, word budgets, and cliffhangers.
        """
        errors: List[str] = []

        if math.isnan(total_duration_sec) or math.isinf(total_duration_sec):
            return False, [f"Invalid duration: {total_duration_sec}"]

        if total_duration_sec < self.MIN_DURATION_SEC or total_duration_sec > self.MAX_DURATION_SEC:
            errors.append(
                f"Target duration {total_duration_sec}s outside allowed range "
                f"[{self.MIN_DURATION_SEC}, {self.MAX_DURATION_SEC}]s"
            )

        if not isinstance(script_data, dict):
            return False, ["Script data must be a dictionary"]

        scenes = script_data.get("scenes")
        if not isinstance(scenes, list) or len(scenes) == 0:
            return False, ["Script missing required 'scenes' list or scenes list is empty"]

        if len(scenes) < 3:
            errors.append(f"Script contains {len(scenes)} scenes; minimum 3 scenes required for Shorts")

        total_words = 0
        for i, s in enumerate(scenes):
            if not isinstance(s, dict):
                errors.append(f"Scene {i+1} is not a dictionary")
                continue

            narr = str(s.get("narration") or "").strip()
            img = str(s.get("image_prompt") or "").strip()

            if not narr:
                errors.append(f"Scene {i+1} has empty 'narration'")
            if not img:
                errors.append(f"Scene {i+1} has empty 'image_prompt'")

            total_words += len(narr.split())

        # Word count validation
        wps = self.get_speech_rate(language)
        expected_words = total_duration_sec * wps
        min_words = int(expected_words * (1.0 - tolerance_pct))
        max_words = int(expected_words * (1.0 + tolerance_pct))

        if total_words < min_words:
            errors.append(
                f"Total word count {total_words} is below budget minimum {min_words} "
                f"(target: ~{int(expected_words)} words for {total_duration_sec}s @ {wps} wps, tolerance: ±{int(tolerance_pct*100)}%)"
            )
        elif total_words > max_words:
            errors.append(
                f"Total word count {total_words} exceeds budget maximum {max_words} "
                f"(target: ~{int(expected_words)} words for {total_duration_sec}s @ {wps} wps, tolerance: ±{int(tolerance_pct*100)}%)"
            )

        # Micro-phase order checks
        first_scene_phase = scenes[0].get("micro_phase")
        last_scene_phase = scenes[-1].get("micro_phase")

        if first_scene_phase and first_scene_phase not in (ShortMicroPhase.VISUAL_HOOK.value, ShortMicroPhase.VISUAL_HOOK):
            errors.append(f"First scene micro_phase is '{first_scene_phase}', expected 'visual_hook'")

        if last_scene_phase and last_scene_phase not in (ShortMicroPhase.CATHARSIS.value, ShortMicroPhase.CATHARSIS):
            errors.append(f"Last scene micro_phase is '{last_scene_phase}', expected 'catharsis'")

        # Cliffhanger vs Closure consistency
        last_narr = str(scenes[-1].get("narration") or "").lower()
        cliffhanger_markers = [
            "devamı 2", "devamı part", "part 2", "bölüm 2", "2. bölüm", "2. part",
            "takipte kalın", "bir sonraki bölümde", "sonraki videoda", "devamı gelecek",
            "to be continued", "stay tuned for part", "find out in part"
        ]
        closure_markers = [
            "sonunda her şey çözüldü", "mutlu son", "sonsuza kadar mutlu",
            "happily ever after", "everything was resolved", "and that was the end"
        ]

        if not cliffhanger and any(m in last_narr for m in cliffhanger_markers):
            errors.append("Script contains cliffhanger/part-2 references, but cliffhanger is False")

        if cliffhanger and any(m in last_narr for m in closure_markers):
            errors.append("Script contains definitive closure statements, but cliffhanger is True")

        return len(errors) == 0, errors

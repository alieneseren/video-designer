"""
narrative_blueprint.py
======================
Unified Orchestrator combining:
- SaveTheCatAdapter (Shorts < 120s) + 5 Dramatic Motors
- SequenceApproachAdapter (Long >= 120s, proportionally scaled cleanly from 480-900s)
- CharacterArcTruby (Hauge 6 Stages + Truby 7 Steps)
- Token-lean prompt directives for `src/script_writer.py` (McKee + Hitchcock + Rise-Fall + Relief)
"""

from __future__ import annotations

from typing import Any, Dict, List

from .character_arc_truby import CharacterArcTruby
from .save_the_cat_adapter import SaveTheCatAdapter
from .sequence_approach_adapter import SequenceApproachAdapter
from .shot_production_schema import PipelineRoute
from .tension_and_retention import infer_dramatic_motor


def compute_scaled_sequences(duration_sec: float, lang: str = "tr") -> List[Dict[str, Any]]:
    """
    Maps ANY long-form duration (e.g. 120s..900s+) onto Frank Daniel / Paul Gulino's
    8-Sequence canonical timeline without altering SequenceApproachAdapter's strict [480s, 900s] bounds.
    """
    eff_dur = max(30.0, float(duration_sec or 240.0))
    dur_clamped = max(
        SequenceApproachAdapter.MIN_LONG_DURATION_SEC,
        min(SequenceApproachAdapter.MAX_LONG_DURATION_SEC, eff_dur),
    )
    scale = eff_dur / dur_clamped

    adapter = SequenceApproachAdapter()
    truby = CharacterArcTruby()
    raw_seqs = adapter.calculate_sequence_breakdown(dur_clamped, language=lang or "en")

    out: List[Dict[str, Any]] = []
    for idx, seq in enumerate(raw_seqs):
        s_sec = round(seq.start_sec * scale, 3)
        e_sec = round(eff_dur if idx == len(raw_seqs) - 1 else seq.end_sec * scale, 3)
        mid_pct = (seq.start_pct + seq.end_pct) * 0.5
        h_stage, t_step, id_w, es_w = truby.get_stage_for_progress(mid_pct)
        out.append(
            {
                "sequence_number": seq.sequence_number,
                "sequence_id": seq.sequence_id.value,
                "letter_code": seq.letter_code,
                "act": seq.act.value,
                "title_en": seq.title_en,
                "title_tr": seq.title_tr,
                "start_pct": seq.start_pct,
                "end_pct": seq.end_pct,
                "start_sec": s_sec,
                "end_sec": e_sec,
                "duration_sec": round(max(0.5, e_sec - s_sec), 3),
                "target_word_count": max(1, int(round(seq.target_word_count * scale))),
                "target_scenes_count": seq.target_scenes_count,
                "tension_rating": seq.tension_rating,
                "dramatic_question": seq.narrative_objective,
                "dangling_cause": seq.key_turning_point or "",
                "has_sequence_cliffhanger": seq.has_sequence_cliffhanger,
                "has_relief_beat": seq.sequence_number in (2, 4, 6, 8),
                "hauge_stage": h_stage.value,
                "truby_step": t_step.value,
                "identity_weight": id_w,
                "essence_weight": es_w,
            }
        )
    return out


def build_narrative_blueprint(
    duration_sec: float,
    title: str = "",
    narration_text: str = "",
    lang: str = "tr",
    category: str = "story",
    pipeline_route: PipelineRoute = PipelineRoute.THREEJS_3D_BENDY,
) -> Dict[str, Any]:
    """Builds the unified episode narrative blueprint (6-Phase for Shorts, 8-Sequence for Long)."""
    eff_dur = max(6.0, float(duration_sec or 30.0))
    dramatic_motor = infer_dramatic_motor(f"{title} {narration_text}", category=category)

    if eff_dur >= 120.0:
        mode = "long_8sequence"
        sequences = compute_scaled_sequences(eff_dur, lang=lang)
    else:
        mode = "shorts_6phase"
        dur_clamped = max(15.0, min(60.0, eff_dur))
        scale = eff_dur / dur_clamped
        clusters = SaveTheCatAdapter().calculate_micro_clusters(dur_clamped, language=lang or "tr")
        truby = CharacterArcTruby()
        sequences = []
        for idx, cl in enumerate(clusters):
            s_sec = round(cl.start_sec * scale, 3)
            e_sec = round(eff_dur if idx == len(clusters) - 1 else cl.end_sec * scale, 3)
            mid_pct = (cl.start_pct + cl.end_pct) * 0.5
            h_stage, t_step, id_w, es_w = truby.get_stage_for_progress(mid_pct)
            sequences.append(
                {
                    "sequence_number": cl.phase_index,
                    "phase": cl.phase.value,
                    "title_tr": cl.title_tr,
                    "title_en": cl.title_en,
                    "start_pct": cl.start_pct,
                    "end_pct": cl.end_pct,
                    "start_sec": s_sec,
                    "end_sec": e_sec,
                    "duration_sec": round(max(0.5, e_sec - s_sec), 3),
                    "tension_rating": min(10, 3 + cl.phase_index),
                    "dramatic_question": cl.core_prompt_directive,
                    "dangling_cause": ", ".join(f"Beat {b}" for b in cl.constituent_beats),
                    "has_relief_beat": cl.phase_index in (3, 6),
                    "hauge_stage": h_stage.value,
                    "truby_step": t_step.value,
                    "identity_weight": id_w,
                    "essence_weight": es_w,
                }
            )

    return {
        "mode": mode,
        "duration_sec": round(eff_dur, 3),
        "language": lang or "tr",
        "dramatic_motor": dramatic_motor.value,
        "pipeline_route": pipeline_route.value,
        "sequences": sequences,
    }


def build_narrative_prompt_block(
    category: str,
    duration_sec: float,
    lang: str = "tr",
    topic: str = "",
    shorts_mode: bool = False,
) -> str:
    """
    Generates a concise, high-signal Hollywood narrative & tension block for `script_writer.py`.
    Intentionally excludes WhatsApp chat categories.
    """
    cat = (category or "story").lower().strip()
    if cat in ("whatsapp_stories", "whatsapp_chat", "whatsapp"):
        return ""

    is_tr = (lang or "en").lower().startswith("tr")
    is_long = (float(duration_sec or 0.0) >= 120.0) and not shorts_mode
    motor = infer_dramatic_motor(topic, category=cat).value

    if is_tr:
        if is_long:
            return (
                f"\nHOLLYWOOD & TÜRK DİZİSİ ANLATI MİMARİSİ ({motor}):\n"
                "- 8-Sekans Yapısı & Kanca: İlk %10'da statükoyu kıran katalizörü ver; her sekansı bir dramatik soru ve yarım kalan neden (dangling cause) ile bağla.\n"
                "- Hitchcock Bilgi Asimetrisi: Tehlikeyi, gizli kusuru veya tuzağı karakterden ÖNCE seyirciye göster ki gerilim katlansın.\n"
                "- McKee Beklenti Kırılımı & Chekhov Ekim/Hasat: İlk yarıda 1 somut nesne/ipucu ek (plant) ve doruk/finalde onu geri öde (payoff); karakter hamlelerine beklenmedik ters yanıt (expectation gap) ver.\n"
                "- Yükseliş-Düşüş & Rahatlatma: Aralıksız tempo yerine sekans sonlarına 3-5 sn nefes alma (relief) anı koy; Hauge Kimlik zırhından Öz'e dönüşümü hissettir.\n"
                "- Opsiyonel JSON alanı: Kök seviyede istersen `narrative_tags` (`dramatic_motor`, `expectation_gap`, `dramatic_irony`, `plant_payoff`, `leitmotif`) ekleyebilirsin."
            )
        return (
            f"\nKISA FORMAT ANLATI DİSİPLİNİ (Save the Cat! Mikro-Faz / {motor}):\n"
            "- İlk 3 saniye (Açılış Kancası): Yüksek kontrastlı krizle doğrudan aksiyona gir; katalizörü ilk %10 içinde patlat.\n"
            "- McKee Beklenti Kırılımı: Karakterin beklentisinin tersine dönen 1 net sürpriz + 1 önceden ekilmiş ipucu/hasat (plant-payoff) kur.\n"
            "- Rise-Fall Kancası: Zirve duygusal çıkışın hemen ardından keskin bir düşüş veya ters köşe ver."
        )

    # English directive (Tactical Crayon / Reddit / Essays / Global Story)
    if is_long:
        return (
            f"\nHOLLYWOOD 8-SEQUENCE & SUSPENSE ARCHITECTURE ({motor}):\n"
            "- Catalyst & Sequence Momentum: Shatter the status quo within the first 10%; end each act/sequence with an unanswered dramatic question and a dangling cause.\n"
            "- Hitchcock Information Asymmetry (Bomb Under the Table): Reveal the hidden design flaw, political trap, or fatal mistake to the AUDIENCE before the characters realize it.\n"
            "- McKee Expectation Gap & Plant/Payoff: Plant one specific detail early and pay it off at the climax; escalate with ironic expectation-vs-reality reversals.\n"
            "- Rise-Fall & Relief Pacing: Insert brief 3-5s catharsis/relief breathers after intense peaks to prevent viewer fatigue; show Identity-to-Essence realization.\n"
            "- Optional root JSON key: you may include `narrative_tags` (`dramatic_motor`, `expectation_gap`, `dramatic_irony`, `plant_payoff`, `leitmotif`)."
        )
    return (
        f"\nSHORT-FORM NARRATIVE DISCIPLINE (Save the Cat! Micro-Structure / {motor}):\n"
        "- 0-3s Hook & Catalyst: Open in media res with high visual/story contrast and trigger the catalyst within the first 10%.\n"
        "- McKee Reversal & Plant/Payoff: Plant one detail early and deliver an expectation-shattering payoff on a tight Rise-Fall emotional swing."
    )

"""
diagnostic_validator.py
=======================
Guide Section 7 (System Error Prevention & Diagnostic Matrix) +
Section 6 Station 2 (3D Asset Identity & Set Lock Verification).
Runs locally with deterministic auto-healing for framing & cognitive fatigue.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from .shot_production_schema import DramaBlueprint
from .tension_and_retention import CameraFraming, EmotionalCurveState


class DiagnosticIssue(BaseModel):
    """Structured narrative or asset-lock diagnostic finding."""
    code: str = Field(..., min_length=1)
    severity: Literal["error", "warning", "info"] = "warning"
    message: str = Field(..., min_length=1)
    shot_index: Optional[int] = Field(default=None, ge=0)
    auto_fix_hint: str = Field(default="")


class DiagnosticReport(BaseModel):
    """Validation scorecard produced before Three.js / Remotion rendering."""
    passed: bool
    score: int = Field(..., ge=0, le=100)
    issues: List[DiagnosticIssue] = Field(default_factory=list)
    auto_fixes_applied: List[str] = Field(default_factory=list)


class NarrativeDiagnosticValidator:
    """
    Checks a storyboard + optional DramaBlueprint against Guide Section 7 failure modes:
    1. EARLY_DROPOFF_RISK (weak opening framing / missing early hook)
    2. CATALYST_TOO_LATE (catalyst/inciting turn pushed past threshold)
    3. COGNITIVE_FATIGUE (3+ consecutive Spike or 4+ Rise shots without relief)
    4. DRAMATIC_IRONY_MISSING (information asymmetry absent across multi-shot narrative)
    5. ORPHAN_PLANT (McKee plant opened without payoff)
    6. ASSET_LOCK_VIOLATION (3D cast/set mismatch against locked registries)
    """

    def validate(
        self,
        storyboard: Dict[str, Any],
        blueprint: Optional[DramaBlueprint] = None,
        auto_heal: bool = True,
    ) -> DiagnosticReport:
        issues: List[DiagnosticIssue] = []
        auto_fixes: List[str] = []

        shots: List[Dict[str, Any]] = list(storyboard.get("shots") or [])
        camera_keys: List[Dict[str, Any]] = list(storyboard.get("camera_keys") or [])
        dur = max(1.0, float(storyboard.get("duration_sec") or (blueprint.duration_sec if blueprint else 30.0)))

        # 6. Station 2 — 3D Asset & Identity Locking
        valid_sets = set(storyboard.get("sets") or []) | set((storyboard.get("custom_sets") or {}).keys())
        cast_map = storyboard.get("cast") or {}
        for idx, sh in enumerate(shots):
            if not isinstance(sh, dict):
                continue
            s_idx = int(sh.get("shot_index", idx))
            sh_set = str(sh.get("set") or "")
            if valid_sets and sh_set not in valid_sets:
                issues.append(
                    DiagnosticIssue(
                        code="ASSET_LOCK_VIOLATION",
                        severity="error",
                        shot_index=s_idx,
                        message=f"Shot {s_idx} references unlocked/unknown set '{sh_set}'.",
                        auto_fix_hint="Map shot['set'] to an entry in storyboard['sets'] or custom_sets.",
                    )
                )
            actors = sh.get("actors") or {}
            if isinstance(actors, dict) and cast_map:
                for role in actors.keys():
                    if role not in cast_map:
                        issues.append(
                            DiagnosticIssue(
                                code="ASSET_LOCK_VIOLATION",
                                severity="error",
                                shot_index=s_idx,
                                message=f"Shot {s_idx} uses unlocked actor role '{role}' missing from cast.",
                                auto_fix_hint=f"Register '{role}' in storyboard['cast'] before rendering.",
                            )
                        )

        # 1. Early Drop-off Prevention (Opening Image <= 3s must hook tightly)
        if shots:
            sh0 = shots[0]
            meta0 = sh0.get("narrative_meta") or {}
            neuro0 = meta0.get("retention_and_neurocognition") or {}
            framing0 = str(neuro0.get("camera_framing") or "")
            curve0 = str(neuro0.get("emotional_curve_state") or "")
            if framing0 == CameraFraming.WIDE_SHOT.value and curve0 not in (
                EmotionalCurveState.SPIKE.value,
                EmotionalCurveState.RISE.value,
            ):
                issues.append(
                    DiagnosticIssue(
                        code="EARLY_DROPOFF_RISK",
                        severity="warning",
                        shot_index=0,
                        message="Opening shot starts on a low-intensity Wide Shot; risks 0-3s drop-off.",
                        auto_fix_hint="Upgrade shot 0 framing to Close-Up + Spike hook.",
                    )
                )
                if auto_heal:
                    neuro0["camera_framing"] = CameraFraming.CLOSE_UP.value
                    neuro0["emotional_curve_state"] = EmotionalCurveState.SPIKE.value
                    meta0["retention_and_neurocognition"] = neuro0
                    sh0["narrative_meta"] = meta0
                    if camera_keys:
                        camera_keys[0]["preset_hint"] = "closeup_hero"
                    auto_fixes.append("Shot 0 upgraded to Close-Up + Spike opening hook.")

        # 2. Catalyst Timing Check
        if blueprint and blueprint.sequences:
            seq0 = blueprint.sequences[0]
            end_pct = float(seq0.get("end_pct", (float(seq0.get("end_sec", 0.0)) / dur) * 100.0))
            limit_pct = 18.0 if blueprint.mode == "long_8sequence" else 20.0
            if end_pct > limit_pct:
                issues.append(
                    DiagnosticIssue(
                        code="CATALYST_TOO_LATE",
                        severity="warning",
                        shot_index=0,
                        message=f"Opening/Catalyst boundary extends to {end_pct:.1f}% (> {limit_pct:.0f}%).",
                        auto_fix_hint="Pull Catalyst / Inciting Incident inside first 10-15%.",
                    )
                )

        # 3. Cognitive Fatigue (Consecutive high-tension shots without relief breather)
        spike_run = 0
        rise_run = 0
        for idx, sh in enumerate(shots):
            meta = sh.get("narrative_meta") or {}
            neuro = meta.get("retention_and_neurocognition") or {}
            curve = str(neuro.get("emotional_curve_state") or "")
            if curve == EmotionalCurveState.SPIKE.value:
                spike_run += 1
                rise_run = 0
            elif curve == EmotionalCurveState.RISE.value:
                rise_run += 1
                spike_run = 0
            else:
                spike_run = 0
                rise_run = 0

            if spike_run >= 3 or rise_run >= 4:
                s_idx = int(sh.get("shot_index", idx))
                issues.append(
                    DiagnosticIssue(
                        code="COGNITIVE_FATIGUE",
                        severity="warning",
                        shot_index=s_idx,
                        message=f"Sustained tension streak ({'3+ Spikes' if spike_run >= 3 else '4+ Rises'}) without a relief breather at shot {s_idx}.",
                        auto_fix_hint="Insert Frank Daniel rhythmic contrast (Plateau + Wide Shot).",
                    )
                )
                if auto_heal:
                    neuro["emotional_curve_state"] = EmotionalCurveState.PLATEAU.value
                    neuro["camera_framing"] = CameraFraming.WIDE_SHOT.value
                    neuro["temporal_stretching"] = 1.0
                    meta["retention_and_neurocognition"] = neuro
                    seq_m = meta.get("sequence_metadata") or {}
                    seq_m["has_relief_beat"] = True
                    meta["sequence_metadata"] = seq_m
                    sh["narrative_meta"] = meta
                    auto_fixes.append(f"Shot {s_idx} converted into a Plateau/Wide relief breather.")
                spike_run = 0
                rise_run = 0

        # 4. Hitchcock Dramatic Irony / McKee Gap presence across multi-shot narrative
        if len(shots) >= 4:
            has_tension_meta = False
            for sh in shots:
                beat_m = (sh.get("narrative_meta") or {}).get("narrative_beat") or {}
                if beat_m.get("dramatic_irony") or str(beat_m.get("expectation_gap") or "").strip():
                    has_tension_meta = True
                    break
            if not has_tension_meta:
                issues.append(
                    DiagnosticIssue(
                        code="DRAMATIC_IRONY_MISSING",
                        severity="info",
                        shot_index=None,
                        message="No explicit Hitchcock dramatic_irony or McKee expectation_gap tagged across shots.",
                        auto_fix_hint="Populate audience_knowledge or expectation_gap on key conflict shots.",
                    )
                )

        # 5. Orphan Chekhov Plants
        if blueprint and blueprint.plants_payoffs:
            for item in blueprint.plants_payoffs:
                if item.payoff_shot_idx is None:
                    issues.append(
                        DiagnosticIssue(
                            code="ORPHAN_PLANT",
                            severity="warning",
                            shot_index=item.planted_shot_idx,
                            message=f"Plant '{item.plant_id}' ({item.prop_or_detail}) planted at shot {item.planted_shot_idx} has no payoff shot.",
                            auto_fix_hint="Assign payoff_shot_idx before Finale.",
                        )
                    )

        score = 100
        for issue in issues:
            if issue.severity == "error":
                score -= 25
            elif issue.severity == "warning":
                score -= 8
            else:
                score -= 2
        score = max(0, min(100, score))
        passed = not any(i.severity == "error" for i in issues)

        return DiagnosticReport(
            passed=passed,
            score=score,
            issues=issues,
            auto_fixes_applied=auto_fixes,
        )

#!/usr/bin/env python3
"""
build_hybrid_voice_pool.py
==========================
Tags approved base voice clones in registry.json and builds 10 permanent,
clean Turkish hybrid (melez) voice clones (7 male + 3 female) via SLERP on
Chatterbox T3 & S3Gen speaker embeddings.

Strict exclusions: vc_1792868444, vc_alienes_kayit3_hybrid, vc_alienes_rvc,
and BLOCKED_COPYRIGHT_CLONE_IDS are never referenced or mixed.
"""

import json
import sys
from pathlib import Path

import soundfile as sf
import torch
import torch.nn.functional as F

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(PROJECT_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))

from src.chatterbox_generator import ChatterboxAudioGenerator
from src.voice_clone_manager import (
    BANNED_CLONE_IDS,
    BLOCKED_COPYRIGHT_CLONE_IDS,
    CLONES_DIR,
    VoiceCloneManager,
)

BASE_TAG_SPECS = {
    "vc_1796243800": {
        "gender": "male",
        "tags": ["male", "tr_clean", "hero_lead"],
        "description": "Temiz Türkçe erkek ana karakter sesi (Yapildi 1)",
    },
    "vc_1796243880": {
        "gender": "male",
        "tags": ["male", "tr_clean", "antagonist_rival"],
        "description": "Temiz Türkçe erkek rakip/saha ajanı sesi (Erkek_2)",
    },
    "vc_1796244111": {
        "gender": "male",
        "tags": ["male", "tr_clean", "authority"],
        "description": "Temiz Türkçe erkek otoriter/konsey sesi (Erkek_4)",
    },
    "vc_1796244160": {
        "gender": "male",
        "tags": ["male", "tr_clean", "elder_warm"],
        "description": "Temiz Türkçe olgun/tecrübeli erkek sesi (Erkek_5)",
    },
    "vc_1796157431": {
        "gender": "female",
        "tags": ["female", "tr_clean", "lead_female"],
        "description": "Temiz Türkçe kadın başrol sesi (kadin-1)",
    },
    "vc_1796157884": {
        "gender": "female",
        "tags": ["female", "tr_clean", "secondary_female"],
        "description": "Temiz Türkçe kadın karakter sesi (kadin-3)",
    },
    "vc_1796157722": {
        "gender": "female",
        "tags": ["female", "foreign_accent_tr", "en_native"],
        "description": "Türkçede yabancı aksanlı karakterler ve İngilizce roller için (kadin-2)",
        "note": "Türkçede yabancı aksanlı karakterler için",
    },
}

HYBRID_SPECS = [
    {
        "clone_id": "vc_hybrid_tr_m1",
        "name": "Melez Erkek 1 (Yapildi1×Erkek2)",
        "sources": [("vc_1796243800", 0.55), ("vc_1796243880", 0.45)],
        "gender": "male",
        "tags": ["male", "tr_clean", "hybrid"],
    },
    {
        "clone_id": "vc_hybrid_tr_m2",
        "name": "Melez Erkek 2 (Yapildi1×Erkek4)",
        "sources": [("vc_1796243800", 0.55), ("vc_1796244111", 0.45)],
        "gender": "male",
        "tags": ["male", "tr_clean", "hybrid"],
    },
    {
        "clone_id": "vc_hybrid_tr_m3",
        "name": "Melez Erkek 3 (Yapildi1×Erkek5)",
        "sources": [("vc_1796243800", 0.55), ("vc_1796244160", 0.45)],
        "gender": "male",
        "tags": ["male", "tr_clean", "hybrid"],
    },
    {
        "clone_id": "vc_hybrid_tr_m4",
        "name": "Melez Erkek 4 (Erkek2×Erkek4)",
        "sources": [("vc_1796243880", 0.50), ("vc_1796244111", 0.50)],
        "gender": "male",
        "tags": ["male", "tr_clean", "hybrid"],
    },
    {
        "clone_id": "vc_hybrid_tr_m5",
        "name": "Melez Erkek 5 (Erkek2×Erkek5)",
        "sources": [("vc_1796243880", 0.50), ("vc_1796244160", 0.50)],
        "gender": "male",
        "tags": ["male", "tr_clean", "hybrid"],
    },
    {
        "clone_id": "vc_hybrid_tr_m6",
        "name": "Melez Erkek 6 (Erkek4×Erkek5)",
        "sources": [("vc_1796244111", 0.50), ("vc_1796244160", 0.50)],
        "gender": "male",
        "tags": ["male", "tr_clean", "hybrid", "council_boss"],
    },
    {
        "clone_id": "vc_hybrid_tr_m7",
        "name": "Melez Erkek 7 (Yapildi1×Erkek4×Erkek5)",
        "sources": [("vc_1796243800", 0.34), ("vc_1796244111", 0.33), ("vc_1796244160", 0.33)],
        "gender": "male",
        "tags": ["male", "tr_clean", "hybrid", "trio"],
    },
    {
        "clone_id": "vc_hybrid_tr_f1",
        "name": "Melez Kadın 1 (Kadin1×Kadin3 70/30)",
        "sources": [("vc_1796157431", 0.70), ("vc_1796157884", 0.30)],
        "gender": "female",
        "tags": ["female", "tr_clean", "hybrid"],
    },
    {
        "clone_id": "vc_hybrid_tr_f2",
        "name": "Melez Kadın 2 (Kadin1×Kadin3 50/50)",
        "sources": [("vc_1796157431", 0.50), ("vc_1796157884", 0.50)],
        "gender": "female",
        "tags": ["female", "tr_clean", "hybrid"],
    },
    {
        "clone_id": "vc_hybrid_tr_f3",
        "name": "Melez Kadın 3 (Kadin1×Kadin3 30/70)",
        "sources": [("vc_1796157431", 0.30), ("vc_1796157884", 0.70)],
        "gender": "female",
        "tags": ["female", "tr_clean", "hybrid"],
    },
]


def main():
    mgr = VoiceCloneManager()
    gen = ChatterboxAudioGenerator()

    print("=== 1. Temel Onaylı Klonlar Etiketleniyor ===")
    for cid, fields in BASE_TAG_SPECS.items():
        res = mgr.tag_clone_metadata(cid, **fields)
        assert res is not None, f"Base clone missing from registry: {cid}"
        print(f"  ✓ {cid} ({res['name']}): tags={fields['tags']}")

    print("\n=== 2. 10 Kalıcı Türkçe Melez (Hybrid) Ses Üretiliyor ===")
    forbidden = BANNED_CLONE_IDS | BLOCKED_COPYRIGHT_CLONE_IDS
    for spec in HYBRID_SPECS:
        cid = spec["clone_id"]
        for src_id, _ in spec["sources"]:
            assert src_id not in forbidden, f"Forbidden clone referenced: {src_id}"
            assert src_id != "vc_1796157722", "Foreign-accented kadin-2 must NOT be blended into clean TR hybrids!"

        entry = mgr.create_hybrid_clone(
            clone_id=cid,
            name=spec["name"],
            sources=spec["sources"],
            gender=spec["gender"],
            tags=spec["tags"],
            overwrite=False,
            generator=gen,
        )
        print(f"  ✓ {cid}: {entry['name']} | dur={entry['audio_duration_sec']}s | pt={entry['voice_pt_path']}")

    print("\n=== 3. Doğrulama & Vektör Benzerliği Kontrolü ===")
    embs = {}
    for spec in HYBRID_SPECS:
        cid = spec["clone_id"]
        cdir = CLONES_DIR / cid
        pt_p = cdir / "voice.pt"
        wav_p = cdir / "voice.wav"
        prev_p = cdir / "preview.wav"
        assert pt_p.exists() and pt_p.stat().st_size > 1000, f"Missing/empty pt: {pt_p}"
        assert wav_p.exists() and sf.info(str(wav_p)).duration > 2.0, f"Invalid wav duration: {wav_p}"
        assert prev_p.exists() and sf.info(str(prev_p)).duration > 2.0, f"Invalid preview duration: {prev_p}"

        payload = torch.load(str(pt_p), map_location="cpu", weights_only=True)
        t3_emb = payload["t3"]["speaker_emb"].float().reshape(-1)
        gen_emb = payload["gen"]["embedding"].float().reshape(-1)
        assert t3_emb.numel() == 256, f"Bad t3 emb shape: {t3_emb.shape}"
        assert gen_emb.numel() == 192, f"Bad gen emb shape: {gen_emb.shape}"
        embs[cid] = (t3_emb, gen_emb)

        # Verify distinct from each parent
        for src_id, _ in spec["sources"]:
            p_pt = torch.load(str(CLONES_DIR / src_id / "voice.pt"), map_location="cpu", weights_only=True)
            p_t3 = p_pt["t3"]["speaker_emb"].float().reshape(-1)
            cos = float(F.cosine_similarity(t3_emb.unsqueeze(0), p_t3.unsqueeze(0)).item())
            assert cos < 0.995, f"{cid} too close to parent {src_id}: cos={cos:.4f}"

    # Verify pairwise distinctness among all hybrids
    cids = list(embs.keys())
    max_pair_cos = 0.0
    for i in range(len(cids)):
        for j in range(i + 1, len(cids)):
            cos = float(F.cosine_similarity(embs[cids[i]][0].unsqueeze(0), embs[cids[j]][0].unsqueeze(0)).item())
            max_pair_cos = max(max_pair_cos, cos)
            assert cos < 0.995, f"Pair {cids[i]} vs {cids[j]} nearly identical: cos={cos:.4f}"

    reg = json.loads((CLONES_DIR / "registry.json").read_text(encoding="utf-8"))
    print(f"  ✓ Registry total clones: {len(reg['clones'])} | Max hybrid-pair T3 cosine sim: {max_pair_cos:.4f}")
    print("[HYBRID_POOL_OK] Tüm 10 melez ses ve 7 temel etiket doğrulandı!")


if __name__ == "__main__":
    main()

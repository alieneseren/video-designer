"""
City Director Compiler for Master 3D City Studio (`city_studio_lib` + `master_city.blend`).
Translates Gemini's concise `# CITY_DIRECTOR_JSON` screenplay into an AST-safe
Blender 5.0.1 Python script with anti-clone citizens, professions, vehicles,
Capybluh-style camera cuts (`whip_zoom_face`), Meme/City SFX, and local NVIDIA ARDY motion.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


VALID_ZONES = (
    "main_street",
    "cafe_corner",
    "market_plaza",
    "city_park",
    "civic_center",
    "apartment_interior",
    "office_interior",
    "classroom_interior",
    "gaming_room",
    "corner_store",
)
VALID_TIME_OF_DAY = ("day", "sunset", "night")
VALID_SHOT_STYLES = (
    "wide_establishing",
    "two_shot",
    "over_shoulder",
    "whip_zoom_face",
    "reaction_closeup",
    "tracking_follow",
    "sky_follow",
    "hero_drop_cam",
)


def is_city_director_payload(raw_text: Optional[str]) -> bool:
    """Returns True if `raw_text` carries a `# CITY_DIRECTOR_JSON` screenplay or valid city JSON."""
    s = (raw_text or "").strip()
    if not s:
        return False
    if re.search(r"^\s*#\s*CITY_DIRECTOR_JSON\b", s, re.IGNORECASE | re.MULTILINE):
        return True
    if s.startswith("{") and ('"zone"' in s or '"cast"' in s) and '"beats"' in s:
        return True
    return False


def extract_city_director_json(raw_text: Optional[str]) -> Optional[Dict[str, Any]]:
    """Extracts structured screenplay dict from `# CITY_DIRECTOR_JSON` or raw JSON fence."""
    if not raw_text:
        return None
    s = raw_text.strip()
    # Strip `# CITY_DIRECTOR_JSON` header if present
    cleaned = re.sub(r"^\s*#\s*CITY_DIRECTOR_JSON\s*", "", s, count=1, flags=re.IGNORECASE).strip()
    # Extract fenced json block if wrapped
    fence = re.search(r"```(?:json|city-director-json)?\s*\r?\n([\s\S]*?)```", cleaned, re.IGNORECASE)
    if fence and fence.group(1):
        cleaned = fence.group(1).strip()

    start_idx = cleaned.find("{")
    end_idx = cleaned.rfind("}")
    if start_idx >= 0 and end_idx > start_idx:
        cand = cleaned[start_idx : end_idx + 1]
        try:
            parsed = json.loads(cand)
            if isinstance(parsed, dict) and ("beats" in parsed or "cast" in parsed or "zone" in parsed):
                return parsed
        except Exception:
            return None
    return None


def validate_city_director_spec(spec: Dict[str, Any]) -> Dict[str, Any]:
    """Normalizes and clamps a Gemini `# CITY_DIRECTOR_JSON` spec into guaranteed-safe fields."""
    data = dict(spec or {})
    zone = str(data.get("zone") or "main_street").strip().lower()
    if zone not in VALID_ZONES:
        zone = "main_street"

    tod = str(data.get("time_of_day") or "day").strip().lower()
    if tod not in VALID_TIME_OF_DAY:
        tod = "day"

    cast_raw = list(data.get("cast") or [])
    if not cast_raw:
        cast_raw = [
            {"id": "hero", "name": "Can", "role": "hero", "archetype": "adult_man"},
            {"id": "partner", "name": "Mehmet", "role": "citizen", "archetype": "adult_man"},
        ]

    clean_cast: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, c in enumerate(cast_raw[:8]):
        if not isinstance(c, dict):
            continue
        cid = re.sub(r"[^a-zA-Z0-9_]", "_", str(c.get("id") or f"char_{idx + 1}")).strip("_") or f"char_{idx + 1}"
        if cid in seen_ids:
            cid = f"{cid}_{idx + 1}"
        seen_ids.add(cid)
        clean_cast.append({
            "id": cid,
            "name": str(c.get("name") or cid.title())[:24],
            "role": str(c.get("role") or ("hero" if cid == "hero" else "citizen")),
            "archetype": str(c.get("archetype") or "adult_man"),
            "profession": c.get("profession"),
            "gender": str(c.get("gender") or "male"),
            "shirt_hex": c.get("shirt_hex"),
            "pants_hex": c.get("pants_hex"),
            "hair_hex": c.get("hair_hex"),
            "hair_style": c.get("hair_style"),
            "outfit_style": c.get("outfit_style"),
            "glasses": c.get("glasses"),
            "shades": c.get("shades"),
            "slot": int(c.get("slot", idx)) if c.get("slot") is not None else idx,
        })

    clean_vehicles: List[Dict[str, Any]] = []
    for idx, v in enumerate((data.get("vehicles") or [])[:5]):
        if not isinstance(v, dict):
            continue
        clean_vehicles.append({
            "kind": str(v.get("kind") or "sedan"),
            "lane": "west" if str(v.get("lane") or "east").lower() == "west" else "east",
            "color_hex": v.get("color_hex"),
            "t_start": float(v.get("t_start", idx * 0.2)),
            "t_end": float(v.get("t_end", 1.0)),
            "honk_at": v.get("honk_at"),
            "siren": bool(v.get("siren", str(v.get("kind") or "").lower() in ("police_car", "ambulance"))),
        })

    clean_beats: List[Dict[str, Any]] = []
    for idx, b in enumerate((data.get("beats") or [])[:12]):
        if not isinstance(b, dict):
            continue
        t0 = max(0.0, min(0.95, float(b.get("t_start", idx * 0.25))))
        t1 = max(t0 + 0.08, min(1.0, float(b.get("t_end", min(1.0, t0 + 0.25)))))
        shot = str(b.get("shot") or ("wide_establishing" if idx == 0 else "two_shot")).strip().lower()
        if shot not in VALID_SHOT_STYLES:
            shot = "two_shot"
        clean_beats.append({
            "t_start": round(t0, 3),
            "t_end": round(t1, 3),
            "actor": str(b.get("actor") or clean_cast[0]["id"]),
            "action": str(b.get("action") or "idle_talk"),
            "expr": b.get("expr"),
            "target": b.get("target"),
            "shot": shot,
            "focus_actor": str(b.get("focus_actor") or b.get("actor") or clean_cast[0]["id"]),
            "sign_text": b.get("sign_text"),
            "hand_item": b.get("hand_item"),
            "screen_text": b.get("screen_text"),
            "sfx": b.get("sfx"),
            "start_offset": b.get("start_offset"),
            "end_offset": b.get("end_offset"),
        })
    if not clean_beats:
        lead_id = clean_cast[0]["id"]
        clean_beats = [
            {"t_start": 0.0, "t_end": 0.45, "actor": lead_id, "action": "walk", "shot": "wide_establishing", "focus_actor": lead_id},
            {"t_start": 0.45, "t_end": 0.78, "actor": lead_id, "action": "face_check", "shot": "whip_zoom_face", "focus_actor": lead_id, "sfx": "vine_boom"},
            {"t_start": 0.78, "t_end": 1.0, "actor": lead_id, "action": "stare_deadpan", "shot": "reaction_closeup", "focus_actor": lead_id},
        ]

    return {
        "zone": zone,
        "time_of_day": tod,
        "voiceText": str(data.get("voiceText") or "").strip(),
        "title": str(data.get("title") or "").strip(),
        "description": str(data.get("description") or "").strip(),
        "tags": list(data.get("tags") or []),
        "cast": clean_cast,
        "vehicles": clean_vehicles,
        "beats": clean_beats,
        "ambient_crowd": int(max(0, min(4, int(data.get("ambient_crowd", 2))))),
    }


def compile_city_director_to_bpy(
    spec: Dict[str, Any],
    master_city_blend: Optional[Path] = None,
) -> str:
    """
    Compiles normalized City Director screenplay JSON into a clean, AST-safe
    Blender 5.0.1 Python script that opens `master_city.blend` (or builds on the fly),
    spawns anti-clone citizens/professions/vehicles, applies ARDY + Capybluh shots,
    and prints `[ARDY-USED]` telemetry for backend `meta.json`.
    """
    cfg = validate_city_director_spec(spec)
    zone = cfg["zone"]
    tod = cfg["time_of_day"]
    blend_str = str(master_city_blend) if (master_city_blend and Path(master_city_blend).exists()) else ""

    cfg_literal = json.dumps(cfg, ensure_ascii=False)
    blend_literal = json.dumps(blend_str, ensure_ascii=False)

    lines = [
        "# BLENDER_SCENE_CODE",
        "import json",
        "import math",
        "import bpy",
        "import story_studio_lib as studio",
        "import city_studio_lib as city",
        "",
        f"_CFG = json.loads({cfg_literal!r})",
        f"_MASTER_BLEND = {blend_literal!r}",
        "",
        "if _MASTER_BLEND:",
        "    try:",
        "        bpy.ops.wm.open_mainfile(filepath=_MASTER_BLEND)",
        "    except Exception:",
        "        city.build_master_city(time_of_day=_CFG['time_of_day'])",
        "else:",
        "    city.build_master_city(time_of_day=_CFG['time_of_day'])",
        "",
        f"_zinfo = city.CITY_ZONES.get(_CFG['zone'], city.CITY_ZONES['main_street'])",
        "_zc = _zinfo['center']",
        "_gz = float(_zinfo.get('ground_z', _zc[2]))",
        "city.set_city_lighting(mode=_CFG['time_of_day'], focus_pos=_zc)",
        "",
        "_factory = city.CitizenFactory(seed=abs(hash(_CFG['zone'])) % 99991 + 101)",
        "_chars = {}",
        "_slots = _zinfo.get('slots', [_zc])",
        "for _ci, _cd in enumerate(_CFG['cast']):",
        "    _slot_idx = int(_cd.get('slot', _ci)) % len(_slots)",
        "    _sp = _slots[_slot_idx]",
        "    _ch = _factory.spawn(",
        "        name=_cd['name'],",
        "        role=_cd.get('role', 'citizen'),",
        "        archetype=_cd.get('archetype', 'adult_man'),",
        "        profession=_cd.get('profession'),",
        "        gender=_cd.get('gender', 'male'),",
        "        location=_sp,",
        "        shirt_hex=_cd.get('shirt_hex'),",
        "        pants_hex=_cd.get('pants_hex'),",
        "        hair_hex=_cd.get('hair_hex'),",
        "        hair_style=_cd.get('hair_style'),",
        "        outfit_style=_cd.get('outfit_style'),",
        "        glasses=_cd.get('glasses'),",
        "        shades=_cd.get('shades'),",
        "    )",
        "    _chars[_cd['id']] = _ch",
        "",
        "# Spawn ambient passersby in outdoor districts so the city feels alive",
        "_amb_archs = ('child_boy', 'child_girl', 'adult_woman', 'elder_man', 'elder_woman')",
        "_amb_profs = ('courier', 'police', 'barista', 'shopkeeper')",
        "_ambient_chars = []",
        "_INDOOR_ZONES = ('apartment_interior', 'office_interior', 'classroom_interior', 'gaming_room', 'corner_store')",
        "if _CFG['zone'] not in _INDOOR_ZONES:",
        "    for _ai in range(int(_CFG.get('ambient_crowd', 2))):",
        "        _ax0 = _zc[0] + (-6.5 if _ai % 2 == 0 else 6.5)",
        "        _ax1 = _zc[0] + (5.8 if _ai % 2 == 0 else -5.8)",
        "        _ay = _zc[1] + 1.05 + (_ai % 2) * 0.55",
        "        _ac = _factory.spawn(",
        "            name=f'Vatandas_Arka_{_ai + 1}',",
        "            archetype=_amb_archs[_ai % len(_amb_archs)],",
        "            profession=_amb_profs[_ai % len(_amb_profs)] if _ai % 2 == 1 else None,",
        "            gender='female' if _ai % 2 == 0 else 'male',",
        "            location=(_ax0, _ay, _gz),",
        "        )",
        "        studio.walk_character_path(_ac, start_xy=(_ax0, _ay), end_xy=(_ax1, _ay), start_frame=1, end_frame=TOTAL_FRAMES, fps=FPS, turn_to_target=None, use_ardy=True, ardy_clip='walk_right')",
        "        studio.add_character_blink_and_breath(_ac, start_frame=1, end_frame=TOTAL_FRAMES, fps=FPS)",
        "        _ambient_chars.append(_ac)",
        "",
        "# Animated Road Vehicles (outdoor districts only)",
        "if 'interior' not in _CFG['zone']:",
        "    for _vi, _vd in enumerate(_CFG.get('vehicles') or []):",
        "        _lane = _vd.get('lane', 'east')",
        "        _ly = float(_zinfo.get('road_y_west' if _lane == 'west' else 'road_y_east', -1.75))",
        "        _sx = _zc[0] + (-18.0 if _lane == 'east' else 18.0)",
        "        _ex = _zc[0] + (18.0 if _lane == 'east' else -18.0)",
        "        _vh = city.spawn_city_vehicle(name=f'Arac_{_vi + 1}', kind=_vd.get('kind', 'sedan'), color_hex=_vd.get('color_hex'), location=(_sx, _ly, 0.0), yaw_deg=(0.0 if _lane == 'east' else 180.0))",
        "        _vf0 = max(1, int(round(float(_vd.get('t_start', 0.0)) * TOTAL_FRAMES)))",
        "        _vf1 = max(_vf0 + 6, min(TOTAL_FRAMES, int(round(float(_vd.get('t_end', 1.0)) * TOTAL_FRAMES))))",
        "        _honk_f = int(round(float(_vd['honk_at']) * TOTAL_FRAMES)) if _vd.get('honk_at') is not None else None",
        "        city.animate_vehicle_path(_vh, (_sx, _ly), (_ex, _ly), start_frame=_vf0, end_frame=_vf1, fps=FPS, honk_frame=_honk_f, siren=bool(_vd.get('siren')), sfx_events=SFX_EVENTS)",
        "",
        "# Execute Story / Comedy Beats & Collect Multi-Shot Cameras",
        "_cam_shots = []",
        "for _bi, _bt in enumerate(_CFG['beats']):",
        "    _f0 = max(1, int(round(float(_bt['t_start']) * TOTAL_FRAMES)) + (1 if _bi > 0 else 0))",
        "    _f1 = max(_f0 + 4, min(TOTAL_FRAMES, int(round(float(_bt['t_end']) * TOTAL_FRAMES))))",
        "    _act_ch = _chars.get(_bt.get('actor')) or next(iter(_chars.values()))",
        "    _foc_ch = _chars.get(_bt.get('focus_actor')) or _act_ch",
        "    _cur_loc = _act_ch['root'].location",
        "    _tgt_pt = (_zc[0], _zc[1] - 4.5)",
        "    if _bt.get('target') and _bt['target'] in _chars:",
        "        _tc = _chars[_bt['target']]['root'].location",
        "        _tgt_pt = (float(_tc.x), float(_tc.y))",
        "    _s_xy = (_zc[0] + float(_bt['start_offset'][0]), _zc[1] + float(_bt['start_offset'][1])) if isinstance(_bt.get('start_offset'), (list, tuple)) and len(_bt['start_offset']) >= 2 else (float(_cur_loc.x), float(_cur_loc.y))",
        "    _e_xy = (_zc[0] + float(_bt['end_offset'][0]), _zc[1] + float(_bt['end_offset'][1])) if isinstance(_bt.get('end_offset'), (list, tuple)) and len(_bt['end_offset']) >= 2 else (float(_cur_loc.x), float(_cur_loc.y))",
        "    city.perform_city_action(",
        "        _act_ch,",
        "        action=_bt.get('action', 'idle_talk'),",
        "        start_frame=_f0,",
        "        end_frame=_f1,",
        "        fps=FPS,",
        "        start_xy=_s_xy,",
        "        end_xy=_e_xy,",
        "        target_xy=_tgt_pt,",
        "        sfx_events=SFX_EVENTS,",
        "        hand_item=_bt.get('hand_item'),",
        "        screen_text=_bt.get('screen_text'),",
        "    )",
        "    if _bt.get('expr'):",
        "        studio.set_character_expression(_act_ch, str(_bt['expr']), _f0)",
        "    if _bt.get('sfx'):",
        "        SFX_EVENTS.append({'t': round(_f0 / float(FPS), 3), 'type': str(_bt['sfx'])})",
        "    if _bt.get('sign_text'):",
        "        _floc = _foc_ch['root'].location",
        "        _panel_obj = studio.make_emissive_text_panel(f'MesajBalon_{_bi}', str(_bt['sign_text']), width=1.45, height=0.45, bg_hex='#0f172a', fg_hex='#fde68a', accent_hex='#38bdf8', location=(float(_floc.x), float(_floc.y) + 0.35, _gz + 2.45), emission=2.6)",
        "        if _f0 > 1:",
        "            _panel_obj.scale = (0.001, 0.001, 0.001)",
        "            _panel_obj.keyframe_insert(data_path='scale', frame=1)",
        "            _panel_obj.keyframe_insert(data_path='scale', frame=_f0 - 1)",
        "        _panel_obj.scale = (1.0, 1.0, 1.0)",
        "        _panel_obj.keyframe_insert(data_path='scale', frame=_f0)",
        "        _panel_obj.keyframe_insert(data_path='scale', frame=_f1)",
        "        if _f1 < TOTAL_FRAMES:",
        "            _panel_obj.scale = (0.001, 0.001, 0.001)",
        "            _panel_obj.keyframe_insert(data_path='scale', frame=_f1 + 1)",
        "    _fl = _foc_ch['root'].location",
        "    _fz = float(_fl.z)",
        "    _sh_kind = _bt.get('shot', 'two_shot')",
        "    if _sh_kind == 'wide_establishing':",
        "        _cam_shots.append({'start_frame': _f0, 'end_frame': _f1, 'loc_start': _zinfo['cam_wide'], 'loc_end': (_zinfo['cam_wide'][0] + 0.4, _zinfo['cam_wide'][1] + 0.9, _zinfo['cam_wide'][2] - 0.15), 'target_start': _zinfo['target_wide'], 'target_end': _zinfo['target_wide'], 'lens_start': 28.0, 'lens_end': 34.0, 'fstop': 4.5, 'focus_obj': _foc_ch['head']})",
        "    elif _sh_kind == 'whip_zoom_face':",
        "        _cam_shots.append({'start_frame': _f0, 'end_frame': _f1, 'loc_start': (float(_fl.x) + 0.35, float(_fl.y) - 3.0, _fz + 1.68), 'loc_end': (float(_fl.x) + 0.10, float(_fl.y) - 1.75, _fz + 1.72), 'target_start': (float(_fl.x), float(_fl.y), _fz + 1.64), 'target_end': (float(_fl.x), float(_fl.y), _fz + 1.70), 'lens_start': 34.0, 'lens_end': 64.0, 'fstop': 2.6, 'focus_obj': _foc_ch['head'], 'shake_frame': _f0 + 3})",
        "    elif _sh_kind == 'reaction_closeup':",
        "        _cam_shots.append({'start_frame': _f0, 'end_frame': _f1, 'loc_start': (float(_fl.x) - 0.18, float(_fl.y) - 2.15, _fz + 1.70), 'loc_end': (float(_fl.x) - 0.08, float(_fl.y) - 1.90, _fz + 1.72), 'target_start': (float(_fl.x), float(_fl.y), _fz + 1.68), 'target_end': (float(_fl.x), float(_fl.y), _fz + 1.70), 'lens_start': 46.0, 'lens_end': 56.0, 'fstop': 2.6, 'focus_obj': _foc_ch['head']})",
        "    elif _sh_kind == 'over_shoulder':",
        "        _dx_aim = max(-0.45, min(0.45, (_tgt_pt[0] - float(_fl.x)) * 0.22))",
        "        _cam_shots.append({'start_frame': _f0, 'end_frame': _f1, 'loc_start': (float(_fl.x) - 0.55, float(_fl.y) - 2.65, _fz + 1.68), 'loc_end': (float(_fl.x) - 0.38, float(_fl.y) - 2.40, _fz + 1.66), 'target_start': (float(_fl.x) + _dx_aim, float(_fl.y), _fz + 1.52), 'target_end': (float(_fl.x) + _dx_aim, float(_fl.y), _fz + 1.54), 'lens_start': 36.0, 'lens_end': 42.0, 'fstop': 3.2, 'focus_obj': _foc_ch['head']})",
        "    elif _sh_kind == 'sky_follow':",
        "        _cam_shots.append({'start_frame': _f0, 'end_frame': _f1, 'loc_start': (float(_fl.x) - 0.35, float(_fl.y) - 3.80, _gz + 1.65), 'loc_end': (float(_fl.x) + 0.15, float(_fl.y) - 4.60, _gz + 2.40), 'target_start': (float(_fl.x), float(_fl.y), _gz + 1.45), 'target_end': (float(_fl.x), float(_fl.y), max(_gz + 2.20, _fz + 0.80)), 'lens_start': 28.0, 'lens_end': 24.0, 'fstop': 4.0, 'focus_obj': _foc_ch['head']})",
        "    elif _sh_kind == 'hero_drop_cam':",
        "        _cam_shots.append({'start_frame': _f0, 'end_frame': _f1, 'loc_start': (float(_fl.x) + 0.25, float(_fl.y) - 3.50, _gz + 1.90), 'loc_end': (float(_fl.x) - 0.15, float(_fl.y) - 2.65, _gz + 1.45), 'target_start': (float(_fl.x), float(_fl.y), _gz + 3.40), 'target_end': (float(_fl.x), float(_fl.y), _gz + 1.15), 'lens_start': 30.0, 'lens_end': 36.0, 'fstop': 3.5, 'focus_obj': _foc_ch['head'], 'shake_frame': _f0 + 10})",
        "    else:",
        "        _cam_shots.append({'start_frame': _f0, 'end_frame': _f1, 'loc_start': (_zc[0] - 0.35, _zc[1] - 3.65, _gz + 1.62), 'loc_end': (_zc[0] + 0.25, _zc[1] - 3.35, _gz + 1.56), 'target_start': (_zc[0], _zc[1], _gz + 1.32), 'target_end': (_zc[0], _zc[1], _gz + 1.35), 'lens_start': 32.0, 'lens_end': 38.0, 'fstop': 3.5, 'focus_obj': _foc_ch['head']})",
        "",
        "for _ch_item in _chars.values():",
        "    studio.add_character_blink_and_breath(_ch_item, start_frame=1, end_frame=TOTAL_FRAMES, fps=FPS)",
        "",
        "studio.setup_camera_cuts(_cam_shots, fps=FPS, sfx_events=SFX_EVENTS)",
        "_all_ardy_used = []",
        "for _o_ch in list(_chars.values()) + list(_ambient_chars):",
        "    for _aclip in _o_ch.get('_ardy_clips_used', []):",
        "        if _aclip not in _all_ardy_used:",
        "            _all_ardy_used.append(_aclip)",
        "print('[ARDY-USED] ' + json.dumps(_all_ardy_used))",
    ]
    return "\n".join(lines) + "\n"

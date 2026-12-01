"""
Persistent Master 3D City Studio, Anti-Clone Citizen/Profession Factory,
Animated Vehicles, and @capybluh-style Comedic Choreography Engine for Blender 5.0.1.
Zero external assets or PIL required; packs pure-NumPy textures cleanly into `master_city.blend`.
"""

from __future__ import annotations

import math
import random
from typing import Any, Dict, List, Optional, Sequence, Tuple

try:
    import bpy  # type: ignore
    from mathutils import Euler, Vector  # type: ignore
except ImportError:  # pragma: no cover - pure-Python unit tests run outside Blender
    bpy = None  # type: ignore
    Euler = None  # type: ignore
    Vector = None  # type: ignore

import story_studio_lib as studio


CITY_ZONES: Dict[str, Dict[str, Any]] = {
    "main_street": {
        "label": "Ana Cadde & Yaya Geçidi",
        "center": (0.0, 4.95, 0.14),
        "ground_z": 0.14,
        "road_y_east": -1.75,
        "road_y_west": 1.75,
        "slots": [(-1.6, 4.85, 0.14), (1.6, 4.85, 0.14), (-3.8, 5.0, 0.14), (3.8, 5.0, 0.14), (0.0, 5.5, 0.14)],
        "cam_wide": (0.0, -6.2, 2.20),
        "target_wide": (0.0, 4.9, 1.35),
        "cam_close_y": 2.1,
    },
    "cafe_corner": {
        "label": "Köşe Kafe & Pastane",
        "center": (14.0, 5.2, 0.14),
        "ground_z": 0.14,
        "road_y_east": -1.75,
        "road_y_west": 1.75,
        "slots": [(12.6, 5.1, 0.14), (15.4, 5.1, 0.14), (14.0, 5.7, 0.14), (10.5, 4.8, 0.14), (17.2, 4.8, 0.14)],
        "cam_wide": (14.0, -5.8, 2.15),
        "target_wide": (14.0, 5.4, 1.40),
        "cam_close_y": 2.2,
    },
    "market_plaza": {
        "label": "Süpermarket & Manav Meydanı",
        "center": (-14.0, 5.2, 0.14),
        "ground_z": 0.14,
        "road_y_east": -1.75,
        "road_y_west": 1.75,
        "slots": [(-15.3, 5.1, 0.14), (-12.7, 5.1, 0.14), (-14.0, 5.6, 0.14), (-17.5, 4.9, 0.14), (-10.6, 4.9, 0.14)],
        "cam_wide": (-14.0, -5.8, 2.15),
        "target_wide": (-14.0, 5.4, 1.40),
        "cam_close_y": 2.2,
    },
    "city_park": {
        "label": "Şehir Parkı & Çeşme",
        "center": (28.0, 5.6, 0.14),
        "ground_z": 0.14,
        "road_y_east": -1.75,
        "road_y_west": 1.75,
        "slots": [(26.5, 5.3, 0.14), (29.5, 5.3, 0.14), (28.0, 6.2, 0.14), (24.5, 5.0, 0.14), (31.5, 5.0, 0.14)],
        "cam_wide": (28.0, -5.6, 2.25),
        "target_wide": (28.0, 6.2, 1.45),
        "cam_close_y": 2.4,
    },
    "civic_center": {
        "label": "Polis Karakolu & Hastane",
        "center": (-28.0, 5.3, 0.14),
        "ground_z": 0.14,
        "road_y_east": -1.75,
        "road_y_west": 1.75,
        "slots": [(-29.5, 5.0, 0.14), (-26.5, 5.0, 0.14), (-28.0, 5.7, 0.14), (-32.0, 5.0, 0.14), (-24.0, 5.0, 0.14)],
        "cam_wide": (-28.0, -6.0, 2.25),
        "target_wide": (-28.0, 5.6, 1.45),
        "cam_close_y": 2.2,
    },
    "apartment_interior": {
        "label": "Ev / Daire İçi",
        "center": (70.0, 0.0, 0.0),
        "ground_z": 0.0,
        "slots": [(69.1, 0.4, 0.0), (70.8, 0.4, 0.0), (70.0, -0.3, 0.0), (68.6, 1.2, 0.0)],
        "cam_wide": (70.0, -3.35, 1.55),
        "target_wide": (70.0, 0.5, 1.22),
        "cam_close_y": -2.4,
    },
    "office_interior": {
        "label": "Modern Ofis İçi",
        "center": (90.0, 0.0, 0.0),
        "ground_z": 0.0,
        "slots": [(89.0, 0.3, 0.0), (91.0, 0.3, 0.0), (90.0, -0.3, 0.0), (88.6, 1.1, 0.0)],
        "cam_wide": (90.0, -3.55, 1.65),
        "target_wide": (90.0, 0.6, 1.28),
        "cam_close_y": -2.4,
    },
    "classroom_interior": {
        "label": "Okul Sınıfı İçi",
        "center": (110.0, 0.0, 0.0),
        "ground_z": 0.0,
        "slots": [(109.1, 0.5, 0.0), (110.9, 0.5, 0.0), (110.0, -0.2, 0.0), (108.5, -0.8, 0.0)],
        "cam_wide": (110.0, -3.65, 1.68),
        "target_wide": (110.0, 0.8, 1.32),
        "cam_close_y": -2.4,
    },
    "gaming_room": {
        "label": "Oyun Odası & Konsol Köşesi",
        "center": (130.0, 0.0, 0.0),
        "ground_z": 0.0,
        "slots": [(130.05, 0.18, 0.0), (132.45, 2.25, 0.0), (128.45, 0.85, 0.0), (130.0, -0.65, 0.0)],
        "cam_wide": (129.85, -3.45, 1.48),
        "target_wide": (130.25, 1.45, 1.05),
        "cam_close_y": -2.15,
    },
    "corner_store": {
        "label": "Köşe Market & Kasa",
        "center": (150.0, 0.0, 0.0),
        "ground_z": 0.0,
        "slots": [(148.9, 0.25, 0.0), (151.35, 1.45, 0.0), (150.25, -0.35, 0.0), (147.85, -0.40, 0.0)],
        "cam_wide": (149.85, -3.55, 1.54),
        "target_wide": (150.35, 1.15, 1.15),
        "cam_close_y": -2.20,
    },
}


AGE_GENDER_ARCHETYPES: Dict[str, Dict[str, Any]] = {
    "child_boy": {"height_scale": 0.73, "hair_styles": ("short_bangs", "cap"), "outfits": ("tshirt", "hoodie"), "glasses_p": 0.15, "prop": "bag"},
    "child_girl": {"height_scale": 0.71, "hair_styles": ("ponytail", "bob", "long"), "outfits": ("tshirt", "hoodie"), "glasses_p": 0.12, "prop": "bag"},
    "adult_man": {"height_scale": 1.02, "hair_styles": ("short_bangs", "cap", "bald"), "outfits": ("hoodie", "shirt_tie", "tshirt", "coat"), "glasses_p": 0.25, "prop": None},
    "adult_woman": {"height_scale": 0.95, "hair_styles": ("long", "bob", "ponytail"), "outfits": ("coat", "hoodie", "tshirt", "shirt_tie"), "glasses_p": 0.22, "prop": "bag"},
    "elder_man": {"height_scale": 0.92, "hair_styles": ("short_bangs", "bald"), "outfits": ("coat", "shirt_tie"), "glasses_p": 0.85, "hair_hex": "#cbd5e1", "beard": True, "prop": None},
    "elder_woman": {"height_scale": 0.89, "hair_styles": ("bob", "ponytail"), "outfits": ("coat", "hoodie"), "glasses_p": 0.75, "hair_hex": "#e2e8f0", "prop": "bag"},
}


PROFESSION_SPECS: Dict[str, Dict[str, Any]] = {
    "police": {"label": "Polis Memuru", "shirt": "#1d3b6b", "pants": "#111827", "outfit": "shirt_tie", "tie": "#0f172a", "hat": "police_cap", "badge": "#fbbf24", "prop": None},
    "doctor": {"label": "Doktor", "shirt": "#f8fafc", "pants": "#1e3a5f", "outfit": "coat", "badge": "#38bdf8", "glasses": True, "prop": "book"},
    "nurse": {"label": "Hemşire", "shirt": "#0d9488", "pants": "#115e59", "outfit": "tshirt", "badge": "#f8fafc", "prop": "book"},
    "chef": {"label": "Aşçı", "shirt": "#f8fafc", "pants": "#1e293b", "outfit": "coat", "tie": "#ef4444", "hat": "chef_toque", "prop": None},
    "barista": {"label": "Barista", "shirt": "#78350f", "pants": "#1c1917", "outfit": "tshirt", "badge": "#fde68a", "prop": "coffee"},
    "firefighter": {"label": "İtfaiyeci", "shirt": "#b91c1c", "pants": "#7f1d1d", "outfit": "coat", "badge": "#facc15", "hat": "helmet_yellow", "prop": None},
    "courier": {"label": "Kurye", "shirt": "#ea580c", "pants": "#1f2937", "outfit": "hoodie", "hat": "cap", "prop": "bag"},
    "teacher": {"label": "Öğretmen", "shirt": "#7e22ce", "pants": "#1e293b", "outfit": "coat", "glasses": True, "prop": "book"},
    "office": {"label": "Ofis Çalışanı", "shirt": "#334155", "pants": "#0f172a", "outfit": "shirt_tie", "tie": "#dc2626", "prop": "bag"},
    "mechanic": {"label": "Tamirci", "shirt": "#1d4ed8", "pants": "#1e3a8a", "outfit": "tshirt", "hat": "cap", "badge": "#94a3b8", "prop": None},
    "shopkeeper": {"label": "Esnaf / Manav", "shirt": "#cbd5e1", "pants": "#1e293b", "outfit": "shirt_tie", "tie": "#1d4ed8", "glasses": True, "badge": None, "prop": None},
}


VEHICLE_KINDS: Tuple[str, ...] = (
    "sedan", "taxi", "police_car", "ambulance", "truck", "delivery_van", "city_bus", "scooter",
    "armored_van", "convertible", "pickup",
)


SKIN_TONES: Tuple[str, ...] = (
    "#f3c6a0", "#eac096", "#ddb089", "#c68b59", "#fde2c8", "#a96e44", "#f0c8a8", "#8d5524",
)
HAIR_COLORS: Tuple[str, ...] = (
    "#1e1b2e", "#3b2314", "#6b3e26", "#b45309", "#d97706", "#facc15",
    "#7f1d1d", "#0f172a", "#475569", "#94a3b8", "#ec4899", "#2563eb",
)
SHIRT_COLORS: Tuple[str, ...] = (
    "#ef4444", "#f97316", "#eab308", "#22c55e", "#10b981", "#06b6d4",
    "#3b82f6", "#6366f1", "#a855f7", "#ec4899", "#f43f5e", "#14b8a6",
    "#84cc16", "#f59e0b", "#0ea5e9", "#be123c", "#0f766e", "#7c3aed",
)
PANTS_COLORS: Tuple[str, ...] = (
    "#1e293b", "#0f172a", "#1e3a5f", "#374151", "#3f2e21", "#312e81",
)
CAR_COLORS: Tuple[str, ...] = (
    "#dc2626", "#2563eb", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#e2e8f0",
)


def _create_tv_mascot_led_material(name: str, expr: str = "normal") -> Any:
    """Pure-NumPy 256x176 glowing electric-cyan LED facial screen shader for Retro Mini-TV mascot."""
    W, H = 256, 176
    np = studio.np
    buf = np.zeros((H, W, 4), dtype=np.float32)
    buf[:, :, 0] = 0.025
    buf[:, :, 1] = 0.075
    buf[:, :, 2] = 0.165
    buf[:, :, 3] = 1.0

    cyan = (0.22, 0.96, 1.0, 1.0)
    cyan_dim = (0.09, 0.45, 0.62, 1.0)
    navy = (0.025, 0.075, 0.165, 1.0)
    ek = (expr or "normal").strip().lower()

    # Subtle scanlines for crisp CRT feel
    buf[::4, :, :3] *= 0.86

    eye_y = 104
    eye_dx = 46
    mouth_y = 48

    for side in (-1, 1):
        ex = W // 2 + side * eye_dx
        if ek in ("deadpan", "blink", "closed_annoyed", "sleepy"):
            studio._draw_aa_curve_np(buf, [(ex - 20, eye_y), (ex + 20, eye_y)], 7.5 if ek == "deadpan" else 6.0, cyan)
            if ek == "closed_annoyed":
                studio._draw_aa_curve_np(buf, [(ex - 20, eye_y + 18), (ex + 20, eye_y + 18)], 5.0, cyan)
        elif ek in ("happy", "excited"):
            pts = [(ex - 20 + k * 4.0, eye_y - 4 + 13 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
            studio._draw_aa_curve_np(buf, pts, 7.5, cyan)
        elif ek in ("shocked", "surprised", "panic"):
            studio._draw_aa_circle_np(buf, ex, eye_y + 2, 22, cyan)
            studio._draw_aa_circle_np(buf, ex, eye_y + 2, 13, navy)
            studio._draw_aa_circle_np(buf, ex, eye_y + 2, 5.5, cyan)
        elif ek == "sus_squint":
            if side < 0:
                studio._draw_aa_curve_np(buf, [(ex - 20, eye_y - 2), (ex + 20, eye_y - 2)], 7.0, cyan)
            else:
                studio._draw_aa_circle_np(buf, ex, eye_y + 2, 15, cyan)
                studio._draw_aa_circle_np(buf, ex, eye_y + 2, 7, navy)
            studio._draw_aa_curve_np(buf, [(ex - 18, eye_y + 20), (ex + 18, eye_y + 16 + side * 6)], 5.5, cyan)
        elif ek == "angry":
            studio._draw_aa_circle_np(buf, ex, eye_y, 13, cyan)
            studio._draw_aa_curve_np(buf, [(ex - 20, eye_y + 16 - side * 8), (ex + 20, eye_y + 16 + side * 8)], 6.5, cyan)
        elif ek == "cool":
            studio._draw_aa_curve_np(buf, [(ex - 22, eye_y + 4), (ex + 22, eye_y + 4)], 9.0, cyan)
        elif ek == "smug":
            studio._draw_aa_curve_np(buf, [(ex - 18, eye_y + 2), (ex + 18, eye_y + 2)], 7.5, cyan)
            studio._draw_aa_curve_np(buf, [(ex - 18, eye_y + 18 + side * 5), (ex + 18, eye_y + 18 - side * 4)], 5.0, cyan)
        else:
            studio._draw_aa_circle_np(buf, ex, eye_y + 2, 15, cyan)
            studio._draw_aa_circle_np(buf, ex - 4, eye_y + 6, 4.5, (0.85, 1.0, 1.0, 1.0))

    if ek in ("shocked", "surprised", "panic"):
        studio._draw_aa_circle_np(buf, W // 2, mouth_y, 18, cyan)
        studio._draw_aa_circle_np(buf, W // 2, mouth_y, 11, navy)
    elif ek in ("deadpan", "blink", "closed_annoyed", "sleepy"):
        studio._draw_aa_curve_np(buf, [(W // 2 - 28, mouth_y + 2), (W // 2 + 28, mouth_y + 2)], 6.8, cyan)
    elif ek in ("smug", "cool", "sus_squint"):
        studio._draw_aa_curve_np(buf, [(W // 2 - 22, mouth_y), (W // 2 + 6, mouth_y), (W // 2 + 26, mouth_y + 10)], 6.8, cyan)
    elif ek in ("happy", "excited"):
        pts = [(W // 2 - 26 + k * 5.2, mouth_y + 8 - 16 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
        studio._draw_aa_curve_np(buf, pts, 7.2, cyan)
    elif ek in ("angry", "sad"):
        pts = [(W // 2 - 24 + k * 4.8, mouth_y - 4 + 12 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
        studio._draw_aa_curve_np(buf, pts, 6.8, cyan)
    else:
        pts = [(W // 2 - 22 + k * 4.4, mouth_y + 4 - 8 * math.sin((k / 10.0) * math.pi)) for k in range(11)]
        studio._draw_aa_curve_np(buf, pts, 6.5, cyan)

    # Subtle glowing side edge accent dots
    studio._draw_aa_circle_np(buf, 16, 16, 4, cyan_dim)
    studio._draw_aa_circle_np(buf, W - 16, 16, 4, cyan_dim)

    img = studio._pack_numpy_rgba_image(name, buf)
    mat = bpy.data.materials.new(name=f"{name}_LEDMat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new(type="ShaderNodeBsdfPrincipled")
    studio._set_bsdf_input(bsdf, ("Roughness",), 0.16)
    studio._set_bsdf_input(bsdf, ("Emission Strength",), 2.35)
    tex = nt.nodes.new(type="ShaderNodeTexImage")
    tex.image = img
    tex.extension = "CLIP"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    em_in = bsdf.inputs.get("Emission Color") or bsdf.inputs.get("Emission")
    if em_in is not None:
        nt.links.new(tex.outputs["Color"], em_in)
    return mat


class CitizenFactory:
    """
    Spawns Hero + diverse Child / Adult / Elder Male & Female citizens & 10+ Professions
    while strictly tracking `(hair_style, hair_hex, shirt_hex)` signatures so NO two
    characters in the same scene look like identical clones.
    """

    def __init__(self, seed: int = 2026) -> None:
        self.rng = random.Random(seed)
        self.used_signatures: set[Tuple[str, str, str]] = set()
        self.used_shirts: set[str] = set()

    def _pick_unique_palette(
        self,
        hair_choices: Sequence[str],
        outfit_choices: Sequence[str],
        forced_hair_hex: Optional[str] = None,
        forced_shirt_hex: Optional[str] = None,
    ) -> Tuple[str, str, str, str, str, str]:
        skin = self.rng.choice(SKIN_TONES)
        pants = self.rng.choice(PANTS_COLORS)
        for _ in range(36):
            hs = self.rng.choice(hair_choices)
            hc = forced_hair_hex or self.rng.choice(HAIR_COLORS)
            sc = forced_shirt_hex or self.rng.choice([c for c in SHIRT_COLORS if c not in self.used_shirts] or SHIRT_COLORS)
            sig = (hs, hc.lower(), sc.lower())
            if sig not in self.used_signatures:
                self.used_signatures.add(sig)
                self.used_shirts.add(sc.lower())
                oc = self.rng.choice(outfit_choices)
                return hs, hc, sc, pants, skin, oc
        hs = hair_choices[0]
        hc = forced_hair_hex or self.rng.choice(HAIR_COLORS)
        sc = forced_shirt_hex or self.rng.choice(SHIRT_COLORS)
        oc = outfit_choices[0]
        return hs, hc, sc, pants, skin, oc

    def spawn(
        self,
        name: str = "Vatandas",
        role: str = "citizen",
        archetype: str = "adult_man",
        profession: Optional[str] = None,
        gender: str = "male",
        location: Tuple[float, float, float] = (0.0, 4.95, 0.14),
        shirt_hex: Optional[str] = None,
        pants_hex: Optional[str] = None,
        hair_hex: Optional[str] = None,
        hair_style: Optional[str] = None,
        outfit_style: Optional[str] = None,
        glasses: Optional[bool] = None,
        shades: Optional[bool] = None,
        expr: str = "normal",
        collection: Any = None,
    ) -> Dict[str, Any]:
        col = collection or studio._ensure_collection("Sehir_Karakterler")
        prof_key = (profession or "").strip().lower()
        arch_key = (archetype or "adult_man").strip().lower()
        g_female = str(gender or "").strip().lower().startswith(("f", "k", "w")) or ("woman" in arch_key or "girl" in arch_key)

        extra_hat: Optional[str] = None
        extra_badge: Optional[str] = None
        add_beard = False
        tie_hex: Optional[str] = None
        default_prop: Optional[str] = None

        if role == "tv_mascot":
            hs = "bald"
            hc = "#1e293b"
            sc = shirt_hex or "#1d4ed8"
            pc = pants_hex or "#65a30d"
            skin = "#f8fafc"
            oc = outfit_style or "hoodie"
            use_glasses = False
            height_sc = 1.00
            self.used_signatures.add((hs, hc.lower(), sc.lower()))
            self.used_shirts.add(sc.lower())
        elif role == "hero":
            hs = hair_style or "short_bangs"
            hc = hair_hex or "#1e1b2e"
            sc = shirt_hex or "#2563eb"
            pc = pants_hex or "#0f172a"
            skin = "#f3c6a0"
            oc = outfit_style or "hoodie"
            use_glasses = bool(glasses) if glasses is not None else False
            height_sc = 1.00
            self.used_signatures.add((hs, hc.lower(), sc.lower()))
            self.used_shirts.add(sc.lower())
        elif role == "superhero":
            hs = hair_style or "short_bangs"
            hc = hair_hex or "#1e1b2e"
            sc = shirt_hex or "#1d4ed8"
            pc = "#0f172a"
            skin = "#f3c6a0"
            oc = outfit_style or "tshirt"
            use_glasses = bool(glasses) if glasses is not None else False
            height_sc = 1.02
            self.used_signatures.add((hs, hc.lower(), sc.lower()))
            self.used_shirts.add(sc.lower())
        elif prof_key and prof_key in PROFESSION_SPECS:
            ps = PROFESSION_SPECS[prof_key]
            h_pool = ("long", "bob", "ponytail") if g_female else ("short_bangs", "bald")
            hs_auto, hc_auto, _, _, skin, _ = self._pick_unique_palette(h_pool, (ps["outfit"],), forced_hair_hex=hair_hex, forced_shirt_hex=ps["shirt"])
            hs = hair_style or ("cap" if ps.get("hat") == "cap" else hs_auto)
            hc = hair_hex or hc_auto
            sc = shirt_hex or ps["shirt"]
            pc = ps["pants"]
            oc = outfit_style or ps["outfit"]
            tie_hex = ps.get("tie")
            extra_hat = ps.get("hat")
            extra_badge = ps.get("badge")
            default_prop = ps.get("prop")
            use_glasses = bool(glasses) if glasses is not None else bool(ps.get("glasses", False))
            height_sc = 0.95 if g_female else 1.03
        else:
            aspec = AGE_GENDER_ARCHETYPES.get(arch_key, AGE_GENDER_ARCHETYPES["adult_man"])
            hs, hc, sc, pc, skin, oc = self._pick_unique_palette(
                aspec["hair_styles"],
                aspec["outfits"],
                forced_hair_hex=hair_hex or aspec.get("hair_hex"),
                forced_shirt_hex=shirt_hex,
            )
            if hair_style:
                hs = hair_style
            if outfit_style:
                oc = outfit_style
            use_glasses = bool(glasses) if glasses is not None else (self.rng.random() < float(aspec.get("glasses_p", 0.2)))
            height_sc = float(aspec["height_scale"])
            add_beard = bool(aspec.get("beard", False))
            default_prop = aspec.get("prop")

        char_dict = studio.create_blocky_cartoon_character(
            name=name,
            location=location,
            shirt_hex=sc,
            pants_hex=pc,
            skin_hex=skin,
            hair_hex=hc,
            tie_hex=tie_hex,
            glasses=use_glasses,
            expr=expr,
            collection=col,
            hair_style=hs,
            outfit_style=oc,
            height_scale=height_sc,
        )
        char_dict["ground_z"] = float(location[2])
        char_dict["archetype"] = arch_key
        char_dict["profession"] = prof_key or None

        head = char_dict["head"]
        torso = char_dict["torso"]
        if extra_hat == "police_cap":
            m_cap = studio.make_textured_material(f"{name}_PolisSapka", "#172554", roughness=0.45)
            m_trim = studio.make_textured_material(f"{name}_PolisSim", "#fbbf24", roughness=0.25, metallic=0.8)
            studio.add_beveled_box(f"{name}_PolisSapkaTac", (0.56, 0.56, 0.14), (0.0, 0.0, 0.57), m_cap, bevel_width=0.025, parent=head, collection=col)
            studio.add_beveled_box(f"{name}_PolisSapkaSiper", (0.52, 0.22, 0.035), (0.0, -0.32, 0.49), m_cap, bevel_width=0.01, rotation=(0.15, 0.0, 0.0), parent=head, collection=col)
            studio.add_beveled_box(f"{name}_PolisSapkaRozet", (0.10, 0.03, 0.10), (0.0, -0.29, 0.58), m_trim, bevel_width=0.008, parent=head, collection=col)
        elif extra_hat == "chef_toque":
            m_chef = studio.make_textured_material(f"{name}_AsciSapka", "#f8fafc", roughness=0.65)
            studio.add_beveled_cylinder(f"{name}_AsciBant", radius1=0.27, radius2=0.27, depth=0.12, segments=16, location=(0.0, 0.0, 0.58), mat=m_chef, parent=head, collection=col, bevel_width=0.01)
            studio.add_beveled_cylinder(f"{name}_AsciPuf", radius1=0.31, radius2=0.29, depth=0.26, segments=16, location=(0.0, 0.0, 0.74), mat=m_chef, parent=head, collection=col, bevel_width=0.025)
        elif extra_hat == "helmet_yellow":
            m_hel = studio.make_textured_material(f"{name}_Kask", "#facc15", roughness=0.30)
            studio.add_beveled_box(f"{name}_KaskTac", (0.58, 0.62, 0.20), (0.0, 0.02, 0.56), m_hel, bevel_width=0.045, parent=head, collection=col)

        if extra_badge:
            m_bg = studio.make_textured_material(f"{name}_Rozet", extra_badge, roughness=0.30, metallic=0.65)
            studio.add_beveled_box(f"{name}_RozetArm", (0.11, 0.03, 0.12), (-0.16, -0.185, 0.50), m_bg, bevel_width=0.006, parent=torso, collection=col)

        if add_beard:
            m_br = studio.make_textured_material(f"{name}_Sakal", "#cbd5e1", roughness=0.72)
            studio.add_beveled_box(f"{name}_Biyik", (0.24, 0.05, 0.055), (0.0, -0.255, 0.145), m_br, bevel_width=0.014, parent=head, collection=col)

        if prof_key == "shopkeeper":
            # Sculpted brown shopkeeper bib apron + twin chest/waist straps + 2 front pockets
            m_apr = studio.make_textured_material(f"{name}_OnlukMat", "#b45309", roughness=0.78, bump_strength=0.08)
            m_pkt = studio.make_textured_material(f"{name}_OnlukCep", "#92400e", roughness=0.82)
            studio.add_beveled_box(f"{name}_OnlukBib", (0.44, 0.045, 0.50), (0.0, -0.186, 0.31), m_apr, bevel_width=0.012, parent=torso, collection=col)
            for sx_st in (-0.14, 0.14):
                studio.add_beveled_box(f"{name}_OnlukAski_{sx_st}", (0.048, 0.045, 0.16), (sx_st, -0.185, 0.62), m_apr, bevel_width=0.008, parent=torso, collection=col)
                studio.add_beveled_box(f"{name}_OnlukCep_{sx_st}", (0.14, 0.032, 0.14), (sx_st * 0.85, -0.205, 0.22), m_pkt, bevel_width=0.006, parent=torso, collection=col)
            studio.add_beveled_box(f"{name}_OnlukKemer", (0.64, 0.36, 0.055), (0.0, 0.0, 0.32), m_apr, bevel_width=0.008, parent=torso, collection=col)

        if role == "superhero":
            m_cape = studio.make_textured_material(f"{name}_PelerinMat", "#dc2626", roughness=0.56)
            m_gold = studio.make_textured_material(f"{name}_HeroGold", "#facc15", roughness=0.25, metallic=0.78)
            m_emblem = studio.make_textured_material(f"{name}_HeroEmblem", "#38bdf8", roughness=0.16, emission=2.6)
            m_bolt = studio.make_textured_material(f"{name}_HeroBolt", "#fde047", roughness=0.18, emission=2.0)
            m_laser = studio.make_textured_material(f"{name}_LaserMat", "#ef4444", roughness=0.15, emission=10.0)
            m_eyeglow = studio.make_textured_material(f"{name}_EyeGlowMat", "#ff4500", roughness=0.12, emission=9.5)
            m_aura = studio.make_textured_material(f"{name}_AuraMat", "#38bdf8", roughness=0.12, emission=6.0)

            cape_pivot = bpy.data.objects.new(f"{name}_CapePivot", None)
            cape_pivot.empty_display_type = "PLAIN_AXES"
            cape_pivot.empty_display_size = 0.08
            cape_pivot.parent = torso
            cape_pivot.location = (0.0, 0.19, 0.68)
            col.objects.link(cape_pivot)
            # Wide 3-panel flared cape so bright crimson wings frame shoulders/hips even from front view
            studio.add_beveled_box(f"{name}_Pelerin", (0.64, 0.045, 1.02), (0.0, 0.05, -0.46), m_cape, bevel_width=0.014, parent=cape_pivot, collection=col)
            studio.add_beveled_box(f"{name}_PelerinKanatL", (0.24, 0.045, 0.98), (-0.34, 0.03, -0.44), m_cape, bevel_width=0.014, rotation=(0.0, math.radians(-14.0), 0.0), parent=cape_pivot, collection=col)
            studio.add_beveled_box(f"{name}_PelerinKanatR", (0.24, 0.045, 0.98), (0.34, 0.03, -0.44), m_cape, bevel_width=0.014, rotation=(0.0, math.radians(14.0), 0.0), parent=cape_pivot, collection=col)
            studio.add_beveled_box(f"{name}_PelerinOmuz", (0.74, 0.34, 0.12), (0.0, 0.04, 0.70), m_cape, bevel_width=0.025, parent=torso, collection=col)
            studio.add_beveled_box(f"{name}_PelerinYaka", (0.50, 0.30, 0.07), (0.0, 0.02, 0.73), m_gold, bevel_width=0.014, parent=torso, collection=col)
            studio.add_beveled_box(f"{name}_HeroKemer", (0.58, 0.35, 0.10), (0.0, 0.0, 0.12), m_gold, bevel_width=0.014, parent=torso, collection=col)
            studio.add_beveled_box(f"{name}_HeroKalkanDis", (0.24, 0.04, 0.24), (0.0, -0.182, 0.44), m_gold, bevel_width=0.012, rotation=(0.0, math.radians(45.0), 0.0), parent=torso, collection=col)
            studio.add_beveled_box(f"{name}_HeroAmblem", (0.17, 0.045, 0.17), (0.0, -0.188, 0.44), m_emblem, bevel_width=0.010, rotation=(0.0, math.radians(45.0), 0.0), parent=torso, collection=col)
            studio.add_beveled_box(f"{name}_HeroSimsek", (0.055, 0.05, 0.14), (0.0, -0.194, 0.44), m_bolt, bevel_width=0.008, rotation=(0.0, math.radians(22.0), 0.0), parent=torso, collection=col)

            eye_glow_l = studio.add_beveled_box(f"{name}_EyeGlowL", (0.075, 0.04, 0.055), (-0.095, -0.265, 0.31), m_eyeglow, bevel_width=0.012, parent=head, collection=col)
            eye_glow_r = studio.add_beveled_box(f"{name}_EyeGlowR", (0.075, 0.04, 0.055), (0.095, -0.265, 0.31), m_eyeglow, bevel_width=0.012, parent=head, collection=col)
            laser_l = studio.add_beveled_box(f"{name}_LaserL", (0.045, 5.5, 0.045), (-0.095, -3.02, 0.31), m_laser, bevel_width=0.008, parent=head, collection=col)
            laser_r = studio.add_beveled_box(f"{name}_LaserR", (0.045, 5.5, 0.045), (0.095, -3.02, 0.31), m_laser, bevel_width=0.008, parent=head, collection=col)
            aura_ring = studio.add_beveled_cylinder(f"{name}_AuraRing", radius1=0.48, radius2=0.48, depth=0.05, segments=20, location=(0.0, 0.0, 0.05), mat=m_aura, parent=char_dict["root"], collection=col, bevel_width=0.01)
            for _fx_obj in (eye_glow_l, eye_glow_r, laser_l, laser_r, aura_ring):
                _fx_obj.scale = (0.001, 0.001, 0.001)
                _fx_obj.keyframe_insert(data_path="scale", frame=1)
            char_dict["cape_pivot"] = cape_pivot
            char_dict["eye_glow_l"] = eye_glow_l
            char_dict["eye_glow_r"] = eye_glow_r
            char_dict["laser_l"] = laser_l
            char_dict["laser_r"] = laser_r
            char_dict["aura_ring"] = aura_ring

        if role == "tv_mascot":
            # Replace human head cube & eyes with bespoke Retro CRT Mini-TV Monitor Head
            head.hide_render = True
            head.hide_viewport = True
            for obj_hide in list((char_dict.get("face_planes") or {}).values()):
                obj_hide.hide_render = True
                obj_hide.hide_viewport = True
            for ear_nm in (f"{name}_KulakSol", f"{name}_KulakSag", f"{name}_Boyun"):
                eo = bpy.data.objects.get(ear_nm)
                if eo is not None:
                    eo.hide_render = True
                    eo.hide_viewport = True

            m_crt_shell = studio.make_textured_material(f"{name}_CRTBezel", "#2b3444", roughness=0.42, bump_strength=0.04)
            m_crt_dark = studio.make_textured_material(f"{name}_CRTDark", "#0f172a", roughness=0.25)
            m_crt_back = studio.make_textured_material(f"{name}_CRTRear", "#1e293b", roughness=0.48)
            m_chrome = studio.make_textured_material(f"{name}_Chrome", "#e2e8f0", roughness=0.18, metallic=0.88)
            m_dial = studio.make_textured_material(f"{name}_Dial", "#0ea5e9", roughness=0.28, metallic=0.35)
            m_orb = studio.make_textured_material(f"{name}_AntOrb", "#22d3ee", roughness=0.12, emission=6.5)
            m_neck = studio.make_textured_material(f"{name}_TVNeck", "#0f172a", roughness=0.55)
            m_shade = studio.make_textured_material(f"{name}_ShadeMat", "#05070b", roughness=0.12, metallic=0.25)

            studio.add_beveled_cylinder(f"{name}_TVBoyun", 0.095, 0.105, 0.15, 16, (0.0, 0.0, 0.72), m_neck, parent=torso, collection=col, bevel_width=0.01)
            studio.add_beveled_box(f"{name}_CRTMain", (0.76, 0.44, 0.56), (0.0, -0.02, 0.30), m_crt_shell, bevel_width=0.055, segments=3, parent=head, collection=col)
            studio.add_beveled_box(f"{name}_CRTInnerFrame", (0.62, 0.06, 0.43), (0.0, -0.225, 0.30), m_crt_dark, bevel_width=0.022, segments=2, parent=head, collection=col)
            studio.add_beveled_box(f"{name}_CRTRearTube", (0.50, 0.25, 0.38), (0.0, 0.23, 0.29), m_crt_back, bevel_width=0.045, segments=2, parent=head, collection=col)
            for vz in (0.21, 0.29, 0.37):
                studio.add_beveled_box(f"{name}_CRTVent_{vz}", (0.34, 0.03, 0.028), (0.0, 0.36, vz), m_crt_dark, bevel_width=0.005, parent=head, collection=col)
            for dz in (0.38, 0.24):
                studio.add_beveled_cylinder(f"{name}_TVDial_{dz}", 0.048, 0.048, 0.05, 16, (0.395, -0.10, dz), m_dial, rotation=(0.0, math.pi * 0.5, 0.0), parent=head, collection=col, bevel_width=0.006)
            for sz in (0.14, 0.175):
                studio.add_beveled_box(f"{name}_TVSpk_{sz}", (0.03, 0.14, 0.014), (0.382, -0.08, sz), m_crt_dark, parent=head, collection=col)

            # Antenna base dome + twin V-antennas + glowing electric-cyan orbs
            studio.add_beveled_cylinder(f"{name}_AntBase", 0.105, 0.075, 0.08, 16, (0.0, 0.0, 0.60), m_crt_back, parent=head, collection=col, bevel_width=0.015)
            for ant_tag, sgn in (("L", -1.0), ("R", 1.0)):
                ang = math.radians(26.0 * sgn)
                studio.add_beveled_cylinder(
                    f"{name}_AntRod_{ant_tag}", 0.015, 0.011, 0.38, 12,
                    (sgn * 0.11, 0.0, 0.77), m_chrome, rotation=(0.0, -ang, 0.0), parent=head, collection=col,
                )
                _add_cartoon_sphere(
                    f"{name}_AntOrb_{ant_tag}", 0.052, (sgn * 0.20, 0.0, 0.945), m_orb,
                    subdivisions=2, parent=head, collection=col,
                )

            # 3D Toggleable Black Cool Sunglasses on CRT Screen
            shades_pivot = bpy.data.objects.new(f"{name}_ShadesPivot", None)
            shades_pivot.empty_display_type = "PLAIN_AXES"
            shades_pivot.empty_display_size = 0.05
            shades_pivot.parent = head
            shades_pivot.location = (0.0, -0.268, 0.345)
            col.objects.link(shades_pivot)
            studio.add_beveled_box(f"{name}_ShadeBridge", (0.12, 0.036, 0.045), (0.0, 0.0, 0.015), m_shade, bevel_width=0.006, parent=shades_pivot, collection=col)
            for sx_sh, s_nm in ((-0.135, "L"), (0.135, "R")):
                studio.add_beveled_box(f"{name}_ShadeLens_{s_nm}", (0.21, 0.038, 0.115), (sx_sh, 0.0, 0.0), m_shade, bevel_width=0.012, parent=shades_pivot, collection=col)
            shades_on = bool(shades)
            for sh_ch in [shades_pivot] + list(shades_pivot.children):
                sh_ch.hide_render = not shades_on
                sh_ch.hide_viewport = not shades_on
                sh_ch.keyframe_insert(data_path="hide_render", frame=1)
                sh_ch.keyframe_insert(data_path="hide_viewport", frame=1)
            char_dict["tv_shades_pivot"] = shades_pivot
            char_dict["role"] = "tv_mascot"

            # Glowing Cyan LED Expression Screens (mapped seamlessly into char_dict['face_planes'])
            tv_exprs = (
                "normal", "blink", "closed_annoyed", "deadpan", "sus_squint",
                "smug", "happy", "excited", "shocked", "surprised", "panic", "angry", "cool", "sleepy",
            )
            eff_expr = expr if expr in tv_exprs else "normal"
            tv_planes: Dict[str, Any] = {}
            for tek in tv_exprs:
                bpy.ops.mesh.primitive_plane_add(
                    size=1.0,
                    location=(0.0, -0.256, 0.30),
                    rotation=(math.pi * 0.5, 0.0, 0.0),
                )
                tfp = bpy.context.active_object
                tfp.name = f"{name}_TVYuz_{tek}"
                tfp.scale = Vector((0.55, 0.37, 1.0))
                studio._link_to_collection(tfp, col)
                tfp.data.materials.append(_create_tv_mascot_led_material(f"{name}_TVLED_{tek}", expr=tek))
                bpy.context.view_layer.update()
                tfp.parent = head
                is_act = (tek == eff_expr)
                tfp.hide_render = not is_act
                tfp.hide_viewport = not is_act
                tfp.keyframe_insert(data_path="hide_render", frame=1)
                tfp.keyframe_insert(data_path="hide_viewport", frame=1)
                studio._set_constant_keyframes(tfp)
                tv_planes[tek] = tfp
            char_dict["face_planes"] = tv_planes
            char_dict["default_expr"] = eff_expr
            char_dict["_expr_timeline"] = [(1, eff_expr)]

        if default_prop in ("book", "bag", "coffee"):
            studio.attach_hand_prop(char_dict, kind=default_prop, hand="left")

        return char_dict


def spawn_city_vehicle(
    name: str = "Arac",
    kind: str = "sedan",
    color_hex: Optional[str] = None,
    location: Tuple[float, float, float] = (0.0, -1.75, 0.0),
    yaw_deg: float = 0.0,
    collection: Any = None,
) -> Dict[str, Any]:
    """
    Creates a chunky beveled Roblox/toy 3D vehicle ('sedan'|'taxi'|'police_car'|
    'ambulance'|'truck'|'delivery_van'|'city_bus'|'scooter') facing +X at yaw_deg=0.
    """
    col = collection or studio._ensure_collection("Sehir_Araclar")
    k = (kind or "sedan").strip().lower()
    root = bpy.data.objects.new(name, None)
    root.empty_display_type = "PLAIN_AXES"
    root.location = Vector(location)
    root.rotation_euler = Euler((0.0, 0.0, math.radians(float(yaw_deg))), "XYZ")
    bpy.context.scene.collection.objects.link(root)
    studio._link_to_collection(root, col)

    palette_map = {
        "taxi": "#facc15",
        "police_car": "#0f172a",
        "ambulance": "#f8fafc",
        "truck": "#b91c1c",
        "delivery_van": "#ea580c",
        "city_bus": "#0284c7",
        "scooter": "#ec4899",
    }
    paint = color_hex or palette_map.get(k) or random.Random(hash(name) & 0xFFFF).choice(CAR_COLORS)
    m_body = studio.make_textured_material(f"{name}_Body", paint, roughness=0.32, bump_strength=0.02, metallic=0.15)
    m_white = studio.make_textured_material(f"{name}_White", "#f8fafc", roughness=0.35, bump_strength=0.02)
    m_glass = studio.make_textured_material(f"{name}_Glass", "#1e293b", roughness=0.10, metallic=0.2)
    m_tire = studio.make_textured_material(f"{name}_Tire", "#111827", roughness=0.82, bump_strength=0.14)
    m_rim = studio.make_textured_material(f"{name}_Rim", "#e2e8f0", roughness=0.28, metallic=0.75)
    m_head = studio.make_textured_material(f"{name}_Headlight", "#fef08a", roughness=0.2, emission=3.8)
    m_tail = studio.make_textured_material(f"{name}_Taillight", "#ef4444", roughness=0.2, emission=2.8)

    wheels: List[Any] = []

    def _add_wheel(wx: float, wy: float, r: float = 0.34) -> None:
        w = studio.add_beveled_cylinder(
            f"{name}_Teker_{len(wheels)}", radius1=r, radius2=r, depth=0.22, segments=16,
            location=(wx, wy, r), mat=m_tire, rotation=(math.pi * 0.5, 0.0, 0.0),
            parent=root, collection=col, bevel_width=0.02,
        )
        studio.add_beveled_cylinder(
            f"{name}_Jant_{len(wheels)}", radius1=r * 0.52, radius2=r * 0.52, depth=0.23, segments=12,
            location=(0.0, 0.0, 0.0), mat=m_rim, parent=w, collection=col, bevel_width=0.008,
        )
        wheels.append(w)

    if k == "scooter":
        studio.add_beveled_box(f"{name}_Deck", (1.25, 0.34, 0.12), (0.0, 0.0, 0.28), m_body, bevel_width=0.02, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_Stem", (0.12, 0.14, 0.85), (0.48, 0.0, 0.72), m_rim, bevel_width=0.02, rotation=(0.0, -0.18, 0.0), parent=root, collection=col)
        studio.add_beveled_box(f"{name}_Handle", (0.10, 0.62, 0.08), (0.42, 0.0, 1.15), m_tire, bevel_width=0.02, parent=root, collection=col)
        _add_wheel(-0.48, 0.0, r=0.22)
        _add_wheel(0.48, 0.0, r=0.22)
        wheel_r = 0.22
    elif k == "city_bus":
        studio.add_beveled_box(f"{name}_BusGovde", (6.4, 2.05, 2.05), (0.0, 0.0, 1.38), m_body, bevel_width=0.08, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_BusTavan", (6.2, 1.95, 0.16), (0.0, 0.0, 2.45), m_white, bevel_width=0.04, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_BusCamOn", (0.12, 1.75, 0.85), (3.18, 0.0, 1.65), m_glass, bevel_width=0.02, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_BusCamYan", (5.4, 2.09, 0.72), (0.0, 0.0, 1.68), m_glass, bevel_width=0.02, parent=root, collection=col)
        for lx in (-2.0, 2.0):
            _add_wheel(lx, -0.98, r=0.40)
            _add_wheel(lx, 0.98, r=0.40)
        studio.add_beveled_box(f"{name}_FarL", (0.08, 0.28, 0.18), (3.21, -0.68, 0.72), m_head, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_FarR", (0.08, 0.28, 0.18), (3.21, 0.68, 0.72), m_head, parent=root, collection=col)
        wheel_r = 0.40
    elif k in ("truck", "delivery_van", "ambulance", "armored_van"):
        # Cab + rear box cargo/medical/armored unit
        cab_mat = studio.make_textured_material(f"{name}_ArmorCab", "#1e3a8a", roughness=0.42, metallic=0.25) if k == "armored_van" else m_body
        studio.add_beveled_box(f"{name}_Kabin", (1.65, 1.82, 1.35), (1.45, 0.0, 0.98), cab_mat, bevel_width=0.06, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_KabinCam", (0.15, 1.56, 0.65), (2.22, 0.0, 1.24), m_glass, bevel_width=0.02, parent=root, collection=col)
        if k == "armored_van":
            box_mat = studio.make_textured_material(f"{name}_ArmorBox", "#1e40af", roughness=0.45, metallic=0.22)
        else:
            box_mat = m_white if k == "ambulance" else studio.make_textured_material(f"{name}_Dorse", "#e2e8f0" if k == "truck" else paint, roughness=0.45)
        studio.add_beveled_box(f"{name}_Kasa", (2.95, 1.96, 1.72), (-0.95, 0.0, 1.24), box_mat, bevel_width=0.06, parent=root, collection=col)
        if k == "armored_van":
            studio.add_beveled_box(f"{name}_ArmorStripe", (2.85, 1.99, 0.14), (-0.95, 0.0, 1.05), m_white, bevel_width=0.01, parent=root, collection=col)
            studio.add_beveled_box(f"{name}_ArmorDoors", (0.06, 1.42, 1.35), (-2.44, 0.0, 1.18), m_rim, bevel_width=0.02, parent=root, collection=col)
        elif k == "ambulance":
            m_red = studio.make_textured_material(f"{name}_AmbRed", "#dc2626", roughness=0.35)
            m_blue = studio.make_textured_material(f"{name}_AmbBlue", "#2563eb", roughness=0.25, emission=3.6)
            for sy in (-0.99, 0.99):
                studio.add_beveled_box(f"{name}_ArtiV_{sy}", (0.20, 0.05, 0.66), (-0.95, sy, 1.35), m_red, parent=root, collection=col)
                studio.add_beveled_box(f"{name}_ArtiH_{sy}", (0.66, 0.05, 0.20), (-0.95, sy, 1.35), m_red, parent=root, collection=col)
            studio.add_beveled_box(f"{name}_CakarL", (0.28, 0.35, 0.16), (1.35, -0.38, 1.72), studio.make_textured_material(f"{name}_SirenR", "#ef4444", emission=4.2), parent=root, collection=col)
            studio.add_beveled_box(f"{name}_CakarR", (0.28, 0.35, 0.16), (1.35, 0.38, 1.72), m_blue, parent=root, collection=col)
        for lx in (-1.65, 1.45):
            _add_wheel(lx, -0.92, r=0.38)
            _add_wheel(lx, 0.92, r=0.38)
        studio.add_beveled_box(f"{name}_FarL", (0.08, 0.26, 0.18), (2.28, -0.62, 0.62), m_head, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_FarR", (0.08, 0.26, 0.18), (2.28, 0.62, 0.62), m_head, parent=root, collection=col)
        wheel_r = 0.38
    elif k == "convertible":
        # Open-top playful convertible (ideal for chaotic street crowd shots)
        m_conv = studio.make_textured_material(f"{name}_ConvBody", color_hex or "#d946ef", roughness=0.30, metallic=0.18)
        m_seat = studio.make_textured_material(f"{name}_Seat", "#1e293b", roughness=0.72)
        studio.add_beveled_box(f"{name}_Sase", (3.55, 1.78, 0.56), (0.0, 0.0, 0.54), m_conv, bevel_width=0.06, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_Kaput", (1.20, 1.66, 0.28), (1.12, 0.0, 0.80), m_conv, bevel_width=0.05, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_Windshield", (0.10, 1.54, 0.44), (0.58, 0.0, 1.06), m_glass, bevel_width=0.02, rotation=(0.0, -0.35, 0.0), parent=root, collection=col)
        studio.add_beveled_box(f"{name}_BenchF", (0.55, 1.42, 0.28), (0.05, 0.0, 0.68), m_seat, bevel_width=0.03, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_BenchR", (0.55, 1.42, 0.28), (-0.75, 0.0, 0.68), m_seat, bevel_width=0.03, parent=root, collection=col)
        for lx in (-1.05, 1.05):
            _add_wheel(lx, -0.86, r=0.33)
            _add_wheel(lx, 0.86, r=0.33)
        wheel_r = 0.33
    else:
        # sedan / taxi / police_car / pickup (with openable driver door pivot!)
        studio.add_beveled_box(f"{name}_Sase", (3.55, 1.72, 0.68), (0.0, 0.0, 0.62), m_body, bevel_width=0.07, parent=root, collection=col)
        cab_mat = m_white if k in ("police_car", "pickup") else m_body
        studio.add_beveled_box(f"{name}_Kabin", (1.92 if k != "pickup" else 1.45, 1.48, 0.62), (-0.15 if k != "pickup" else 0.15, 0.0, 1.22), cab_mat, bevel_width=0.06, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_CamOnArka", (1.96 if k != "pickup" else 1.48, 1.32, 0.44), (-0.15 if k != "pickup" else 0.15, 0.0, 1.24), m_glass, bevel_width=0.02, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_CamYan", (1.58 if k != "pickup" else 1.15, 1.52, 0.42), (-0.15 if k != "pickup" else 0.15, 0.0, 1.24), m_glass, bevel_width=0.02, parent=root, collection=col)
        door_piv = bpy.data.objects.new(f"{name}_DoorPivot", None)
        door_piv.empty_display_type = "PLAIN_AXES"
        door_piv.empty_display_size = 0.05
        door_piv.location = (0.45, 0.86, 0.62)
        door_piv.parent = root
        col.objects.link(door_piv)
        studio.add_beveled_box(f"{name}_DriverDoor", (0.95, 0.08, 0.56), (-0.45, 0.0, 0.02), cab_mat, bevel_width=0.02, parent=door_piv, collection=col)
        if k == "taxi":
            studio.make_emissive_text_panel(
                f"{name}_TaksiTepe", "TAXI", width=0.58, height=0.22,
                bg_hex="#111827", fg_hex="#facc15", accent_hex="#facc15",
                location=(-0.10, 0.0, 1.64), rotation=(math.pi * 0.5, 0.0, math.pi * 0.5),
                parent=root, collection=col, emission=3.0,
            )
        elif k == "police_car":
            studio.add_beveled_box(f"{name}_PolisKapi", (1.35, 1.75, 0.52), (-0.05, 0.0, 0.64), m_white, bevel_width=0.03, parent=root, collection=col)
            studio.add_beveled_box(f"{name}_CakarR", (0.24, 0.48, 0.15), (-0.15, -0.28, 1.58), studio.make_textured_material(f"{name}_PolR", "#ef4444", emission=4.6), parent=root, collection=col)
            studio.add_beveled_box(f"{name}_CakarB", (0.24, 0.48, 0.15), (-0.15, 0.28, 1.58), studio.make_textured_material(f"{name}_PolB", "#3b82f6", emission=4.6), parent=root, collection=col)
        studio.add_beveled_box(f"{name}_FarL", (0.08, 0.26, 0.16), (1.78, -0.56, 0.64), m_head, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_FarR", (0.08, 0.26, 0.16), (1.78, 0.56, 0.64), m_head, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_StopL", (0.08, 0.26, 0.16), (-1.78, -0.56, 0.64), m_tail, parent=root, collection=col)
        studio.add_beveled_box(f"{name}_StopR", (0.08, 0.26, 0.16), (-1.78, 0.56, 0.64), m_tail, parent=root, collection=col)
        for lx in (-1.05, 1.05):
            _add_wheel(lx, -0.84, r=0.33)
            _add_wheel(lx, 0.84, r=0.33)
        wheel_r = 0.33

    return {"name": name, "kind": k, "root": root, "wheels": wheels, "wheel_r": wheel_r, "door_pivot": locals().get("door_piv")}


def animate_vehicle_path(
    veh_dict: Dict[str, Any],
    start_xy: Tuple[float, float],
    end_xy: Tuple[float, float],
    start_frame: int = 1,
    end_frame: int = 120,
    fps: int = 24,
    honk_frame: Optional[int] = None,
    siren: bool = False,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
) -> None:
    """Drives vehicle cleanly along road heading, spins all wheels, and triggers horn/siren SFX."""
    root = veh_dict["root"]
    wheels = veh_dict.get("wheels") or []
    wheel_r = max(0.18, float(veh_dict.get("wheel_r") or 0.33))
    sx, sy = float(start_xy[0]), float(start_xy[1])
    ex, ey = float(end_xy[0]), float(end_xy[1])
    dx, dy = ex - sx, ey - sy
    yaw = math.atan2(dy, dx) if math.hypot(dx, dy) > 0.05 else float(root.rotation_euler.z)
    tot_dist = math.hypot(dx, dy)

    f0, f1 = int(start_frame), max(int(start_frame) + 2, int(end_frame))
    if honk_frame is not None and sfx_events is not None:
        sfx_events.append({"t": round(int(honk_frame) / float(fps), 3), "type": "car_horn"})
    if siren and sfx_events is not None:
        sfx_events.append({"t": round((f0 + 4) / float(fps), 3), "type": "police_siren"})

    step = 4
    frames_list = list(range(f0, f1 + 1, step))
    if frames_list[-1] != f1:
        frames_list.append(f1)
    for fr in frames_list:
        u = (fr - f0) / float(max(1, f1 - f0))
        eu = u * u * (3.0 - 2.0 * u)
        root.location = Vector((sx + dx * eu, sy + dy * eu, 0.0))
        root.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
        root.keyframe_insert(data_path="location", frame=fr)
        root.keyframe_insert(data_path="rotation_euler", frame=fr)
        spin = (tot_dist * eu) / wheel_r
        for w in wheels:
            w.rotation_euler = Euler((math.pi * 0.5, 0.0, -spin), "XYZ")
            w.keyframe_insert(data_path="rotation_euler", frame=fr)


def set_city_lighting(mode: str = "day", focus_pos: Tuple[float, float, float] = (0.0, 2.0, 1.2)) -> Any:
    """Applies physical Nishita daylight outdoors, or calibrated studio lights indoors / night / sunset + AgX."""
    m = (mode or "day").strip().lower()
    scene = bpy.context.scene
    col = studio._ensure_collection("Sehir_Isik")
    for obj in list(col.objects):
        if obj.type == "LIGHT":
            bpy.data.objects.remove(obj, do_unlink=True)

    is_indoor = abs(float(focus_pos[0])) >= 60.0
    world = scene.world or bpy.data.worlds.new("SehirWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new(type="ShaderNodeOutputWorld")
    bg = nt.nodes.new(type="ShaderNodeBackground")
    if m == "night":
        bg.inputs["Color"].default_value = (0.025, 0.045, 0.12, 1.0)
        bg.inputs["Strength"].default_value = 0.24
    elif m == "sunset":
        bg.inputs["Color"].default_value = (0.62, 0.34, 0.26, 1.0)
        bg.inputs["Strength"].default_value = 0.55
    else:
        # Clean natural daylight sky (soft Nishita dome if supported, smooth azure fallback)
        try:
            sky = nt.nodes.new(type="ShaderNodeTexSky")
            sky.sky_type = "NISHITA"
            sky.sun_disc = False
            sky.sun_elevation = math.radians(40.0)
            sky.sun_rotation = math.radians(-35.0)
            sky.air_density = 1.2
            sky.dust_density = 1.0
            bg.inputs["Strength"].default_value = 0.42
            nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
        except Exception:
            bg.inputs["Color"].default_value = (0.45, 0.72, 0.96, 1.0)
            bg.inputs["Strength"].default_value = 0.72
    if not bg.inputs["Color"].is_linked:
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    else:
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Base Contrast" if (m == "day" and not is_indoor) else "AgX - Medium High Contrast"
        scene.view_settings.exposure = 0.02 if (m == "day" and not is_indoor) else (0.18 if m == "night" else 0.08)
        if hasattr(scene, "eevee"):
            if hasattr(scene.eevee, "use_shadows"):
                scene.eevee.use_shadows = True
            if hasattr(scene.eevee, "use_gtao"):
                scene.eevee.use_gtao = True
    except Exception:
        pass

    # Sun directional light with soft shadows so ground shadows anchor characters cleanly
    sun_d = bpy.data.lights.new("Sehir_Gunes", type="SUN")
    sun_d.energy = 0.55 if m == "night" else (2.4 if m == "sunset" else 2.75)
    sun_d.angle = math.radians(8.5)
    sun_d.color = (0.55, 0.72, 1.0) if m == "night" else ((1.0, 0.68, 0.42) if m == "sunset" else (1.0, 0.97, 0.91))
    sun_o = bpy.data.objects.new("Sehir_Gunes", sun_d)
    sun_o.rotation_euler = Euler((math.radians(48 if m != "sunset" else 72), math.radians(18), math.radians(-38)), "XYZ")
    bpy.context.scene.collection.objects.link(sun_o)
    studio._link_to_collection(sun_o, col)

    # Indoors / night need 3-point bounce; daytime outdoors gets subtle sky bounce (no blown-out whitewash!)
    fx, fy, fz = focus_pos
    area_specs = (
        (("Sehir_RoomKey", 240.0 if m == "night" else 210.0, (1.0, 0.94, 0.86), 2.0, (fx - 1.8, fy - 3.2, fz + 2.5)),
         ("Sehir_RoomFill", 110.0, (0.76, 0.88, 1.0), 2.6, (fx + 2.4, fy - 2.8, fz + 2.2)),
         ("Sehir_RoomRim", 150.0, (1.0, 0.90, 0.72), 1.4, (fx + 0.8, fy + 2.8, fz + 2.6)))
        if (is_indoor or m == "night")
        else (("Sehir_SkyFill", 42.0, (0.78, 0.89, 1.0), 4.5, (fx + 2.5, fy - 4.0, fz + 5.2)),)
    )
    for lname, energy, clr, sz, loc in area_specs:
        lt = bpy.data.lights.new(lname, type="AREA")
        lt.energy = energy
        lt.color = clr
        lt.size = sz
        lo = bpy.data.objects.new(lname, lt)
        lo.location = Vector(loc)
        lo.rotation_euler = (Vector((fx, fy, fz)) - lo.location).to_track_quat("-Z", "Y").to_euler()
        bpy.context.scene.collection.objects.link(lo)
        studio._link_to_collection(lo, col)

    return col


def make_brick_material(
    name: str = "Sehir_Tugla",
    brick_hex: str = "#9e3f28",
    mortar_hex: str = "#d6cfc4",
    scale: float = 5.4,
) -> Any:
    """Pure Blender procedural Brick + Mortar + Bump shader (Zero external textures)."""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF") or nt.nodes.new(type="ShaderNodeBsdfPrincipled")
    studio._set_bsdf_input(bsdf, ("Roughness",), 0.78)
    studio._set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), 0.22)

    tc = nt.nodes.new(type="ShaderNodeTexCoord")
    sep = nt.nodes.new(type="ShaderNodeSeparateXYZ")
    add_xy = nt.nodes.new(type="ShaderNodeMath")
    add_xy.operation = "ADD"
    comb = nt.nodes.new(type="ShaderNodeCombineXYZ")
    brick = nt.nodes.new(type="ShaderNodeTexBrick")
    brick.offset = 0.5
    brick.squash = 1.0
    brick.inputs["Scale"].default_value = float(scale)
    brick.inputs["Mortar Size"].default_value = 0.025
    brick.inputs["Mortar Smooth"].default_value = 0.10
    brick.inputs["Brick Width"].default_value = 0.55
    brick.inputs["Row Height"].default_value = 0.24

    c1 = studio.hex_to_rgb(brick_hex, (0.62, 0.24, 0.16))
    c2 = (max(0.0, c1[0] * 0.76), max(0.0, c1[1] * 0.76), max(0.0, c1[2] * 0.76))
    cm = studio.hex_to_rgb(mortar_hex, (0.82, 0.80, 0.75))
    brick.inputs["Color1"].default_value = (*c1, 1.0)
    brick.inputs["Color2"].default_value = (*c2, 1.0)
    brick.inputs["Mortar"].default_value = (*cm, 1.0)

    bump = nt.nodes.new(type="ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.26
    bump.inputs["Distance"].default_value = 0.04

    # Map world X+Y horizontally and Z vertically so every wall shows horizontal brick courses
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["X"], add_xy.inputs[0])
    nt.links.new(sep.outputs["Y"], add_xy.inputs[1])
    nt.links.new(add_xy.outputs["Value"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])
    nt.links.new(comb.outputs["Vector"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_city_building(
    name: str,
    x: float,
    y: float,
    w: float,
    d: float,
    h: float,
    wall_hex: str,
    trim_hex: str,
    collection: Any,
    lit_windows: bool = False,
    brick_facade: bool = False,
    fire_escape: bool = False,
) -> Any:
    m_wall = (
        make_brick_material(f"{name}_BrickWall", brick_hex=wall_hex)
        if brick_facade
        else studio.make_textured_material(f"{name}_Wall", wall_hex, roughness=0.78, bump_strength=0.07)
    )
    m_trim = studio.make_textured_material(f"{name}_Trim", trim_hex, roughness=0.58, bump_strength=0.04)
    m_win = studio.make_textured_material(
        f"{name}_Win", "#fef08a" if lit_windows else "#222e3c",
        roughness=0.18 if lit_windows else 0.08,
        metallic=0.0 if lit_windows else 0.38,
        emission=1.15 if lit_windows else 0.0,
    )
    bldg = studio.add_beveled_box(name, (w, d, h), (x, y, h * 0.5), m_wall, bevel_width=0.04, segments=2, collection=collection)
    studio.add_beveled_box(f"{name}_Cati", (w + 0.28, d + 0.28, 0.28), (x, y, h + 0.14), m_trim, bevel_width=0.03, collection=collection)
    studio.add_beveled_box(f"{name}_Baza", (w + 0.16, d + 0.16, 0.44), (x, y, 0.22), m_trim, bevel_width=0.02, collection=collection)

    front_y = y - (d * 0.5 + 0.03) if y > 0 else y + (d * 0.5 + 0.03)
    glass_y = front_y - 0.025 if y > 0 else front_y + 0.025
    cols = max(2, int(w / 2.1))
    floors = max(1, int((h - 2.0) / 2.15))
    for fl in range(floors):
        wz = 2.6 + fl * 2.10
        if wz > h - 0.8:
            break
        for ci in range(cols):
            wx = x - w * 0.34 + (w * 0.68) * (ci / float(max(1, cols - 1))) if cols > 1 else x
            studio.add_beveled_box(f"{name}_WF_{fl}_{ci}", (0.98, 0.10, 1.18), (wx, front_y, wz), m_trim, bevel_width=0.015, collection=collection)
            studio.add_beveled_box(f"{name}_W_{fl}_{ci}", (0.78, 0.08, 0.98), (wx, glass_y, wz), m_win, bevel_width=0.01, collection=collection)
    if fire_escape and floors >= 2:
        m_fe = studio.make_textured_material(f"{name}_FireEsc", "#0f172a", roughness=0.45, metallic=0.65)
        fe_y = front_y - 0.32 if y > 0 else front_y + 0.32
        for fl in range(1, min(4, floors)):
            wz = 2.3 + fl * 2.10
            studio.add_beveled_box(f"{name}_FEBalk_{fl}", (1.95, 0.55, 0.08), (x, fe_y, wz), m_fe, bevel_width=0.01, collection=collection)
            studio.add_beveled_box(f"{name}_FERail_{fl}", (1.95, 0.06, 0.42), (x, fe_y - (0.24 if y > 0 else -0.24), wz + 0.25), m_fe, collection=collection)
    return bldg


def build_master_city(out_blend_path: Optional[str] = None, time_of_day: str = "day") -> Dict[str, Any]:
    """
    Constructs the persistent 8-zone Master 3D City (5 connected outdoor districts +
    3 closed indoor rooms + full road network, sidewalks, clouds, cafe counter, trees, signs)
    and optionally saves it to `out_blend_path` with packed NumPy textures.
    """
    studio.clear_scene()
    col = studio._ensure_collection("Master_Sehir_Mimarisi")

    # 1. Deep 140m City Avenue Road, Double Yellow Lines, Sidewalks, Curbs & Crosswalk (-70..+70 along X)
    m_asphalt = studio.make_textured_material("Sehir_Asfalt", "#3c4149", roughness=0.80, bump_strength=0.16)
    m_sidewalk = studio.make_textured_material("Sehir_Kaldirim", "#b4bac2", roughness=0.72, bump_strength=0.07)
    m_curb = studio.make_textured_material("Sehir_Bordur", "#cbd5e1", roughness=0.60, bump_strength=0.04)
    m_stripe = studio.make_textured_material("Sehir_Serit", "#f8fafc", roughness=0.45, bump_strength=0.02)
    m_yellow = studio.make_textured_material("Sehir_SariSerit", "#facc15", roughness=0.42, bump_strength=0.02)
    m_grass = studio.make_textured_material("Sehir_Cim", "#2e7d32", roughness=0.88, bump_strength=0.22)
    m_pole = studio.make_textured_material("Sehir_Direk", "#1e293b", roughness=0.35, metallic=0.65)
    m_lamp = studio.make_textured_material("Sehir_SokakLamba", "#fde68a", roughness=0.2, emission=2.6 if time_of_day != "day" else 0.35)
    m_bark = studio.make_textured_material("Sehir_AgacGovde", "#5c3a21", roughness=0.85, bump_strength=0.18)
    m_leaf = studio.make_textured_material("Sehir_AgacYaprak", "#16a34a", roughness=0.72, bump_strength=0.16)
    m_bench = studio.make_textured_material("Sehir_BankWood", "#9a5b25", roughness=0.62, bump_strength=0.08)
    m_cloud = studio.make_textured_material("Sehir_Bulut", "#ffffff", roughness=0.85, emission=0.20)

    studio.add_beveled_box("AnaCadde_Asfalt", (148.0, 7.8, 0.20), (0.0, 0.0, -0.10), m_asphalt, bevel_width=0.01, segments=1, collection=col)
    studio.add_beveled_box("Kaldirim_Kuzey", (148.0, 12.0, 0.24), (0.0, 9.8, 0.02), m_sidewalk, bevel_width=0.02, segments=1, collection=col)
    studio.add_beveled_box("Kaldirim_Guney", (148.0, 10.0, 0.24), (0.0, -8.8, 0.02), m_sidewalk, bevel_width=0.02, segments=1, collection=col)
    studio.add_beveled_box("Bordur_Kuzey", (148.0, 0.24, 0.27), (0.0, 3.84, 0.025), m_curb, bevel_width=0.02, segments=1, collection=col)
    studio.add_beveled_box("Bordur_Guney", (148.0, 0.24, 0.27), (0.0, -3.84, 0.025), m_curb, bevel_width=0.02, segments=1, collection=col)

    # Continuous double yellow centerline like NY/GTA avenue
    studio.add_beveled_box("YolCiftSari_A", (144.0, 0.11, 0.018), (0.0, -0.14, 0.005), m_yellow, bevel_width=0.003, segments=1, collection=col)
    studio.add_beveled_box("YolCiftSari_B", (144.0, 0.11, 0.018), (0.0, 0.14, 0.005), m_yellow, bevel_width=0.003, segments=1, collection=col)
    for zy in (-2.6, -1.55, -0.5, 0.5, 1.55, 2.6):
        studio.add_beveled_box(f"YayaGecidi_{zy}", (2.4, 0.52, 0.02), (0.0, zy, 0.008), m_stripe, bevel_width=0.005, segments=1, collection=col)

    # Stylized Puffy 3D Cartoon Clouds in Sky
    for ci, (cx, cy, cz, cs) in enumerate([
        (-30.0, 30.0, 17.5, 1.15), (-16.0, 34.0, 19.0, 1.0), (-2.0, 32.0, 18.2, 1.2),
        (11.0, 30.0, 17.0, 1.10), (19.5, 36.0, 20.5, 1.25), (30.0, 31.0, 18.0, 1.15),
    ]):
        studio.add_beveled_box(f"BulutA_{ci}", (4.2 * cs, 2.0 * cs, 1.35 * cs), (cx, cy, cz), m_cloud, bevel_width=0.45 * cs, segments=2, collection=col)
        studio.add_beveled_box(f"BulutB_{ci}", (2.4 * cs, 1.8 * cs, 1.55 * cs), (cx - 0.9 * cs, cy, cz + 0.55 * cs), m_cloud, bevel_width=0.42 * cs, segments=2, collection=col)
        studio.add_beveled_box(f"BulutC_{ci}", (2.1 * cs, 1.7 * cs, 1.30 * cs), (cx + 1.0 * cs, cy, cz + 0.35 * cs), m_cloud, bevel_width=0.38 * cs, segments=2, collection=col)

    # Streetlamps along the deep avenue
    for lx in (-48, -34, -22, -10, 4, 18, 32, 46):
        for ly in (4.05, -4.05):
            studio.add_beveled_cylinder(f"Direk_{lx}_{ly}", 0.09, 0.07, 4.4, 10, (float(lx), ly, 2.34), m_pole, collection=col, bevel_width=0.005)
            arm_y = ly - 0.45 if ly > 0 else ly + 0.45
            studio.add_beveled_box(f"DirekKol_{lx}_{ly}", (0.10, 0.95, 0.10), (float(lx), arm_y, 4.45), m_pole, bevel_width=0.01, collection=col)
            studio.add_beveled_box(f"SokakLamba_{lx}_{ly}", (0.34, 0.42, 0.10), (float(lx), arm_y - (0.2 if ly > 0 else -0.2), 4.38), m_lamp, bevel_width=0.01, collection=col)

    # 2. Skyline, Procedural Brick Canyon, Fire Escapes, Overpass Bridge & Dense Skyscrapers
    is_lit_win = (time_of_day != "day")
    north_buildings = [
        ("CaddeApt_A", -3.8, 10.6, 6.4, 5.2, 12.2, "#9e3f28", "#cbd5e1", is_lit_win, True, True),
        ("CaddeApt_B", 3.6, 10.6, 6.4, 5.2, 14.5, "#78716c", "#e2e8f0", is_lit_win, False, True),
        ("CaddeDukkan_UzakL", -21.2, 11.0, 5.8, 5.0, 10.2, "#a86832", "#f1f5f9", is_lit_win, True, False),
        ("CaddeDukkan_UzakR", 20.6, 11.0, 5.6, 5.0, 11.2, "#8c4a2f", "#e2e8f0", is_lit_win, True, True),
        ("SehirArka_SkylineL", -38.0, 11.2, 7.0, 5.5, 15.0, "#7c2d12", "#94a3b8", is_lit_win, True, False),
        ("SehirArka_SkylineR", 38.0, 11.2, 7.0, 5.5, 16.5, "#64748b", "#94a3b8", is_lit_win, False, True),
        ("SehirArka_EastN", 49.5, 10.8, 7.5, 5.5, 22.0, "#475569", "#cbd5e1", is_lit_win, True, False),
    ]
    for b_args in north_buildings:
        _build_city_building(
            b_args[0], b_args[1], b_args[2], b_args[3], b_args[4], b_args[5],
            b_args[6], b_args[7], collection=col, lit_windows=b_args[8], brick_facade=b_args[9], fire_escape=b_args[10],
        )

    for si, sx in enumerate(range(-45, 55, 11)):
        _build_city_building(
            f"GuneyBina_{si}", float(sx), -11.2, 7.8, 4.8, 11.0 + (si % 3) * 3.0,
            ("#9e3f28", "#8c4a2f", "#64748b")[si % 3], "#cbd5e1",
            collection=col, lit_windows=is_lit_win, brick_facade=(si % 3 != 2), fire_escape=(si % 2 == 0),
        )

    # Elevated Steel Truss Overpass Bridge spanning across main avenue at x = 22.5, z = 6.2
    m_truss = studio.make_textured_material("KopruCelik", "#475569", roughness=0.45, metallic=0.62)
    studio.add_beveled_box("KopruDeck", (2.4, 15.5, 0.45), (22.5, 0.0, 5.65), m_truss, bevel_width=0.03, collection=col)
    studio.add_beveled_box("KopruUstKir", (2.4, 15.5, 0.25), (22.5, 0.0, 7.65), m_truss, bevel_width=0.02, collection=col)
    for dy_p in (-6.5, -3.5, 0.0, 3.5, 6.5):
        studio.add_beveled_box(f"KopruDikme_{dy_p}", (0.28, 0.28, 2.0), (21.4, dy_p, 6.65), m_truss, collection=col)
        studio.add_beveled_box(f"KopruAyak_{dy_p}", (0.55, 0.55, 5.6), (22.5, 4.55 if dy_p >= 0 else -4.55, 2.8), m_truss, collection=col)

    # 12 Tall Skyscrapers framing north horizon + far East avenue vanishing point (zero empty void down the street!)
    m_sky_glass = studio.make_textured_material("Gokdelen_Cam", "#7c94a8", roughness=0.22, metallic=0.35)
    m_sky_light = studio.make_textured_material("Gokdelen_AcikCam", "#cbd5e1", roughness=0.35)
    m_sky_trim = studio.make_textured_material("Gokdelen_Trim", "#e2e8f0", roughness=0.38)
    for gi, (gx, gy, gw, gh, use_l) in enumerate([
        (-26.0, 27.5, 7.4, 28.0, False), (-14.5, 31.0, 8.2, 36.0, True), (-3.8, 28.5, 7.0, 30.0, False),
        (7.5, 32.5, 8.6, 38.0, True), (19.0, 29.0, 7.4, 30.0, False), (31.0, 30.5, 7.8, 28.0, True),
        # Far-East avenue horizon skyscrapers closing X = +56..+74 vista (across road & sidewalks!)
        (60.0, 4.5, 9.0, 36.0, True), (64.0, -5.5, 9.5, 42.0, False), (55.0, 14.0, 8.5, 34.0, True),
        (56.0, -14.5, 8.5, 32.0, False), (70.0, 0.0, 11.0, 48.0, True), (44.0, 28.0, 8.0, 32.0, False),
    ]):
        g_mat = m_sky_light if use_l else m_sky_glass
        studio.add_beveled_box(f"Gokdelen_{gi}", (gw, 6.8, gh), (gx, gy, gh * 0.5), g_mat, bevel_width=0.06, collection=col)
        studio.add_beveled_box(f"GokdelenTepe_{gi}", (gw * 0.65, 4.4, 2.2), (gx, gy, gh + 1.1), m_sky_trim, bevel_width=0.04, collection=col)

    # Street Detail Props in main_street (Glowing Burning Barrel with orange POINT light, Multi-Tier Flower Cart, Cafe Umbrella, Barber Pole, Traffic Signal)
    m_rust = studio.make_textured_material("VarilPas", "#374151", roughness=0.72, metallic=0.55, bump_strength=0.18)
    m_flame = studio.make_textured_material("VarilAlev", "#fb923c", roughness=0.22, emission=7.5)
    studio.add_beveled_cylinder("Sokak_YananVaril", 0.34, 0.34, 0.88, 16, (-4.9, 4.45, 0.58), m_rust, collection=col, bevel_width=0.02)
    studio.add_beveled_cylinder("Sokak_VarilAlev", 0.24, 0.05, 0.55, 12, (-4.9, 4.45, 1.16), m_flame, collection=col)
    fire_pt = bpy.data.lights.new("VarilAtesIsik", type="POINT")
    fire_pt.energy = 150.0
    fire_pt.color = (1.0, 0.52, 0.14)
    fire_pt.shadow_soft_size = 0.28
    fire_obj = bpy.data.objects.new("VarilAtesIsik", fire_pt)
    fire_obj.location = Vector((-4.9, 4.45, 1.35))
    bpy.context.scene.collection.objects.link(fire_obj)
    studio._link_to_collection(fire_obj, col)

    studio.add_beveled_box("CicekStant_Tezgah", (1.80, 0.85, 0.78), (4.4, 4.65, 0.53), m_bench, bevel_width=0.02, collection=col)
    for fi, fcol_hex in enumerate(("#ef4444", "#facc15", "#ec4899", "#38bdf8")):
        studio.add_beveled_cylinder(f"CicekSaksi_{fi}", 0.16, 0.20, 0.24, 12, (3.75 + fi * 0.44, 4.55, 1.04), studio.make_textured_material(f"Cicek_{fi}", fcol_hex), collection=col)
        studio.add_beveled_cylinder(f"CicekUst_{fi}", 0.14, 0.18, 0.22, 12, (3.75 + fi * 0.44, 4.88, 1.32), studio.make_textured_material(f"Cicek2_{fi}", fcol_hex), collection=col)

    # Red-and-white patio umbrella & table at sidewalk
    studio.add_beveled_cylinder("SemsiyeDirek", 0.045, 0.045, 2.35, 10, (-7.8, 5.25, 1.30), m_pole, collection=col)
    studio.add_beveled_cylinder("SemsiyeKubb", 0.12, 1.25, 0.42, 16, (-7.8, 5.25, 2.42), studio.make_textured_material("SemsiyeRed", "#dc2626", roughness=0.55), collection=col)
    studio.add_beveled_cylinder("SemsiyeSerit", 0.10, 1.27, 0.18, 16, (-7.8, 5.25, 2.30), studio.make_textured_material("SemsiyeW", "#f8fafc", roughness=0.55), collection=col)

    for pmi, pmx in enumerate((-2.5, 2.7)):
        studio.add_beveled_cylinder(f"ParkSayacDirek_{pmi}", 0.055, 0.055, 1.15, 10, (pmx, 3.92, 0.71), m_pole, collection=col)
        studio.add_beveled_box(f"ParkSayacBas_{pmi}", (0.20, 0.16, 0.30), (pmx, 3.92, 1.36), m_pole, bevel_width=0.02, collection=col)
    studio.add_beveled_cylinder("BerberDirek", 0.12, 0.12, 0.95, 14, (-5.8, 7.65, 1.75), studio.make_textured_material("BerberRed", "#ef4444", emission=1.2), collection=col)

    # Traffic signal mast near crosswalk edge
    studio.add_beveled_cylinder("TrafikDirek", 0.08, 0.08, 4.2, 10, (7.6, 4.0, 2.2), m_pole, collection=col)
    studio.add_beveled_box("TrafikKol", (0.12, 2.4, 0.12), (7.6, 2.9, 4.25), m_pole, collection=col)
    studio.add_beveled_box("TrafikKutu", (0.22, 0.28, 0.68), (7.6, 2.0, 3.95), m_pole, collection=col)
    studio.add_beveled_box("TrafikYesil", (0.24, 0.16, 0.16), (7.6, 2.0, 3.74), studio.make_textured_material("TrafikG", "#22c55e", emission=3.5), collection=col)

    # Bus stop shelter at Main Street (English sign)
    studio.add_beveled_box("DurakArka", (2.6, 0.12, 2.2), (-4.2, 6.2, 1.24), m_pole, bevel_width=0.015, collection=col)
    studio.add_beveled_box("DurakCati", (2.8, 1.25, 0.14), (-4.2, 5.7, 2.38), m_pole, bevel_width=0.02, collection=col)
    studio.make_emissive_text_panel("DurakTabela", "BUS STOP", width=1.25, height=0.36, bg_hex="#0f172a", fg_hex="#f8fafc", accent_hex="#38bdf8", location=(-4.2, 5.05, 2.42), collection=col, emission=2.2)

    # 3. Zone: cafe_corner (x = 14.0) — Striped Awning, Illuminated Storefront, Counter Bar, Espresso Machine & Potted Trees
    _build_city_building("KafeBina", 14.0, 10.4, 6.8, 5.2, 8.6, "#b45309", "#fef3c7", collection=col)
    m_aw_red = studio.make_textured_material("KafeTenteRed", "#dc2626", roughness=0.62)
    m_aw_cream = studio.make_textured_material("KafeTenteCream", "#f8fafc", roughness=0.62)
    for ai in range(9):
        ax = 11.4 + ai * 0.65
        studio.add_beveled_box(
            f"KafeTenteSeg_{ai}", (0.66, 1.85, 0.18), (ax, 6.95, 3.05),
            m_aw_red if (ai % 2 == 0) else m_aw_cream,
            bevel_width=0.02, rotation=(0.24, 0.0, 0.0), collection=col,
        )
    studio.make_emissive_text_panel("KafeTabela", "CAFE", width=2.4, height=0.75, bg_hex="#1c1917", fg_hex="#fde68a", accent_hex="#f97316", location=(14.0, 7.65, 3.85), collection=col, emission=2.8)
    # Cafe storefront glass + mullions
    m_shop_glass = studio.make_textured_material("KafeVitrinCam", "#fef3c7", roughness=0.18, emission=0.75)
    m_dark_wood = studio.make_textured_material("KafeKoyuAhsap", "#451a03", roughness=0.52)
    m_marble = studio.make_textured_material("KafeMermer", "#f1f5f9", roughness=0.25)
    m_chrome = studio.make_textured_material("KafeKrom", "#cbd5e1", roughness=0.18, metallic=0.85)
    m_pot = studio.make_textured_material("KafeSaksi", "#9a3412", roughness=0.72)
    studio.add_beveled_box("KafeVitrin", (4.5, 0.10, 2.05), (14.0, 7.75, 1.50), m_shop_glass, bevel_width=0.02, collection=col)
    for mx in (11.75, 13.25, 14.75, 16.25):
        studio.add_beveled_box(f"KafeCer_{mx}", (0.12, 0.16, 2.15), (mx, 7.72, 1.50), m_dark_wood, bevel_width=0.015, collection=col)
    # Outdoor Cafe Counter Bar (top surface exact z = 1.10 for props!)
    studio.add_beveled_box("KafeTezgahAlt", (2.85, 0.72, 0.90), (14.0, 5.55, 0.59), m_dark_wood, bevel_width=0.025, collection=col)
    studio.add_beveled_box("KafeTezgahUst", (2.96, 0.82, 0.08), (14.0, 5.55, 1.06), m_marble, bevel_width=0.02, collection=col)
    # Espresso Machine on counter right (x=14.95) leaving center-left (13.95, 5.42, 1.10) open
    studio.add_beveled_box("KafeEspresso", (0.48, 0.36, 0.42), (14.95, 5.62, 1.31), m_chrome, bevel_width=0.025, collection=col)
    studio.add_beveled_cylinder("KafePastaFanus", 0.22, 0.22, 0.24, 14, (13.10, 5.64, 1.22), m_shop_glass, collection=col, bevel_width=0.02)
    # Flanking potted trees
    for px in (10.75, 17.25):
        studio.add_beveled_cylinder(f"KafeSaksi_{px}", 0.28, 0.34, 0.48, 12, (px, 6.75, 0.38), m_pot, collection=col, bevel_width=0.015)
        studio.add_beveled_cylinder(f"KafeAgacG_{px}", 0.11, 0.10, 0.85, 10, (px, 6.75, 0.95), m_bark, collection=col)
        studio.add_beveled_box(f"KafeAgacT_{px}", (0.95, 0.95, 0.90), (px, 6.75, 1.65), m_leaf, bevel_width=0.14, collection=col)
    for tx in (11.6, 16.4):
        studio.add_beveled_cylinder(f"KafeMasa_{tx}", 0.52, 0.52, 0.07, 14, (tx, 6.45, 0.92), m_bench, collection=col)
        studio.add_beveled_cylinder(f"KafeMasaAyak_{tx}", 0.06, 0.08, 0.78, 10, (tx, 6.45, 0.52), m_pole, collection=col)

    # 4. Zone: market_plaza (x = -14.0)
    _build_city_building("MarketBina", -14.0, 10.4, 7.2, 5.2, 8.2, "#15803d", "#dcfce7", collection=col)
    studio.add_beveled_box("MarketTente", (6.4, 1.75, 0.18), (-14.0, 7.0, 3.05), studio.make_textured_material("MarketTenteM", "#16a34a", roughness=0.7), bevel_width=0.03, rotation=(0.22, 0.0, 0.0), collection=col)
    studio.make_emissive_text_panel("MarketTabela", "MARKET", width=2.6, height=0.75, bg_hex="#052e16", fg_hex="#f0fdf4", accent_hex="#22c55e", location=(-14.0, 7.65, 3.85), collection=col, emission=2.8)
    studio.add_beveled_box("ATM_Govde", (0.85, 0.65, 1.75), (-10.6, 6.8, 1.01), studio.make_textured_material("ATMBlue", "#1d4ed8", roughness=0.35), bevel_width=0.03, collection=col)
    studio.make_emissive_text_panel("ATM_Ekran", "ATM", width=0.58, height=0.36, bg_hex="#0f172a", fg_hex="#38bdf8", accent_hex="#38bdf8", location=(-10.6, 6.45, 1.38), collection=col, emission=2.5)
    for cx, c_hex in ((-15.6, "#ef4444"), (-14.7, "#facc15"), (-13.8, "#22c55e")):
        studio.add_beveled_box(f"ManavKasa_{cx}", (0.72, 0.55, 0.45), (cx, 6.7, 0.36), m_bench, bevel_width=0.02, collection=col)
        studio.add_beveled_box(f"ManavUrun_{cx}", (0.58, 0.42, 0.16), (cx, 6.7, 0.62), studio.make_textured_material(f"Meyve_{cx}", c_hex, roughness=0.55), bevel_width=0.03, collection=col)

    # 5. Zone: city_park (x = 28.0)
    studio.add_beveled_box("ParkCim", (13.0, 10.6, 0.12), (28.0, 9.6, 0.14), m_grass, bevel_width=0.02, segments=1, collection=col)
    studio.add_beveled_cylinder("FiskiyeHavuz", 1.55, 1.70, 0.45, 18, (28.0, 8.8, 0.38), m_sidewalk, collection=col)
    studio.add_beveled_cylinder("FiskiyeSu", 1.30, 1.30, 0.36, 18, (28.0, 8.8, 0.44), studio.make_textured_material("FiskiyeCyan", "#38bdf8", roughness=0.15), collection=col)
    for bx in (24.5, 31.5):
        studio.add_beveled_box(f"ParkBank_{bx}", (1.75, 0.58, 0.45), (bx, 6.6, 0.36), m_bench, bevel_width=0.02, collection=col)
        studio.add_beveled_box(f"ParkBankArka_{bx}", (1.75, 0.12, 0.52), (bx, 6.86, 0.80), m_bench, bevel_width=0.02, collection=col)
    for tx, ty in ((23.0, 10.2), (25.5, 12.2), (30.5, 12.0), (33.0, 9.8)):
        studio.add_beveled_cylinder(f"AgacG_{tx}", 0.24, 0.20, 1.85, 10, (tx, ty, 1.05), m_bark, collection=col)
        studio.add_beveled_box(f"AgacT1_{tx}", (1.65, 1.65, 1.45), (tx, ty, 2.45), m_leaf, bevel_width=0.12, collection=col)
        studio.add_beveled_box(f"AgacT2_{tx}", (1.15, 1.15, 1.05), (tx, ty, 3.45), m_leaf, bevel_width=0.10, collection=col)

    # 6. Zone: civic_center (x = -28.0): Police + Hospital (English signs)
    _build_city_building("PolisKarakolu", -31.2, 10.4, 5.8, 5.2, 9.4, "#1e3a8a", "#93c5fd", collection=col)
    studio.make_emissive_text_panel("PolisTabela", "POLICE", width=2.2, height=0.68, bg_hex="#090d16", fg_hex="#93c5fd", accent_hex="#3b82f6", location=(-31.2, 7.65, 3.85), collection=col, emission=3.0)
    _build_city_building("HastaneBina", -24.8, 10.4, 6.2, 5.2, 10.2, "#f1f5f9", "#dc2626", collection=col)
    studio.make_emissive_text_panel("HastaneTabela", "HOSPITAL", width=2.4, height=0.68, bg_hex="#ffffff", fg_hex="#dc2626", accent_hex="#dc2626", location=(-24.8, 7.65, 3.85), collection=col, emission=2.6)

    # 7. Closed Interiors in Isolated X Coordinates (70, 90, 110)
    m_wood_in = studio.make_textured_material("Ic_Ahsap", "#7c4e2a", roughness=0.52)
    m_desk_metal = studio.make_textured_material("Ic_Metal", "#1f2937", roughness=0.35, metallic=0.6)
    m_rug_in = studio.make_textured_material("Ic_Hali", "#9e3b48", roughness=0.88)

    # 7a. apartment_interior (x = 70.0)
    ev_col = studio._ensure_collection("Ev_Oda")
    studio.build_custom_room_shell("Ev_Oda", width=6.0, depth=6.0, height=4.0, floor_kind="parquet", wall_hex="#2f416d", ceiling=True, collection=ev_col)
    for obj in list(ev_col.objects):
        obj.location.x += 70.0
    studio.add_beveled_box("Ev_Hali", (2.6, 2.2, 0.03), (70.0, 0.2, 0.015), m_rug_in, bevel_width=0.01, collection=col)
    studio.add_beveled_box("Ev_Yatak", (1.6, 2.1, 0.45), (68.2, 1.8, 0.225), studio.make_textured_material("Ev_Yorgan", "#2563eb"), bevel_width=0.04, collection=col)
    studio.add_beveled_box("Ev_Masa", (1.45, 0.75, 0.76), (71.6, 2.2, 0.38), m_wood_in, bevel_width=0.02, collection=col)

    # 7b. office_interior (x = 90.0) (English sign)
    ofis_col = studio._ensure_collection("Ofis_Oda")
    studio.build_custom_room_shell("Ofis_Oda", width=7.0, depth=6.6, height=4.2, floor_kind="tile", wall_hex="#334155", floor_hex="#cbd5e1", trim_hex="#1e293b", ceiling=True, collection=ofis_col)
    for obj in list(ofis_col.objects):
        obj.location.x += 90.0
    studio.add_beveled_box("Ofis_Masa1", (2.0, 0.90, 0.78), (90.0, 1.95, 0.39), m_wood_in, bevel_width=0.02, collection=col)
    studio.make_emissive_text_panel("Ofis_Tabela", "OFFICE", width=1.6, height=0.55, bg_hex="#0f172a", fg_hex="#38bdf8", accent_hex="#38bdf8", location=(90.0, 3.14, 2.65), collection=col, emission=2.3)

    # 7c. classroom_interior (x = 110.0) (English sign)
    sinif_col = studio._ensure_collection("Sinif_Oda")
    studio.build_custom_room_shell("Sinif_Oda", width=7.4, depth=7.0, height=4.2, floor_kind="parquet", wall_hex="#fef3c7", floor_hex="#854d0e", trim_hex="#78350f", ceiling=True, collection=sinif_col)
    for obj in list(sinif_col.objects):
        obj.location.x += 110.0
    studio.add_beveled_box("Sinif_Tahta", (3.2, 0.10, 1.35), (110.0, 3.30, 1.95), studio.make_textured_material("TahtaGreen", "#14532d", roughness=0.72), bevel_width=0.02, collection=col)
    studio.make_emissive_text_panel("Sinif_TahtaYazi", "EXAM TODAY!", width=2.7, height=0.95, bg_hex="#14532d", fg_hex="#f8fafc", accent_hex="#86efac", location=(110.0, 3.22, 1.95), collection=col, emission=0.45)
    for dx in (-1.4, 1.4):
        studio.add_beveled_box(f"Sira_{dx}", (1.15, 0.65, 0.72), (110.0 + dx, 0.8, 0.36), m_wood_in, bevel_width=0.02, collection=col)
        studio.add_beveled_box(f"SiraAyak_{dx}", (1.05, 0.55, 0.70), (110.0 + dx, 0.8, 0.35), m_desk_metal, bevel_width=0.01, collection=col)

    # 7d. gaming_room (x = 130.0): L-couch, rug, console + dynamic TV, poster, hinged doorway & hallway
    g_col = studio._ensure_collection("Gaming_Oda")
    m_gr_wall = studio.make_textured_material("GR_Wall", "#dfd6c7", roughness=0.78)
    m_gr_floor = studio.make_textured_material("GR_Floor", "#9c6b3f", roughness=0.48, bump_strength=0.08)
    m_gr_ceil = studio.make_textured_material("GR_Ceil", "#f8fafc", roughness=0.85)
    m_gr_couch = studio.make_textured_material("GR_Couch", "#64748b", roughness=0.74)
    m_gr_rug = studio.make_textured_material("GR_Rug", "#16a34a", roughness=0.88)
    m_gr_tv_rim = studio.make_textured_material("GR_TVRim", "#0f172a", roughness=0.28)
    m_gr_ps5 = studio.make_textured_material("GR_PS5", "#f8fafc", roughness=0.22)
    m_gr_knob = studio.make_textured_material("GR_BrassKnob", "#facc15", roughness=0.22, metallic=0.85)

    # Floor, ceiling, left/right/back walls (split back wall around x=132.45 doorway + hallway backing)
    studio.add_beveled_box("GR_Floor", (7.6, 7.6, 0.14), (130.0, 0.4, -0.07), m_gr_floor, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_HallFloor", (3.6, 2.8, 0.14), (132.4, 4.2, -0.07), m_gr_floor, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_Ceiling", (7.6, 7.6, 0.14), (130.0, 0.4, 3.85), m_gr_ceil, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_WallLeft", (0.20, 7.2, 3.9), (126.4, 0.4, 1.95), m_gr_wall, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_WallRight", (0.20, 7.2, 3.9), (133.6, 0.4, 1.95), m_gr_wall, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_WallBackL", (5.4, 0.22, 3.9), (129.0, 2.85, 1.95), m_gr_wall, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_WallBackHeader", (1.6, 0.22, 1.45), (132.45, 2.85, 3.18), m_gr_wall, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_WallBackR", (0.55, 0.22, 3.9), (133.42, 2.85, 1.95), m_gr_wall, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_HallBackWall", (4.0, 0.20, 3.9), (132.4, 5.4, 1.95), m_gr_wall, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_DayWindow", (0.08, 1.65, 1.45), (126.52, 0.9, 2.15), studio.make_textured_material("GR_WinSky", "#bae6fd", emission=2.2), bevel_width=0.02, collection=g_col)

    # Doorframe & Hinged Door Leaf (pivoted at x=131.78, y=2.82 so swinging Z=-82° opens outward/inward cleanly)
    studio.add_beveled_box("GR_DoorFrameL", (0.10, 0.28, 2.48), (131.74, 2.85, 1.24), m_wood_in, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_DoorFrameR", (0.10, 0.28, 2.48), (133.14, 2.85, 1.24), m_wood_in, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_DoorFrameTop", (1.50, 0.28, 0.12), (132.44, 2.85, 2.48), m_wood_in, bevel_width=0.01, collection=g_col)
    door_pivot = bpy.data.objects.new("GamingRoom_DoorPivot", None)
    door_pivot.empty_display_type = "PLAIN_AXES"
    door_pivot.empty_display_size = 0.08
    door_pivot.location = (131.80, 2.82, 0.0)
    g_col.objects.link(door_pivot)
    studio.add_beveled_box("GR_DoorLeaf", (1.28, 0.08, 2.40), (0.64, 0.0, 1.20), m_wood_in, bevel_width=0.015, parent=door_pivot, collection=g_col)
    _add_cartoon_sphere("GR_DoorKnob", 0.055, (1.14, -0.06, 1.05), m_gr_knob, subdivisions=2, parent=door_pivot, collection=g_col)

    # Green Rug, L-Couch, Wall Poster & Console TV Setup
    studio.add_beveled_box("GR_Rug", (2.6, 2.1, 0.03), (130.0, 0.85, 0.015), m_gr_rug, bevel_width=0.01, collection=g_col)
    studio.add_beveled_box("GR_CouchBase", (2.35, 0.92, 0.44), (130.0, 0.18, 0.22), m_gr_couch, bevel_width=0.05, collection=g_col)
    studio.add_beveled_box("GR_CouchBack", (2.35, 0.26, 0.62), (130.0, -0.18, 0.62), m_gr_couch, bevel_width=0.04, collection=g_col)
    studio.add_beveled_box("GR_CouchLWing", (0.85, 1.45, 0.44), (128.95, 0.55, 0.22), m_gr_couch, bevel_width=0.05, collection=g_col)
    studio.add_beveled_box("GR_TVStand", (2.20, 0.62, 0.56), (130.0, 2.38, 0.28), m_wood_in, bevel_width=0.02, collection=g_col)
    studio.add_beveled_box("GR_PS5", (0.14, 0.30, 0.42), (129.15, 2.38, 0.77), m_gr_ps5, bevel_width=0.015, collection=g_col)
    studio.add_beveled_box("GR_TVBezel", (1.76, 0.08, 1.02), (130.0, 2.52, 1.24), m_gr_tv_rim, bevel_width=0.02, collection=g_col)
    studio.make_emissive_text_panel("GamingRoom_TVLabel", "GTA 6", width=1.60, height=0.88, bg_hex="#090d16", fg_hex="#38f6ff", accent_hex="#22c55e", location=(130.0, 2.46, 1.24), collection=g_col, emission=2.6)
    studio.make_emissive_text_panel("GR_Poster", "GAME ZONE", width=0.95, height=1.15, bg_hex="#14532d", fg_hex="#dcfce7", accent_hex="#22c55e", location=(127.6, 2.71, 1.85), collection=g_col, emission=0.45)

    # 7e. corner_store (x = 150.0): brick convenience store interior, red checkout counter, snacks & drink fridge
    cs_col = studio._ensure_collection("Market_Kasa_Oda")
    m_cs_brick = make_brick_material("CS_BrickWall", brick_hex="#9e3f28", scale=4.8)
    m_cs_tile = studio.make_textured_material("CS_Tile", "#d4d4d8", roughness=0.45)
    m_cs_red = studio.make_textured_material("CS_RedCounter", "#dc2626", roughness=0.42)
    m_cs_fridge = studio.make_textured_material("CS_FridgeGlow", "#bae6fd", roughness=0.16, emission=2.4)

    studio.add_beveled_box("CS_Floor", (7.4, 7.2, 0.14), (150.0, 0.3, -0.07), m_cs_tile, bevel_width=0.01, collection=cs_col)
    studio.add_beveled_box("CS_Ceiling", (7.4, 7.2, 0.14), (150.0, 0.3, 3.85), m_gr_ceil, bevel_width=0.01, collection=cs_col)
    studio.add_beveled_box("CS_WallBack", (7.4, 0.22, 3.9), (150.0, 2.85, 1.95), m_cs_brick, bevel_width=0.01, collection=cs_col)
    studio.add_beveled_box("CS_WallLeft", (0.22, 7.2, 3.9), (146.4, 0.3, 1.95), m_cs_brick, bevel_width=0.01, collection=cs_col)
    studio.add_beveled_box("CS_WallRight", (0.22, 7.2, 3.9), (153.6, 0.3, 1.95), m_cs_brick, bevel_width=0.01, collection=cs_col)
    studio.add_beveled_box("CS_CounterBody", (2.35, 0.85, 0.96), (151.35, 0.55, 0.48), m_cs_red, bevel_width=0.025, collection=cs_col)
    studio.add_beveled_box("CS_Register", (0.48, 0.40, 0.36), (151.45, 0.55, 1.14), m_desk_metal, bevel_width=0.015, collection=cs_col)
    studio.make_emissive_text_panel("CS_OpenSign", "OPEN", width=0.85, height=0.38, bg_hex="#090d16", fg_hex="#facc15", accent_hex="#22c55e", location=(146.62, 1.1, 2.25), rotation=(math.pi * 0.5, 0.0, -math.pi * 0.5), collection=cs_col, emission=3.0)
    studio.add_beveled_box("CS_FridgeCase", (1.85, 0.72, 2.45), (148.2, 2.42, 1.22), m_desk_metal, bevel_width=0.03, collection=cs_col)
    studio.add_beveled_box("CS_FridgeGlass", (1.60, 0.06, 2.15), (148.2, 2.04, 1.24), m_cs_fridge, bevel_width=0.01, collection=cs_col)
    for rki, (rk_x, rk_hex) in enumerate(((150.3, "#facc15"), (151.8, "#ef4444"), (152.8, "#22c55e"))):
        studio.add_beveled_box(f"CS_Shelf_{rki}", (0.95, 0.52, 1.95), (rk_x, 2.45, 0.98), m_wood_in, bevel_width=0.02, collection=cs_col)
        studio.add_beveled_box(f"CS_SnackBox_{rki}", (0.72, 0.35, 0.28), (rk_x, 2.28, 1.38), studio.make_textured_material(f"CS_SnackM_{rki}", rk_hex), bevel_width=0.02, collection=cs_col)

    set_city_lighting(mode=time_of_day, focus_pos=(0.0, 4.9, 1.3))

    if out_blend_path:
        try:
            bpy.ops.file.pack_all()
        except Exception:
            pass
        bpy.ops.wm.save_as_mainfile(filepath=str(out_blend_path))

    return {
        "ok": True,
        "blend_path": str(out_blend_path) if out_blend_path else None,
        "zones": sorted(list(CITY_ZONES.keys())),
        "professions": sorted(list(PROFESSION_SPECS.keys())),
        "vehicles": list(VEHICLE_KINDS),
    }


def perform_city_action(
    char_dict: Dict[str, Any],
    action: str = "idle_talk",
    start_frame: int = 1,
    end_frame: int = 60,
    fps: int = 24,
    start_xy: Optional[Tuple[float, float]] = None,
    end_xy: Optional[Tuple[float, float]] = None,
    target_xy: Tuple[float, float] = (0.0, -5.0),
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    hand_item: Optional[str] = None,
    screen_text: Optional[str] = None,
) -> None:
    """
    Executes Capybluh-style & Superhero physical comedy or ARDY-driven story actions:
    'walk' | 'walk_to' | 'run_panic' | 'idle_talk' | 'face_check' | 'stare_deadpan' |
    'surprise_jump' | 'fall_flat' | 'wave_happy' | 'facepalm' | 'point_accuse' |
    'phone_check' | 'hand_item' | 'dance_celebrate' | 'sit_chair' |
    'fly_takeoff' | 'fly_hover' | 'fly_swoop' | 'hero_landing' | 'laser_eyes' |
    'super_speed' | 'teleport_blink'
    """
    act = (action or "idle_talk").strip().lower()
    f0 = int(start_frame)
    f1 = max(f0 + 4, int(end_frame))
    root = char_dict["root"]
    gz = float(char_dict.get("ground_z", root.location.z))
    cur_xy = (float(root.location.x), float(root.location.y))
    cur_z = float(root.location.z)
    sx_xy = tuple(start_xy) if start_xy is not None else cur_xy
    ex_xy = tuple(end_xy) if end_xy is not None else cur_xy
    cape = char_dict.get("cape_pivot")
    laser_l = char_dict.get("laser_l")
    laser_r = char_dict.get("laser_r")
    aura = char_dict.get("aura_ring")

    def _set_obj_scale(obj: Any, sc: Tuple[float, float, float], fr: int) -> None:
        if obj is not None:
            obj.scale = sc
            obj.keyframe_insert(data_path="scale", frame=fr)

    def _set_cape_pitch(deg: float, fr: int) -> None:
        if cape is not None:
            cape.rotation_euler = Euler((math.radians(deg), 0.0, 0.0), "XYZ")
            cape.keyframe_insert(data_path="rotation_euler", frame=fr)

    if act not in ("laser_eyes",):
        _set_obj_scale(laser_l, (0.001, 0.001, 0.001), f0)
        _set_obj_scale(laser_r, (0.001, 0.001, 0.001), f0)
    if act not in ("fly_takeoff", "fly_hover", "fly_swoop", "hero_landing", "super_speed", "teleport_blink"):
        _set_obj_scale(aura, (0.001, 0.001, 0.001), f0)
        _set_cape_pitch(4.0, f0)
    if act not in ("fall_flat", "fly_swoop"):
        root.rotation_euler = Euler((0.0, 0.0, float(root.rotation_euler.z)), "XYZ")
        root.keyframe_insert(data_path="rotation_euler", frame=f0)
        root.scale = (1.0, 1.0, 1.0)
        root.keyframe_insert(data_path="scale", frame=f0)

    if act in ("walk", "walk_to"):
        studio.walk_character_path(
            char_dict, start_xy=sx_xy, end_xy=ex_xy, start_frame=f0, end_frame=f1,
            fps=fps, turn_to_target=target_xy, sfx_events=sfx_events, use_ardy=True, ardy_clip="walk_stop_turn",
        )
    elif act == "run_panic":
        studio.set_character_expression(char_dict, "panic", f0)
        studio.walk_character_path(
            char_dict, start_xy=sx_xy, end_xy=ex_xy, start_frame=f0, end_frame=f1,
            fps=fps, turn_to_target=target_xy, sfx_events=sfx_events, use_ardy=True, ardy_clip="jog_park",
        )
    elif act == "idle_talk":
        studio.idle_character_ardy(char_dict, start_frame=f0, end_frame=f1, fps=fps, clip_name="idle_talk")
    elif act == "fly_takeoff":
        studio.pose_character(char_dict, frame=f0, root_pos=(cur_xy[0], cur_xy[1], gz), root_yaw=0.0, torso_rot=(-18, 0, 0), leg_l_rot=(-24, 0, 0), leg_r_rot=(-24, 0, 0), arm_l_rot=(-45, -18, 0), arm_r_rot=(-45, 18, 0), expr="smug")
        _set_obj_scale(aura, (1.35, 1.35, 1.0), f0 + 3)
        _set_cape_pitch(32.0, f0 + 4)
        studio.pose_character(char_dict, frame=min(f1, f0 + 6), root_pos=(cur_xy[0], cur_xy[1], gz + 0.35), root_yaw=0.0, torso_rot=(8, 0, 0), leg_l_rot=(10, 0, 0), leg_r_rot=(10, 0, 0), arm_l_rot=(-155, -12, 0), arm_r_rot=(-155, 12, 0), expr="excited")
        studio.pose_character(char_dict, frame=f1, root_pos=(cur_xy[0], cur_xy[1], gz + 4.8), root_yaw=0.0, torso_rot=(10, 0, 0), arm_l_rot=(-165, -8, 0), arm_r_rot=(-165, 8, 0))
        _set_cape_pitch(56.0, f1)
        _set_obj_scale(aura, (0.001, 0.001, 0.001), f1)
        if sfx_events is not None:
            sfx_events.append({"t": round((f0 + 3) / float(fps), 3), "type": "super_whoosh"})
    elif act == "fly_hover":
        hover_z = gz + 1.45
        _set_obj_scale(aura, (1.0, 1.0, 1.0), f0)
        studio.pose_character(char_dict, frame=f0, root_pos=(cur_xy[0], cur_xy[1], hover_z), root_yaw=0.0, torso_rot=(4, 0, 0), leg_l_rot=(14, 0, 0), leg_r_rot=(6, 0, 0), arm_l_rot=(-16, -24, 0), arm_r_rot=(-16, 24, 0), expr="smug")
        for bi, fr in enumerate(range(f0 + 8, f1 + 1, 10)):
            dz = 0.14 if bi % 2 == 0 else -0.10
            studio.pose_character(char_dict, frame=fr, root_pos=(cur_xy[0], cur_xy[1], hover_z + dz), root_yaw=0.0, leg_l_rot=(16 if bi % 2 == 0 else 8, 0, 0))
            _set_cape_pitch(32.0 if bi % 2 == 0 else 22.0, fr)
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "super_whoosh"})
    elif act == "fly_swoop":
        flight_z = gz + 1.85
        dx = ex_xy[0] - sx_xy[0]
        dy = ex_xy[1] - sx_xy[1]
        yaw_fly = math.degrees(math.atan2(dy, dx) + math.pi * 0.5) if (abs(dx) + abs(dy)) > 0.05 else 0.0
        studio.pose_character(char_dict, frame=f0, root_pos=(sx_xy[0], sx_xy[1], flight_z), root_yaw=yaw_fly, arm_r_rot=(-165, 8, 0), arm_l_rot=(15, -18, 0), leg_l_rot=(20, 0, 0), leg_r_rot=(20, 0, 0), expr="excited")
        root.rotation_euler = Euler((-0.92, 0.0, math.radians(yaw_fly)), "XYZ")
        root.keyframe_insert(data_path="rotation_euler", frame=f0 + 2)
        _set_cape_pitch(58.0, f0 + 3)
        _set_obj_scale(aura, (1.25, 1.25, 1.0), f0 + 3)
        mid_f = max(f0 + 4, (f0 + f1) // 2)
        root.location = Vector(((sx_xy[0] + ex_xy[0]) * 0.5, (sx_xy[1] + ex_xy[1]) * 0.5, flight_z + 0.35))
        root.keyframe_insert(data_path="location", frame=mid_f)
        root.rotation_euler = Euler((-0.92, 0.0, math.radians(yaw_fly)), "XYZ")
        root.keyframe_insert(data_path="rotation_euler", frame=max(f0 + 5, f1 - 5))
        studio.pose_character(char_dict, frame=f1, root_pos=(ex_xy[0], ex_xy[1], gz), root_yaw=0.0, torso_rot=(0, 0, 0), arm_l_rot=(0, 0, 0), arm_r_rot=(0, 0, 0), leg_l_rot=(0, 0, 0), leg_r_rot=(0, 0, 0), expr="smug")
        root.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
        root.keyframe_insert(data_path="rotation_euler", frame=f1)
        _set_cape_pitch(12.0, f1)
        _set_obj_scale(aura, (0.001, 0.001, 0.001), f1)
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "super_whoosh"})
    elif act == "hero_landing":
        land_f = min(f1 - 4, f0 + 10)
        studio.pose_character(char_dict, frame=f0, root_pos=(ex_xy[0], ex_xy[1], gz + 4.2), root_yaw=0.0, arm_r_rot=(-150, 0, 0), leg_l_rot=(-28, 0, 0), leg_r_rot=(18, 0, 0), expr="smug")
        _set_cape_pitch(50.0, f0)
        _set_obj_scale(aura, (0.8, 0.8, 1.0), f0)
        studio.pose_character(char_dict, frame=land_f, root_pos=(ex_xy[0], ex_xy[1], gz), root_yaw=0.0, torso_rot=(-36, 0, 0), arm_r_rot=(-78, 0, 0), arm_l_rot=(28, -22, 0), leg_l_rot=(-42, 0, 0), leg_r_rot=(26, 0, 0), expr="smug")
        _set_obj_scale(aura, (2.8, 2.8, 0.6), land_f)
        _set_cape_pitch(42.0, land_f + 2)
        _set_obj_scale(aura, (0.001, 0.001, 0.001), min(f1, land_f + 6))
        studio.pose_character(char_dict, frame=f1, root_pos=(ex_xy[0], ex_xy[1], gz), root_yaw=0.0, torso_rot=(0, 0, 0), arm_l_rot=(0, 0, 0), arm_r_rot=(0, 0, 0), leg_l_rot=(0, 0, 0), leg_r_rot=(0, 0, 0), expr="smug")
        _set_cape_pitch(6.0, f1)
        if sfx_events is not None:
            sfx_events.append({"t": round(land_f / float(fps), 3), "type": "boom_impact"})
    elif act == "laser_eyes":
        studio.pose_character(char_dict, frame=f0, root_yaw=0.0, torso_rot=(-6, 0, 0), head_rot=(4, 0, 0), arm_l_rot=(0, -18, 0), arm_r_rot=(0, 18, 0), expr="angry")
        _set_obj_scale(laser_l, (0.001, 0.001, 0.001), max(1, f0))
        _set_obj_scale(laser_r, (0.001, 0.001, 0.001), max(1, f0))
        _set_obj_scale(laser_l, (1.0, 1.0, 1.0), min(f1 - 1, f0 + 2))
        _set_obj_scale(laser_r, (1.0, 1.0, 1.0), min(f1 - 1, f0 + 2))
        _set_obj_scale(laser_l, (1.0, 1.0, 1.0), max(f0 + 3, f1 - 2))
        _set_obj_scale(laser_r, (1.0, 1.0, 1.0), max(f0 + 3, f1 - 2))
        _set_obj_scale(laser_l, (0.001, 0.001, 0.001), f1)
        _set_obj_scale(laser_r, (0.001, 0.001, 0.001), f1)
        if sfx_events is not None:
            sfx_events.append({"t": round((f0 + 2) / float(fps), 3), "type": "laser_zap"})
    elif act == "super_speed":
        dash_f = min(f1 - 2, f0 + 6)
        studio.pose_character(char_dict, frame=f0, root_pos=(sx_xy[0], sx_xy[1], gz), root_yaw=0.0, torso_rot=(-14, 0, 0), expr="excited")
        _set_obj_scale(aura, (1.8, 1.8, 1.0), f0 + 2)
        _set_cape_pitch(62.0, f0 + 2)
        studio.pose_character(char_dict, frame=dash_f, root_pos=(ex_xy[0], ex_xy[1], gz), root_yaw=0.0, torso_rot=(0, 0, 0), arm_l_rot=(0, 0, 0), arm_r_rot=(0, 0, 0), expr="smug")
        _set_obj_scale(aura, (0.001, 0.001, 0.001), min(f1, dash_f + 3))
        _set_cape_pitch(8.0, min(f1, dash_f + 4))
        studio.pose_character(char_dict, frame=f1, root_pos=(ex_xy[0], ex_xy[1], gz), root_yaw=0.0, torso_rot=(0, 0, 0), expr="smug")
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "super_whoosh"})
    elif act == "teleport_blink":
        _set_obj_scale(aura, (2.0, 2.0, 2.4), f0 + 2)
        root.scale = (1.0, 1.0, 1.0)
        root.keyframe_insert(data_path="scale", frame=f0 + 1)
        root.scale = (0.001, 0.001, 0.001)
        root.keyframe_insert(data_path="scale", frame=f0 + 4)
        root.location = Vector((sx_xy[0], sx_xy[1], gz))
        root.keyframe_insert(data_path="location", frame=f0 + 4)
        root.location = Vector((ex_xy[0], ex_xy[1], gz))
        root.keyframe_insert(data_path="location", frame=f0 + 5)
        root.scale = (1.0, 1.0, 1.0)
        root.keyframe_insert(data_path="scale", frame=min(f1, f0 + 8))
        studio.pose_character(char_dict, frame=min(f1, f0 + 8), root_yaw=0.0, expr="smug")
        _set_obj_scale(aura, (0.001, 0.001, 0.001), min(f1, f0 + 10))
        if sfx_events is not None:
            sfx_events.append({"t": round((f0 + 4) / float(fps), 3), "type": "teleport_pop"})
    elif act == "face_check":
        # Lean forward aggressively inspecting someone with sus_squint toward -Y camera!
        studio.pose_character(char_dict, frame=f0, root_yaw=0.0, torso_rot=(0, 0, 0), head_rot=(0, 0, 0), expr="sus_squint")
        studio.pose_character(char_dict, frame=f0 + 6, root_yaw=0.0, torso_rot=(-18, 0, 0), head_rot=(8, 10, 0), arm_l_rot=(-30, -18, 0), arm_r_rot=(-30, 18, 0), expr="sus_squint")
        studio.pose_character(char_dict, frame=f1 - 4, root_yaw=0.0, torso_rot=(-16, 0, 0), head_rot=(6, -12, 0), expr="sus_squint")
        if sfx_events is not None:
            sfx_events.append({"t": round((f0 + 5) / float(fps), 3), "type": "vine_boom"})
    elif act == "stare_deadpan":
        studio.pose_character(char_dict, frame=f0, root_pos=(cur_xy[0], cur_xy[1], cur_z), root_yaw=0.0, torso_rot=(0, 0, 0), head_rot=(0, 0, 0), arm_l_rot=(0, 0, 0), arm_r_rot=(0, 0, 0), expr="deadpan")
        studio.pose_character(char_dict, frame=f1, root_pos=(cur_xy[0], cur_xy[1], cur_z), root_yaw=0.0, torso_rot=(0, 0, 0), head_rot=(2, 0, 0), arm_l_rot=(0, 0, 0), arm_r_rot=(0, 0, 0), expr="deadpan")
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "vine_boom"})
    elif act == "fall_flat":
        studio.set_character_expression(char_dict, "panic", f0)
        studio.pose_character(char_dict, frame=f0, root_pos=(cur_xy[0], cur_xy[1], gz), torso_rot=(0, 0, 0))
        studio.pose_character(char_dict, frame=f0 + 8, root_pos=(cur_xy[0], cur_xy[1], gz + 0.35), torso_rot=(45, 0, 0), arm_l_rot=(-85, -20, 0), arm_r_rot=(-85, 20, 0))
        root.rotation_euler = Euler((math.radians(88.0), 0.0, float(root.rotation_euler.z)), "XYZ")
        root.location = Vector((cur_xy[0], cur_xy[1], gz + 0.24))
        root.keyframe_insert(data_path="rotation_euler", frame=min(f1, f0 + 16))
        root.keyframe_insert(data_path="location", frame=min(f1, f0 + 16))
        if sfx_events is not None:
            sfx_events.append({"t": round((f0 + 14) / float(fps), 3), "type": "door_slam"})
    elif act == "point_accuse":
        raw_yaw = math.degrees(math.atan2(target_xy[1] - cur_xy[1], target_xy[0] - cur_xy[0]) + math.pi * 0.5)
        yaw_clamped = max(-35.0, min(35.0, ((raw_yaw + 180.0) % 360.0) - 180.0))
        studio.pose_character(char_dict, frame=f0, root_yaw=yaw_clamped, arm_r_rot=(-88, 0, 0), torso_rot=(-8, 0, 0), expr="angry")
        studio.pose_character(char_dict, frame=f1, root_yaw=yaw_clamped, arm_r_rot=(-92, 0, 0), torso_rot=(-8, 0, 0), expr="angry")
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "pop"})
    elif act == "phone_check":
        studio.attach_hand_prop(char_dict, kind="phone", hand="right", screen_text=screen_text or "MESAJ!")
        studio.pose_character(char_dict, frame=f0, arm_r_rot=(-68, 10, 0), head_rot=(18, 0, 0), expr="surprised")
        studio.pose_character(char_dict, frame=f1, arm_r_rot=(-68, 10, 0), head_rot=(18, 0, 0))
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "ding"})
    elif act == "hand_item":
        studio.attach_hand_prop(char_dict, kind=hand_item or "coffee", hand="right", screen_text=screen_text)
        studio.pose_character(char_dict, frame=f0, arm_r_rot=(-58, -12, 0), torso_rot=(-4, 0, 0), expr="happy")
        if sfx_events is not None:
            sfx_events.append({"t": round(f0 / float(fps), 3), "type": "cash_chime"})
    elif act == "dance_celebrate":
        studio.set_character_expression(char_dict, "excited", f0)
        for step_i, fr in enumerate(range(f0, f1 + 1, 6)):
            ang = 18.0 if step_i % 2 == 0 else -18.0
            studio.pose_character(
                char_dict, frame=fr,
                root_pos=(cur_xy[0], cur_xy[1], gz + (0.14 if step_i % 2 == 0 else 0.0)),
                torso_rot=(0, ang * 0.4, ang), arm_l_rot=(-130 if step_i % 2 == 0 else -40, -18, 0),
                arm_r_rot=(-40 if step_i % 2 == 0 else -130, 18, 0),
            )
    elif act == "sit_chair":
        studio.pose_character(char_dict, frame=f0, root_pos=(cur_xy[0], cur_xy[1], gz - 0.16), leg_l_rot=(-82, 0, 0), leg_r_rot=(-82, 0, 0), arm_l_rot=(-22, 0, 0), arm_r_rot=(-22, 0, 0))
    elif act == "sit_couch":
        sit_on_couch_gaming(char_dict, start_frame=f0, end_frame=f1, couch_xy=(cur_xy[0], cur_xy[1], gz), expr="cool", controller=True)
    elif act == "hands_up":
        hands_up_surrender(char_dict, start_frame=f0, end_frame=f1, expr="panic")
    elif act == "open_door":
        animate_door_hinge("GamingRoom_DoorPivot", start_frame=f0, end_frame=min(f1, f0 + 18), open_deg=-82.0, sfx_events=sfx_events)
        studio.walk_character_path(char_dict, start_xy=sx_xy, end_xy=ex_xy, start_frame=f0 + 4, end_frame=f1, fps=fps, turn_to_target=target_xy, use_ardy=True, ardy_clip="walk_stop_turn")
    elif act in ("surprise_jump", "wave_happy", "facepalm"):
        studio.animate_character_reaction(char_dict, kind=act, start_frame=f0, fps=fps, sfx_events=sfx_events)
    else:
        studio.idle_character_ardy(char_dict, start_frame=f0, end_frame=f1, fps=fps, clip_name="idle_talk")


# ── Cause-and-Effect Props, Squash-and-Stretch & 3D Cartoon VFX (Director v2) ───────────


def _add_cartoon_sphere(
    name: str,
    radius: float,
    location: Tuple[float, float, float],
    mat: Any,
    subdivisions: int = 2,
    parent: Any = None,
    collection: Any = None,
) -> Any:
    import bmesh  # type: ignore

    col = collection or bpy.context.scene.collection
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=subdivisions, radius=float(radius))
    bm.to_mesh(mesh)
    bm.free()
    for poly in mesh.polygons:
        poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    if mat is not None:
        obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    col.objects.link(obj)
    return obj


def apply_squash_stretch(
    char_dict: Dict[str, Any],
    frame: int,
    sx: float = 1.0,
    sy: float = 1.0,
    sz: float = 1.0,
) -> None:
    """Keyframes cartoon squash-and-stretch volume exaggeration on character root."""
    root = char_dict["root"]
    root.scale = (float(sx), float(sy), float(sz))
    root.keyframe_insert(data_path="scale", frame=int(frame))


def spawn_coffee_cup_prop(
    name: str = "CoffeeCup",
    location: Tuple[float, float, float] = (13.95, 5.42, 1.10),
    collection: Any = None,
) -> Dict[str, Any]:
    """
    Creates a detailed takeaway iced coffee cup prop AND its hidden charred black twin
    ready to be swapped cleanly on explosion impact.
    """
    col = collection or studio._ensure_collection("Sehir_Proplar")
    root = bpy.data.objects.new(f"{name}_Root", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.05
    root.location = Vector(location)
    col.objects.link(root)

    m_cup = studio.make_textured_material(f"{name}_CupMat", "#e2e8f0", roughness=0.25)
    m_coffee = studio.make_textured_material(f"{name}_CoffeeMat", "#451a03", roughness=0.30)
    m_sleeve = studio.make_textured_material(f"{name}_SleeveMat", "#b45309", roughness=0.72)
    m_lid = studio.make_textured_material(f"{name}_LidMat", "#f8fafc", roughness=0.22)
    m_straw = studio.make_textured_material(f"{name}_StrawMat", "#22c55e", roughness=0.30)
    m_charred = studio.make_textured_material(f"{name}_CharredMat", "#111827", roughness=0.95, bump_strength=0.25)

    cup = studio.add_beveled_cylinder(f"{name}_Body", 0.065, 0.088, 0.22, 16, (0.0, 0.0, 0.11), m_cup, parent=root, collection=col, bevel_width=0.004)
    studio.add_beveled_cylinder(f"{name}_Liquid", 0.075, 0.080, 0.04, 14, (0.0, 0.0, 0.18), m_coffee, parent=cup, collection=col)
    sleeve = studio.add_beveled_cylinder(f"{name}_Sleeve", 0.076, 0.086, 0.09, 16, (0.0, 0.0, 0.11), m_sleeve, parent=root, collection=col, bevel_width=0.003)
    lid = studio.add_beveled_cylinder(f"{name}_Lid", 0.092, 0.085, 0.035, 16, (0.0, 0.0, 0.23), m_lid, parent=root, collection=col, bevel_width=0.005)
    straw = studio.add_beveled_cylinder(f"{name}_Straw", 0.009, 0.009, 0.14, 10, (0.015, 0.0, 0.29), m_straw, parent=root, collection=col)

    charred = studio.add_beveled_cylinder(f"{name}_Charred", 0.068, 0.082, 0.15, 12, (0.0, 0.0, 0.075), m_charred, parent=root, collection=col, bevel_width=0.012)
    charred.scale = (0.001, 0.001, 0.001)
    charred.keyframe_insert(data_path="scale", frame=1)

    return {
        "root": root,
        "cup": cup,
        "sleeve": sleeve,
        "lid": lid,
        "straw": straw,
        "charred_cup": charred,
    }


def spawn_cold_shiver_puffs(
    location: Tuple[float, float, float],
    start_frame: int = 18,
    end_frame: int = 50,
    collection: Any = None,
) -> List[Any]:
    """Spawns animated icy-blue cartoon frost puffs radiating outward during cold shiver beats."""
    col = collection or studio._ensure_collection("Sehir_VFX")
    m_ice = studio.make_textured_material("VFX_IcePuff", "#7dd3fc", roughness=0.35, emission=2.2)
    puffs: List[Any] = []
    f0 = int(start_frame)
    f1 = max(f0 + 8, int(end_frame))
    offsets = [(-0.24, -0.18, 0.08), (0.26, -0.15, 0.12), (-0.18, -0.25, -0.05), (0.22, -0.22, -0.04)]
    for pi, off in enumerate(offsets):
        p = _add_cartoon_sphere(f"IcePuff_{f0}_{pi}", 0.085, location, m_ice, subdivisions=2, collection=col)
        p.scale = (0.001, 0.001, 0.001)
        p.keyframe_insert(data_path="scale", frame=1)
        t_start = f0 + pi * 5
        t_end = min(f1, t_start + 12)
        p.location = Vector(location)
        p.keyframe_insert(data_path="location", frame=max(1, t_start - 1))
        p.scale = (0.001, 0.001, 0.001)
        p.keyframe_insert(data_path="scale", frame=max(1, t_start - 1))
        p.scale = (1.15, 1.15, 1.15)
        p.keyframe_insert(data_path="scale", frame=min(f1, t_start + 3))
        p.location = Vector((location[0] + off[0], location[1] + off[1], location[2] + off[2]))
        p.keyframe_insert(data_path="location", frame=t_end)
        p.scale = (0.001, 0.001, 0.001)
        p.keyframe_insert(data_path="scale", frame=t_end)
        puffs.append(p)
    return puffs


def aim_laser_beams_to_target(
    char_dict: Dict[str, Any],
    target_xyz: Tuple[float, float, float],
    charge_frame: int = 82,
    start_frame: int = 102,
    end_frame: int = 128,
    fps: int = 24,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    collection: Any = None,
) -> List[Any]:
    """
    Activates eye charge glow, computes sub-millimeter world coordinates of both eyes at `start_frame`,
    and aims dual crimson+orange laser cylinders cleanly straight into `target_xyz`.
    """
    col = collection or studio._ensure_collection("Sehir_VFX")
    f_chg = max(2, int(charge_frame))
    f0 = max(f_chg + 2, int(start_frame))
    f1 = max(f0 + 4, int(end_frame))

    # Charge-up eye glow orbs
    for gkey in ("eye_glow_l", "eye_glow_r"):
        gobj = char_dict.get(gkey)
        if gobj is not None:
            gobj.scale = (0.001, 0.001, 0.001)
            gobj.keyframe_insert(data_path="scale", frame=max(1, f_chg - 1))
            gobj.scale = (1.15, 1.15, 1.15)
            gobj.keyframe_insert(data_path="scale", frame=min(f0, f_chg + 5))
            gobj.scale = (1.25, 1.25, 1.25)
            gobj.keyframe_insert(data_path="scale", frame=f1)
            gobj.scale = (0.001, 0.001, 0.001)
            gobj.keyframe_insert(data_path="scale", frame=f1 + 1)

    if sfx_events is not None:
        sfx_events.append({"t": round(f0 / float(fps), 3), "type": "laser_zap"})

    scene = bpy.context.scene
    scene.frame_set(f0)
    bpy.context.view_layer.update()
    head = char_dict["head"]
    tgt = Vector(target_xyz)
    beams: List[Any] = []
    m_core = studio.make_textured_material(f"AimLaserCore_{f0}", "#fee2e2", roughness=0.1, emission=14.0)
    m_outer = studio.make_textured_material(f"AimLaserOuter_{f0}", "#ef4444", roughness=0.15, emission=8.0)

    for bi, ex in enumerate((-0.095, 0.095)):
        eye_w = head.matrix_world @ Vector((ex, -0.255, 0.30))
        vec = tgt - eye_w
        dist = max(0.25, float(vec.length))
        rot_eul = vec.to_track_quat("Z", "Y").to_euler()
        mid = (eye_w + tgt) * 0.5
        for rad, mat, tag in ((0.018, m_core, "C"), (0.034, m_outer, "O")):
            bm = studio.add_beveled_cylinder(
                f"TargetedLaser_{f0}_{bi}_{tag}",
                radius1=rad, radius2=rad * 1.15, depth=dist, segments=10,
                location=(float(mid.x), float(mid.y), float(mid.z)),
                mat=mat, collection=col,
            )
            bm.rotation_euler = rot_eul
            bm.scale = (0.001, 0.001, 0.001)
            bm.keyframe_insert(data_path="scale", frame=1)
            bm.keyframe_insert(data_path="scale", frame=max(1, f0 - 1))
            bm.scale = (1.0, 1.0, 1.0)
            bm.keyframe_insert(data_path="scale", frame=f0)
            bm.keyframe_insert(data_path="scale", frame=f1)
            bm.scale = (0.001, 0.001, 0.001)
            bm.keyframe_insert(data_path="scale", frame=f1 + 1)
            beams.append(bm)
    return beams


def spawn_cartoon_explosion(
    location: Tuple[float, float, float],
    impact_frame: int = 126,
    end_frame: int = 264,
    fps: int = 24,
    collection: Any = None,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Spawns stylized 3D fireball burst, black scorched crater, flying charred debris cubes,
    and looping rising smoke puffs at `location` triggered at `impact_frame`.
    """
    col = collection or studio._ensure_collection("Sehir_VFX")
    f_imp = max(2, int(impact_frame))
    f_end = max(f_imp + 20, int(end_frame))
    if sfx_events is not None:
        sfx_events.append({"t": round(f_imp / float(fps), 3), "type": "boom_impact"})

    m_fire_in = studio.make_textured_material(f"FireCore_{f_imp}", "#fef08a", roughness=0.2, emission=9.0)
    m_fire_out = studio.make_textured_material(f"FireOut_{f_imp}", "#f97316", roughness=0.35, emission=6.0)
    m_crater = studio.make_textured_material(f"Crater_{f_imp}", "#090d16", roughness=0.95)
    m_smoke = studio.make_textured_material(f"Smoke_{f_imp}", "#475569", roughness=0.88)

    fire_core = _add_cartoon_sphere(f"ExpCore_{f_imp}", 0.22, location, m_fire_in, subdivisions=2, collection=col)
    fire_out = _add_cartoon_sphere(f"ExpOut_{f_imp}", 0.34, (location[0], location[1], location[2] + 0.06), m_fire_out, subdivisions=2, collection=col)
    for fb, peak_s in ((fire_core, 2.2), (fire_out, 2.6)):
        fb.scale = (0.001, 0.001, 0.001)
        fb.keyframe_insert(data_path="scale", frame=1)
        fb.keyframe_insert(data_path="scale", frame=f_imp - 1)
        fb.scale = (peak_s, peak_s, peak_s)
        fb.keyframe_insert(data_path="scale", frame=f_imp + 3)
        fb.scale = (0.001, 0.001, 0.001)
        fb.keyframe_insert(data_path="scale", frame=f_imp + 12)

    crater = studio.add_beveled_cylinder(
        f"ScorchCrater_{f_imp}", 0.36, 0.38, 0.022, 18,
        (location[0], location[1], location[2] - 0.005), m_crater, collection=col,
    )
    crater.scale = (0.001, 0.001, 0.001)
    crater.keyframe_insert(data_path="scale", frame=1)
    crater.keyframe_insert(data_path="scale", frame=f_imp - 1)
    crater.scale = (1.0, 1.0, 1.0)
    crater.keyframe_insert(data_path="scale", frame=f_imp)

    # Flying charred debris chunks
    debris: List[Any] = []
    for di in range(6):
        ang = (2.0 * math.pi * di) / 6.0
        db = studio.add_beveled_box(f"Debris_{f_imp}_{di}", (0.075, 0.075, 0.075), location, m_crater, bevel_width=0.015, collection=col)
        db.scale = (0.001, 0.001, 0.001)
        db.keyframe_insert(data_path="scale", frame=1)
        db.keyframe_insert(data_path="scale", frame=f_imp - 1)
        db.scale = (1.0, 1.0, 1.0)
        db.location = Vector(location)
        db.keyframe_insert(data_path="scale", frame=f_imp)
        db.keyframe_insert(data_path="location", frame=f_imp)
        db.location = Vector((location[0] + math.cos(ang) * 0.65, location[1] + math.sin(ang) * 0.48, location[2] + 0.55))
        db.rotation_euler = Euler((1.6, 2.2, ang), "XYZ")
        db.keyframe_insert(data_path="location", frame=f_imp + 8)
        db.keyframe_insert(data_path="rotation_euler", frame=f_imp + 8)
        db.scale = (0.001, 0.001, 0.001)
        db.keyframe_insert(data_path="scale", frame=f_imp + 14)
        debris.append(db)

    # Rising cartoon smoke puffs lingering through end_frame
    smoke_puffs: List[Any] = []
    for si in range(5):
        sm = _add_cartoon_sphere(f"SmokePuff_{f_imp}_{si}", 0.14, location, m_smoke, subdivisions=2, collection=col)
        sm.scale = (0.001, 0.001, 0.001)
        sm.keyframe_insert(data_path="scale", frame=1)
        sm.keyframe_insert(data_path="scale", frame=f_imp + 2)
        t_rise0 = f_imp + 3 + si * 10
        for rep_start in range(t_rise0, f_end - 8, 42):
            rep_end = min(f_end, rep_start + 38)
            sm.location = Vector((location[0] + ((si % 3) - 1) * 0.08, location[1], location[2] + 0.12))
            sm.scale = (0.55, 0.55, 0.55)
            sm.keyframe_insert(data_path="location", frame=rep_start)
            sm.keyframe_insert(data_path="scale", frame=rep_start)
            sm.location = Vector((location[0] + ((si % 3) - 1) * 0.18, location[1] + 0.05, location[2] + 0.92 + (si % 2) * 0.25))
            sm.scale = (1.35, 1.35, 1.35)
            sm.keyframe_insert(data_path="location", frame=(rep_start + rep_end) // 2)
            sm.keyframe_insert(data_path="scale", frame=(rep_start + rep_end) // 2)
            sm.scale = (0.001, 0.001, 0.001)
            sm.keyframe_insert(data_path="scale", frame=rep_end)
        smoke_puffs.append(sm)

    return {"crater": crater, "fire": [fire_core, fire_out], "debris": debris, "smoke": smoke_puffs}


# ── BluhBox v3 Choreography, Door Hinge, Bottles & Gold Coins ───────────────────────────


def set_tv_mascot_face(
    char_dict: Dict[str, Any],
    expr: str = "normal",
    frame: int = 1,
    shades: Optional[bool] = None,
) -> None:
    """Switches Retro Mini-TV LED expression screen cleanly and toggles optional 3D black sunglasses."""
    studio.set_character_expression(char_dict, expr=expr, frame=int(frame))
    piv = char_dict.get("tv_shades_pivot")
    if shades is not None and piv is not None:
        hide_flag = not bool(shades)
        for obj in [piv] + list(piv.children):
            obj.hide_render = hide_flag
            obj.hide_viewport = hide_flag
            obj.keyframe_insert(data_path="hide_render", frame=int(frame))
            obj.keyframe_insert(data_path="hide_viewport", frame=int(frame))
            studio._set_constant_keyframes(obj)


def sit_on_couch_gaming(
    char_dict: Dict[str, Any],
    start_frame: int = 1,
    end_frame: int = 60,
    couch_xy: Tuple[float, float, float] = (130.05, 0.18, 0.0),
    expr: str = "cool",
    controller: bool = True,
) -> None:
    """Poses character seated on the gaming-room couch holding a controller with subtle gaming sway."""
    f0 = int(start_frame)
    f1 = max(f0 + 4, int(end_frame))
    cx, cy, cz = couch_xy
    # Face +Y toward TV at y=2.46 -> root_yaw = 180 deg!
    studio.pose_character(
        char_dict, frame=f0,
        root_pos=(cx, cy, cz + 0.18),
        root_yaw=180.0,
        torso_rot=(6.0, 0.0, 0.0),
        leg_l_rot=(-82.0, 0.0, 0.0),
        leg_r_rot=(-82.0, 0.0, 0.0),
        arm_l_rot=(-56.0, 14.0, 0.0),
        arm_r_rot=(-56.0, -14.0, 0.0),
        expr=expr,
    )
    mid_f = (f0 + f1) // 2
    studio.pose_character(
        char_dict, frame=mid_f,
        root_pos=(cx, cy, cz + 0.18),
        root_yaw=180.0,
        torso_rot=(3.0, 4.0, 0.0),
        arm_l_rot=(-62.0, 14.0, 0.0),
        arm_r_rot=(-52.0, -14.0, 0.0),
    )
    studio.pose_character(
        char_dict, frame=f1,
        root_pos=(cx, cy, cz + 0.18),
        root_yaw=180.0,
        torso_rot=(6.0, -3.0, 0.0),
        arm_l_rot=(-56.0, 14.0, 0.0),
        arm_r_rot=(-56.0, -14.0, 0.0),
    )
    if controller:
        name = char_dict["name"]
        ctrl_nm = f"{name}_GamepadProp"
        if not bpy.data.objects.get(ctrl_nm):
            m_pad = studio.make_textured_material(f"{name}_PadMat", "#f8fafc", roughness=0.25)
            pad = studio.add_beveled_box(ctrl_nm, (0.26, 0.14, 0.06), (0.0, -0.34, 0.28), m_pad, bevel_width=0.015, parent=char_dict["torso"], collection=studio._ensure_collection("Sehir_Proplar"))
            pad.scale = (1.0, 1.0, 1.0)


def animate_door_hinge(
    pivot_name: str = "GamingRoom_DoorPivot",
    start_frame: int = 1,
    end_frame: int = 24,
    open_deg: float = -82.0,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    fps: int = 24,
) -> None:
    """Swings a hinged door pivot cleanly from closed (0 deg) or current angle to `open_deg`."""
    piv = bpy.data.objects.get(pivot_name)
    if piv is None:
        return
    f0 = max(1, int(start_frame))
    f1 = max(f0 + 4, int(end_frame))
    piv.keyframe_insert(data_path="rotation_euler", frame=f0)
    piv.rotation_euler = Euler((0.0, 0.0, math.radians(float(open_deg))), "XYZ")
    piv.keyframe_insert(data_path="rotation_euler", frame=f1)
    if sfx_events is not None:
        sfx_events.append({"t": round(f0 / float(fps), 3), "type": "door_slam" if abs(open_deg) < 5.0 else "whoosh"})


def hands_up_surrender(
    char_dict: Dict[str, Any],
    start_frame: int = 1,
    end_frame: int = 48,
    expr: str = "panic",
) -> None:
    """Throws both arms high in comedic surrender with panic trembling shoulders."""
    f0 = int(start_frame)
    f1 = max(f0 + 6, int(end_frame))
    studio.pose_character(
        char_dict, frame=f0,
        arm_l_rot=(-155.0, -12.0, 0.0),
        arm_r_rot=(-155.0, 12.0, 0.0),
        torso_rot=(5.0, 0.0, 0.0),
        expr=expr,
    )
    mid = (f0 + f1) // 2
    studio.pose_character(
        char_dict, frame=mid,
        arm_l_rot=(-165.0, -16.0, 0.0),
        arm_r_rot=(-165.0, 16.0, 0.0),
        torso_rot=(8.0, 0.0, 0.0),
    )
    studio.pose_character(
        char_dict, frame=f1,
        arm_l_rot=(-155.0, -12.0, 0.0),
        arm_r_rot=(-155.0, 12.0, 0.0),
    )


def spawn_bottle_prop(
    name: str = "SodaBottle",
    location: Tuple[float, float, float] = (151.1, 0.25, 1.0),
    color_hex: str = "#16a34a",
    collection: Any = None,
) -> Any:
    """Spawns a green/amber beverage bottle with cap + neck label."""
    col = collection or studio._ensure_collection("Sehir_Proplar")
    root = bpy.data.objects.new(f"{name}_Root", None)
    root.empty_display_type = "PLAIN_AXES"
    root.empty_display_size = 0.04
    root.location = Vector(location)
    col.objects.link(root)

    m_glass = studio.make_textured_material(f"{name}_Glass", color_hex, roughness=0.14)
    m_lbl = studio.make_textured_material(f"{name}_Label", "#f8fafc", roughness=0.55)
    m_cap = studio.make_textured_material(f"{name}_Cap", "#facc15", roughness=0.25, metallic=0.4)
    studio.add_beveled_cylinder(f"{name}_Body", 0.042, 0.042, 0.17, 14, (0.0, 0.0, 0.085), m_glass, parent=root, collection=col, bevel_width=0.006)
    studio.add_beveled_cylinder(f"{name}_Neck", 0.018, 0.036, 0.09, 14, (0.0, 0.0, 0.205), m_glass, parent=root, collection=col)
    studio.add_beveled_cylinder(f"{name}_Band", 0.044, 0.044, 0.06, 14, (0.0, 0.0, 0.095), m_lbl, parent=root, collection=col)
    studio.add_beveled_cylinder(f"{name}_Cap", 0.020, 0.020, 0.022, 12, (0.0, 0.0, 0.258), m_cap, parent=root, collection=col)
    return root


def drop_gold_coins(
    location: Tuple[float, float, float] = (151.1, 0.35, 1.02),
    start_frame: int = 120,
    count: int = 5,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    fps: int = 24,
) -> List[Any]:
    """Drops shiny spinning 3D gold coins onto `location` starting at `start_frame`."""
    col = studio._ensure_collection("Sehir_Proplar")
    m_gold = studio.make_textured_material(f"GoldCoin_{start_frame}", "#facc15", roughness=0.18, metallic=0.88, emission=0.45)
    coins: List[Any] = []
    for ci in range(max(1, int(count))):
        ox = ((ci % 3) - 1) * 0.11
        oy = ((ci // 3) - 0.5) * 0.10
        f_drop = int(start_frame) + ci * 2
        coin = studio.add_beveled_cylinder(f"GoldCoin_{start_frame}_{ci}", 0.055, 0.055, 0.018, 16, (location[0] + ox, location[1] + oy, location[2] + 0.55), m_gold, collection=col, bevel_width=0.003)
        coin.scale = (0.001, 0.001, 0.001)
        coin.keyframe_insert(data_path="scale", frame=1)
        coin.keyframe_insert(data_path="scale", frame=max(1, f_drop - 1))
        coin.scale = (1.0, 1.0, 1.0)
        coin.location = Vector((location[0] + ox, location[1] + oy, location[2] + 0.52))
        coin.rotation_euler = Euler((math.radians(25.0), 0.0, float(ci)), "XYZ")
        coin.keyframe_insert(data_path="scale", frame=f_drop)
        coin.keyframe_insert(data_path="location", frame=f_drop)
        coin.keyframe_insert(data_path="rotation_euler", frame=f_drop)
        coin.location = Vector((location[0] + ox, location[1] + oy, location[2]))
        coin.rotation_euler = Euler((0.0, 0.0, float(ci) + 2.5), "XYZ")
        coin.keyframe_insert(data_path="location", frame=f_drop + 7)
        coin.keyframe_insert(data_path="rotation_euler", frame=f_drop + 7)
        coins.append(coin)
    if sfx_events is not None:
        sfx_events.append({"t": round(start_frame / float(fps), 3), "type": "cash_chime"})
    return coins


def set_gaming_tv_label(text: str = "GTA 6") -> None:
    """Replaces the dynamic TV label panel in gaming_room with live-trend title text."""
    old = bpy.data.objects.get("GamingRoom_TVLabel")
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)
    g_col = studio._ensure_collection("Gaming_Oda")
    studio.make_emissive_text_panel(
        "GamingRoom_TVLabel", str(text or "GTA 6")[:18],
        width=1.60, height=0.88, bg_hex="#090d16", fg_hex="#38f6ff", accent_hex="#22c55e",
        location=(130.0, 2.46, 1.24), collection=g_col, emission=2.6,
    )


def animate_car_door(
    veh_dict: Dict[str, Any],
    start_frame: int = 1,
    end_frame: int = 14,
    open_deg: float = -65.0,
) -> None:
    """Swings a vehicle driver door pivot cleanly open/closed."""
    piv = (veh_dict or {}).get("door_pivot")
    if piv is None:
        return
    f0, f1 = max(1, int(start_frame)), max(int(start_frame) + 2, int(end_frame))
    piv.keyframe_insert(data_path="rotation_euler", frame=f0)
    piv.rotation_euler = Euler((0.0, 0.0, math.radians(float(open_deg))), "XYZ")
    piv.keyframe_insert(data_path="rotation_euler", frame=f1)


def drink_bottle_closeup_action(
    char_dict: Dict[str, Any],
    bottle_root: Any,
    start_frame: int = 1,
    end_frame: int = 60,
    expr: str = "shocked",
) -> None:
    """Lifts bottle cleanly to tilted-back CRT face/mouth so chug closeup reads like ehEy833N3XQ."""
    f0 = int(start_frame)
    f1 = max(f0 + 8, int(end_frame))
    mid = (f0 + f1) // 2
    if bottle_root is not None:
        bottle_root.parent = char_dict["arm_r"]
        bottle_root.location = Vector((0.02, -0.14, -0.58))
        bottle_root.rotation_euler = Euler((math.radians(64.0), math.radians(-18.0), 0.0), "XYZ")
        bottle_root.scale = (1.40, 1.40, 1.40)
    studio.pose_character(
        char_dict, frame=f0,
        head_rot=(18.0, 0.0, 0.0), torso_rot=(8.0, 0.0, 0.0),
        arm_r_rot=(-128.0, -28.0, 0.0), arm_l_rot=(-22.0, 12.0, 0.0), expr=expr,
    )
    studio.pose_character(
        char_dict, frame=mid,
        head_rot=(28.0, 0.0, 0.0), torso_rot=(12.0, 0.0, 0.0),
        arm_r_rot=(-138.0, -30.0, 0.0), arm_l_rot=(-18.0, 14.0, 0.0), expr=expr,
    )
    studio.pose_character(
        char_dict, frame=f1,
        head_rot=(16.0, 0.0, 0.0), torso_rot=(6.0, 0.0, 0.0),
        arm_r_rot=(-120.0, -24.0, 0.0), arm_l_rot=(-22.0, 10.0, 0.0),
    )


def cheers_bottle_clink(
    char_a: Dict[str, Any],
    char_b: Dict[str, Any],
    bottle_a: Any,
    bottle_b: Any,
    start_frame: int = 1,
    end_frame: int = 60,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    fps: int = 24,
) -> None:
    """Raises both characters' bottle arms cleanly toward center frame to clink & triggers `ding`."""
    f0 = int(start_frame)
    f1 = max(f0 + 8, int(end_frame))
    clink_f = f0 + max(4, (f1 - f0) // 2)
    if bottle_a is not None:
        bottle_a.parent = char_a["arm_r"]
        bottle_a.location = Vector((0.0, -0.11, -0.56))
        bottle_a.rotation_euler = Euler((math.radians(-76.0), 0.0, 0.0), "XYZ")
        bottle_a.scale = (1.45, 1.45, 1.45)
    if bottle_b is not None:
        bottle_b.parent = char_b["arm_l"]
        bottle_b.location = Vector((0.0, -0.11, -0.56))
        bottle_b.rotation_euler = Euler((math.radians(-76.0), 0.0, 0.0), "XYZ")
        bottle_b.scale = (1.45, 1.45, 1.45)
    studio.pose_character(char_a, frame=f0, root_yaw=-42.0, arm_r_rot=(-82.0, -20.0, 0.0), expr="smug")
    studio.pose_character(char_b, frame=f0, root_yaw=42.0, arm_l_rot=(-82.0, 20.0, 0.0), expr="happy")
    studio.pose_character(char_a, frame=clink_f, root_yaw=-48.0, arm_r_rot=(-96.0, -32.0, 0.0), torso_rot=(-8.0, 0.0, 0.0))
    studio.pose_character(char_b, frame=clink_f, root_yaw=48.0, arm_l_rot=(-96.0, 32.0, 0.0), torso_rot=(-8.0, 0.0, 0.0))
    studio.pose_character(char_a, frame=f1, root_yaw=-35.0, arm_r_rot=(-76.0, -16.0, 0.0), torso_rot=(0.0, 0.0, 0.0))
    studio.pose_character(char_b, frame=f1, root_yaw=35.0, arm_l_rot=(-76.0, 16.0, 0.0), torso_rot=(0.0, 0.0, 0.0))
    if sfx_events is not None:
        sfx_events.append({"t": round(clink_f / float(fps), 3), "type": "ding"})


def spawn_coin_stack(
    location: Tuple[float, float, float] = (150.75, 0.55, 0.99),
    start_frame: int = 120,
    sfx_events: Optional[List[Dict[str, Any]]] = None,
    fps: int = 24,
) -> List[Any]:
    """Spawns a prominent stack + scatter of chunky glossy 3D gold coins on checkout counter."""
    col = studio._ensure_collection("Sehir_Proplar")
    m_gold = studio.make_textured_material(f"CoinStackMat_{start_frame}", "#facc15", roughness=0.16, metallic=0.90, emission=0.35)
    offsets = [
        (0.00, 0.00, 0.012), (0.01, -0.01, 0.036), (-0.01, 0.01, 0.060),
        (0.00, 0.00, 0.084), (0.14, 0.04, 0.012), (0.15, 0.03, 0.036),
        (-0.14, 0.06, 0.012), (0.08, -0.11, 0.012),
    ]
    coins: List[Any] = []
    for ci, (ox, oy, oz) in enumerate(offsets):
        f_drop = int(start_frame) + ci * 2
        coin = studio.add_beveled_cylinder(
            f"CoinStack_{start_frame}_{ci}", 0.072, 0.072, 0.022, 18,
            (location[0] + ox, location[1] + oy, location[2] + oz + 0.45),
            m_gold, collection=col, bevel_width=0.004,
        )
        coin.scale = (0.001, 0.001, 0.001)
        coin.keyframe_insert(data_path="scale", frame=1)
        coin.keyframe_insert(data_path="scale", frame=max(1, f_drop - 1))
        coin.scale = (1.0, 1.0, 1.0)
        coin.location = Vector((location[0] + ox, location[1] + oy, location[2] + oz + 0.45))
        coin.keyframe_insert(data_path="scale", frame=f_drop)
        coin.keyframe_insert(data_path="location", frame=f_drop)
        coin.location = Vector((location[0] + ox, location[1] + oy, location[2] + oz))
        coin.keyframe_insert(data_path="location", frame=f_drop + 6)
        coins.append(coin)
    if sfx_events is not None:
        sfx_events.append({"t": round(start_frame / float(fps), 3), "type": "cash_chime"})
    return coins

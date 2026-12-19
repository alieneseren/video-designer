"""CC0 (Poly Haven) PBR Texture & HDRI asset fetcher + project packager.

Downloads 100% public-domain CC0 PBR texture sets (Diffuse, OpenGL Normal,
Roughness, AO, optional Metallic/Displacement) and HDRI environment maps into
a persistent local cache (``assets/pbr_cache/``) and copies them cleanly into
a Blender project's ``blender/textures/`` and ``blender/hdri/`` folders so both
local Mac Blender 5.0 and Google Colab Pro GPU ZIP workers stay self-contained.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Callable

try:
    import requests
except ImportError:  # pragma: no cover
    requests = None  # type: ignore[assignment]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PBR_CACHE_DIR = Path(os.environ.get("STUDIO_PBR_CACHE_DIR") or (PROJECT_ROOT / "assets" / "pbr_cache"))
PBR_KIT_SOURCE = Path(__file__).resolve().parent / "blender_pbr_kit.py"
CINEMA_KIT_SOURCE = Path(__file__).resolve().parent / "blender_cinema_kit.py"
VOXEL_KIT_SOURCE = Path(__file__).resolve().parent / "blender_voxel_kit.py"
POLYHAVEN_FILES_API = "https://api.polyhaven.com/files/{slug}"
USER_AGENT = "yt-oto-video-pbr/1.0"
LICENSE_LABEL = "CC0 1.0 (Poly Haven)"

_SLUG_RE = re.compile(r"^[a-zA-Z0-9_-]{1,80}$")
_VALID_RESOLUTIONS = ("1k", "2k", "4k")
_LOCAL_EXTS = (".jpg", ".jpeg", ".png", ".webp", ".exr", ".tif", ".tiff")

PBR_TEXTURE_PRESETS: dict[str, str] = {
    "court_parquet": "rectangular_parquet",
    "herringbone_parquet": "herringbone_parquet",
    "maple_wood": "white_maple_veneer",
    "dark_wood": "dark_wood",
    "oak_wood": "oak_veneer_01",
    "basketball_leather": "brown_leather",
    "dark_leather": "fabric_leather_02",
    "brushed_metal": "blue_metal_plate",
    "rusty_metal": "metal_grate_rusty",
    "corrugated_metal": "corrugated_iron",
    "concrete": "brushed_concrete",
    "asphalt": "asphalt_02",
    "marble": "marble_01",
    "stone_wall": "old_stone_wall",
    "mossy_stone": "mossy_stone_wall",
    "rock_cliff": "rock_wall_02",
    "red_brick": "red_brick",
    "snow": "snow_02",
    "asphalt_snow": "asphalt_snow",
    "fabric_jersey": "cotton_jersey",
    "denim": "denim_fabric",
}

PBR_HDRI_PRESETS: dict[str, str] = {
    "arena_court": "netball_court",
    "gym": "gym_01",
    "stadium": "stadium_01",
    "studio_soft": "studio_small_09",
    "studio_warm": "brown_photostudio_02",
    "night_street": "cobblestone_street_night",
    "sunset_sky": "belfast_sunset_puresky",
    "dawn_sky": "kiara_1_dawn",
    "overcast_sky": "kloofendal_overcast_puresky",
    "forest": "autumn_forest_01",
}

PBR_MODEL_PRESETS: dict[str, str] = {
    "katana": "antique_katana_01",
    "saber": "wooden_handle_saber",
    "estoc": "antique_estoc",
    "boulder": "boulder_01",
    "desert_boulder": "namaqualand_boulder_02",
    "coast_rocks": "coast_land_rocks_02",
    "fir_tree": "fir_sapling_medium",
    "dead_trunk": "dead_tree_trunk",
    "barrel": "Barrel_01",
    "cannon": "cannon_01",
    "military_crate": "old_military_crate",
    "lantern": "Lantern_01",
    "industrial_lamp": "hanging_industrial_lamp",
    "wooden_bench": "painted_wooden_bench",
    "street_bench": "modular_street_seating",
    "gothic_cabinet": "GothicCabinet_01",
}

_LOCAL_CHANNEL_TOKENS: dict[str, tuple[str, ...]] = {
    "diffuse": ("diffuse", "diff", "albedo", "basecolor", "base_color", "color", "col"),
    "normal": ("nor_gl", "normal_gl", "normal", "norm"),
    "roughness": ("roughness", "rough"),
    "ao": ("ao", "ambientocclusion", "ambient_occlusion"),
    "metallic": ("metallic", "metalness", "metal"),
    "displacement": ("displacement", "disp", "height"),
}


def list_presets() -> dict[str, Any]:
    """Return available CC0 Poly Haven preset aliases."""
    return {
        "license": LICENSE_LABEL,
        "textures": dict(PBR_TEXTURE_PRESETS),
        "hdris": dict(PBR_HDRI_PRESETS),
        "models": dict(PBR_MODEL_PRESETS),
        "resolutions": list(_VALID_RESOLUTIONS),
    }


def _validate_slug(slug: str) -> str:
    cleaned = str(slug or "").strip()
    if not _SLUG_RE.match(cleaned) or ".." in cleaned:
        raise ValueError(f"Geçersiz Poly Haven varlık adı: {slug!r}")
    return cleaned


def _normalize_resolution(resolution: str | None) -> str:
    res = str(resolution or "1k").strip().lower()
    return res if res in _VALID_RESOLUTIONS else "1k"


def _resolution_order(preferred: str) -> list[str]:
    pref = _normalize_resolution(preferred)
    return [pref] + [r for r in _VALID_RESOLUTIONS if r != pref]


def resolve_texture_slug(name_or_slug: str) -> str:
    raw = str(name_or_slug or "").strip()
    if not raw:
        raise ValueError("Doku adı boş olamaz.")
    lower = raw.lower()
    if lower in PBR_TEXTURE_PRESETS:
        return PBR_TEXTURE_PRESETS[lower]
    return _validate_slug(raw)


def resolve_hdri_slug(name_or_slug: str) -> str:
    raw = str(name_or_slug or "").strip()
    if not raw:
        raise ValueError("HDRI adı boş olamaz.")
    lower = raw.lower()
    if lower in PBR_HDRI_PRESETS:
        return PBR_HDRI_PRESETS[lower]
    return _validate_slug(raw)


def resolve_model_slug(name_or_slug: str) -> str:
    raw = str(name_or_slug or "").strip()
    if not raw:
        raise ValueError("3D model adı boş olamaz.")
    lower = raw.lower()
    if lower in PBR_MODEL_PRESETS:
        return PBR_MODEL_PRESETS[lower]
    return _validate_slug(raw)


def _safe_rel_model_path(rel_path: str) -> Path:
    cleaned = str(rel_path or "").strip().replace("\\", "/")
    if not cleaned or cleaned.startswith("/"):
        raise ValueError(f"Güvensiz model include yolu reddedildi: {rel_path!r}")
    parts = [p for p in cleaned.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise ValueError(f"Güvensiz model include yolu reddedildi: {rel_path!r}")
    return Path(*parts)


def fetch_pbr_model(
    name_or_slug: str,
    *,
    resolution: str = "1k",
    cache_dir: Path | None = None,
    session: Any = None,
) -> dict[str, Any]:
    """Fetch a CC0 glTF 3D model (plus .bin & textures) from Poly Haven (cached locally)."""
    slug = resolve_model_slug(name_or_slug)
    res = _normalize_resolution(resolution)
    root = Path(cache_dir or DEFAULT_PBR_CACHE_DIR)
    model_dir = root / "models" / slug / res
    meta_path = model_dir / "meta.json"

    cached = _load_valid_meta(meta_path)
    if cached and cached.get("gltf") and isinstance(cached.get("files"), list):
        gltf_abs = model_dir / str(cached["gltf"])
        all_ok = gltf_abs.is_file() and all((model_dir / str(f)).is_file() for f in cached["files"])
        if all_ok:
            return {
                "name": str(name_or_slug).strip(),
                "slug": slug,
                "resolution": res,
                "license": cached.get("license", LICENSE_LABEL),
                "dir": model_dir,
                "gltf_path": gltf_abs,
                "gltf_rel": str(cached["gltf"]),
                "files": list(cached["files"]),
                "cached": True,
            }

    sess = _get_session(session)
    api_resp = sess.get(
        POLYHAVEN_FILES_API.format(slug=slug),
        timeout=25,
        headers={"User-Agent": USER_AGENT},
    )
    api_resp.raise_for_status()
    payload = api_resp.json()
    if not isinstance(payload, dict):
        raise ValueError(f"Poly Haven model yanıtı beklenmedik biçimde ({slug}).")

    picked = _pick_file_entry(payload, ("gltf",), res, ("gltf", "glb"))
    if not picked:
        raise RuntimeError(f"Poly Haven '{slug}' için indirilebilir glTF 3D model bulunamadı.")

    fmt, entry = picked
    gltf_name = f"{slug}_{res}.{fmt}"
    gltf_dest = model_dir / gltf_name
    model_dir.mkdir(parents=True, exist_ok=True)
    if not gltf_dest.is_file():
        _download_atomic(sess, str(entry["url"]), gltf_dest, expected_md5=entry.get("md5"))

    rel_files = [gltf_name]
    includes = entry.get("include")
    if isinstance(includes, dict):
        for inc_rel, inc_info in includes.items():
            if not isinstance(inc_info, dict) or not inc_info.get("url"):
                continue
            safe_rel = _safe_rel_model_path(inc_rel)
            dest_f = (model_dir / safe_rel).resolve()
            if not dest_f.is_relative_to(model_dir.resolve()):
                raise ValueError(f"Güvensiz model include yolu reddedildi: {inc_rel!r}")
            if not dest_f.is_file():
                _download_atomic(sess, str(inc_info["url"]), dest_f, expected_md5=inc_info.get("md5"))
            rel_files.append(safe_rel.as_posix())

    meta = {
        "slug": slug,
        "resolution": res,
        "license": LICENSE_LABEL,
        "gltf": gltf_name,
        "files": rel_files,
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {
        "name": str(name_or_slug).strip(),
        "slug": slug,
        "resolution": res,
        "license": LICENSE_LABEL,
        "dir": model_dir,
        "gltf_path": gltf_dest,
        "gltf_rel": gltf_name,
        "files": rel_files,
        "cached": False,
    }


def _get_session(session: Any = None) -> Any:
    if session is not None:
        return session
    if requests is None:
        raise RuntimeError("requests paketi kurulu değil (.venv içinde çalıştırın).")
    sess = requests.Session()
    sess.headers["User-Agent"] = USER_AGENT
    return sess


def _pick_file_entry(
    payload: dict[str, Any],
    channel_keys: tuple[str, ...],
    resolution: str,
    format_priority: tuple[str, ...],
) -> tuple[str, dict[str, Any]] | None:
    res_order = _resolution_order(resolution)
    for key in channel_keys:
        node = payload.get(key)
        if not isinstance(node, dict):
            continue
        for res in res_order:
            res_block = node.get(res)
            if not isinstance(res_block, dict):
                continue
            for fmt in format_priority:
                entry = res_block.get(fmt)
                if isinstance(entry, dict) and entry.get("url"):
                    return fmt, entry
    return None


def _download_atomic(
    sess: Any,
    url: str,
    dest: Path,
    expected_md5: str | None = None,
    timeout: int = 60,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    md5_hasher = hashlib.md5()
    try:
        with sess.get(url, stream=True, timeout=timeout, headers={"User-Agent": USER_AGENT}) as resp:
            resp.raise_for_status()
            with part.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=131072):
                    if not chunk:
                        continue
                    fh.write(chunk)
                    md5_hasher.update(chunk)
        if expected_md5:
            actual = md5_hasher.hexdigest().lower()
            if actual != str(expected_md5).strip().lower():
                raise ValueError(f"MD5 doğrulaması başarısız ({dest.name}): {actual} != {expected_md5}")
        os.replace(part, dest)
        return dest
    except Exception:
        part.unlink(missing_ok=True)
        raise


def _load_valid_meta(meta_path: Path) -> dict[str, Any] | None:
    if not meta_path.is_file():
        return None
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        return meta if isinstance(meta, dict) else None
    except Exception:
        return None


def fetch_pbr_texture(
    name_or_slug: str,
    *,
    resolution: str = "1k",
    cache_dir: Path | None = None,
    include_displacement: bool = False,
    session: Any = None,
) -> dict[str, Any]:
    """Fetch a CC0 PBR texture set from Poly Haven (cached locally)."""
    slug = resolve_texture_slug(name_or_slug)
    res = _normalize_resolution(resolution)
    root = Path(cache_dir or DEFAULT_PBR_CACHE_DIR)
    tex_dir = root / "textures" / slug / res
    meta_path = tex_dir / "meta.json"

    cached = _load_valid_meta(meta_path)
    if cached and isinstance(cached.get("maps"), dict) and cached["maps"]:
        maps_abs = {ch: tex_dir / fname for ch, fname in cached["maps"].items()}
        disp_ok = (not include_displacement) or ("displacement" in maps_abs and maps_abs["displacement"].is_file())
        if disp_ok and all(p.is_file() for p in maps_abs.values()):
            return {
                "name": str(name_or_slug).strip(),
                "slug": slug,
                "resolution": res,
                "license": cached.get("license", LICENSE_LABEL),
                "dir": tex_dir,
                "maps": maps_abs,
                "cached": True,
            }

    sess = _get_session(session)
    api_resp = sess.get(
        POLYHAVEN_FILES_API.format(slug=slug),
        timeout=25,
        headers={"User-Agent": USER_AGENT},
    )
    api_resp.raise_for_status()
    payload = api_resp.json()
    if not isinstance(payload, dict):
        raise ValueError(f"Poly Haven yanıtı beklenmedik biçimde ({slug}).")

    # Never select nor_dx (DirectX) — Blender requires OpenGL normal maps (nor_gl).
    channel_specs: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
        ("diffuse", ("Diffuse", "coll1", "col1", "Albedo"), ("jpg", "png")),
        ("normal", ("nor_gl",), ("jpg", "png", "exr")),
        ("roughness", ("Rough",), ("jpg", "png")),
        ("ao", ("AO",), ("jpg", "png")),
        ("metallic", ("Metal", "Metallic"), ("jpg", "png")),
    ]
    if include_displacement:
        channel_specs.append(("displacement", ("Displacement",), ("jpg", "png", "exr")))

    tex_dir.mkdir(parents=True, exist_ok=True)
    downloaded: dict[str, Path] = {}
    filenames: dict[str, str] = {}
    for ch, keys, fmts in channel_specs:
        picked = _pick_file_entry(payload, keys, res, fmts)
        if not picked:
            continue
        fmt, entry = picked
        suffix = "nor_gl" if ch == "normal" else ch
        fname = f"{slug}_{suffix}_{res}.{fmt}"
        dest = tex_dir / fname
        if not dest.is_file():
            _download_atomic(sess, str(entry["url"]), dest, expected_md5=entry.get("md5"))
        downloaded[ch] = dest
        filenames[ch] = fname

    if not downloaded:
        raise RuntimeError(f"Poly Haven '{slug}' için indirilebilir PBR kanalı bulunamadı.")

    meta = {
        "slug": slug,
        "resolution": res,
        "license": LICENSE_LABEL,
        "maps": filenames,
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {
        "name": str(name_or_slug).strip(),
        "slug": slug,
        "resolution": res,
        "license": LICENSE_LABEL,
        "dir": tex_dir,
        "maps": downloaded,
        "cached": False,
    }


def fetch_pbr_hdri(
    name_or_slug: str,
    *,
    resolution: str = "1k",
    cache_dir: Path | None = None,
    session: Any = None,
) -> dict[str, Any]:
    """Fetch a CC0 HDRI environment map from Poly Haven (cached locally)."""
    slug = resolve_hdri_slug(name_or_slug)
    res = _normalize_resolution(resolution)
    root = Path(cache_dir or DEFAULT_PBR_CACHE_DIR)
    hdri_dir = root / "hdris" / slug / res
    meta_path = hdri_dir / "meta.json"

    cached = _load_valid_meta(meta_path)
    if cached and cached.get("file"):
        fpath = hdri_dir / str(cached["file"])
        if fpath.is_file():
            return {
                "name": str(name_or_slug).strip(),
                "slug": slug,
                "resolution": res,
                "license": cached.get("license", LICENSE_LABEL),
                "path": fpath,
                "cached": True,
            }

    sess = _get_session(session)
    api_resp = sess.get(
        POLYHAVEN_FILES_API.format(slug=slug),
        timeout=25,
        headers={"User-Agent": USER_AGENT},
    )
    api_resp.raise_for_status()
    payload = api_resp.json()
    if not isinstance(payload, dict):
        raise ValueError(f"Poly Haven HDRI yanıtı beklenmedik biçimde ({slug}).")

    picked = _pick_file_entry(payload, ("hdri",), res, ("hdr", "exr"))
    if not picked:
        raise RuntimeError(f"Poly Haven '{slug}' için indirilebilir HDRI bulunamadı.")

    fmt, entry = picked
    fname = f"{slug}_{res}.{fmt}"
    dest = hdri_dir / fname
    hdri_dir.mkdir(parents=True, exist_ok=True)
    if not dest.is_file():
        _download_atomic(sess, str(entry["url"]), dest, expected_md5=entry.get("md5"))

    meta = {
        "slug": slug,
        "resolution": res,
        "license": LICENSE_LABEL,
        "file": fname,
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return {
        "name": str(name_or_slug).strip(),
        "slug": slug,
        "resolution": res,
        "license": LICENSE_LABEL,
        "path": dest,
        "cached": False,
    }


def _read_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _scan_local_texture_folder(folder: Path, project_root: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    if not folder.is_dir():
        return found
    for p in sorted(folder.iterdir()):
        if not p.is_file() or p.suffix.lower() not in _LOCAL_EXTS:
            continue
        stem = p.stem.lower()
        for ch, tokens in _LOCAL_CHANNEL_TOKENS.items():
            if ch in found:
                continue
            if any(tok == stem or f"_{tok}" in stem or f"-{tok}" in stem for tok in tokens):
                found[ch] = p.relative_to(project_root).as_posix()
                break
    return found


def ensure_project_pbr_kit(project_dir: Path) -> Path:
    """Copy ``blender_pbr_kit.py`` into ``<project_dir>/blender/_studio_pbr_kit.py``."""
    target_dir = Path(project_dir) / "blender"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "_studio_pbr_kit.py"
    src_bytes = PBR_KIT_SOURCE.read_bytes()
    if not target.is_file() or target.read_bytes() != src_bytes:
        target.write_bytes(src_bytes)
    return target


def ensure_project_cinema_kit(project_dir: Path) -> Path:
    """Copy ``blender_cinema_kit.py`` into ``<project_dir>/blender/_studio_cinema_kit.py``."""
    target_dir = Path(project_dir) / "blender"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "_studio_cinema_kit.py"
    src_bytes = CINEMA_KIT_SOURCE.read_bytes()
    if not target.is_file() or target.read_bytes() != src_bytes:
        target.write_bytes(src_bytes)
    return target


def ensure_project_voxel_kit(project_dir: Path) -> Path:
    """Copy ``blender_voxel_kit.py`` into ``<project_dir>/blender/_studio_voxel_kit.py``."""
    target_dir = Path(project_dir) / "blender"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "_studio_voxel_kit.py"
    src_bytes = VOXEL_KIT_SOURCE.read_bytes()
    if not target.is_file() or target.read_bytes() != src_bytes:
        target.write_bytes(src_bytes)
    return target


def prepare_project_pbr_assets(
    project_dir: Path,
    *,
    textures: list[str] | None = None,
    hdri: str | None = None,
    models: list[str] | None = None,
    resolution: str | None = None,
    cache_dir: Path | None = None,
    include_displacement: bool = False,
    progress: Callable[[int, str], None] | None = None,
    session: Any = None,
) -> dict[str, Any]:
    """Fetch declared CC0 PBR textures, HDRIs, and glTF 3D models and package them inside a Blender project."""
    root = Path(project_dir).resolve()
    manifest = _read_json_dict(root / "blender_manifest.json")
    timeline = _read_json_dict(root / "src" / "timeline.json") or _read_json_dict(root / "timeline.json")

    raw_textures: list[str] = []
    if textures is not None:
        raw_textures = [str(t).strip() for t in textures if str(t).strip()]
    else:
        for src in (manifest.get("pbr_textures"), timeline.get("pbrTextures"), timeline.get("pbr_textures")):
            if isinstance(src, list):
                raw_textures.extend(str(t).strip() for t in src if str(t).strip())
            elif isinstance(src, str) and src.strip():
                raw_textures.extend(x.strip() for x in src.split(",") if x.strip())
    requested_textures = list(dict.fromkeys(raw_textures))

    raw_models: list[str] = []
    if models is not None:
        raw_models = [str(m).strip() for m in models if str(m).strip()]
    else:
        for src in (manifest.get("pbr_models"), timeline.get("pbrModels"), timeline.get("pbr_models")):
            if isinstance(src, list):
                raw_models.extend(str(m).strip() for m in src if str(m).strip())
            elif isinstance(src, str) and src.strip():
                raw_models.extend(x.strip() for x in src.split(",") if x.strip())
    requested_models = list(dict.fromkeys(raw_models))

    requested_hdri = hdri
    if requested_hdri is None:
        cand_h = manifest.get("pbr_hdri") or timeline.get("pbrHdri") or timeline.get("pbr_hdri")
        if isinstance(cand_h, str) and cand_h.strip():
            requested_hdri = cand_h.strip()

    eff_res = _normalize_resolution(
        resolution
        or manifest.get("pbr_resolution")
        or timeline.get("pbrResolution")
        or timeline.get("pbr_resolution")
        or "1k"
    )

    warnings: list[str] = []
    index_textures: dict[str, Any] = {}
    index_hdris: dict[str, Any] = {}
    index_models: dict[str, Any] = {}
    default_hdri_entry: dict[str, Any] | None = None
    kit_path: Path | None = None
    cinema_kit_path: Path | None = None
    voxel_kit_path: Path | None = None

    has_blender_dir = (root / "blender").is_dir()
    if has_blender_dir or requested_textures or requested_hdri or requested_models:
        kit_path = ensure_project_pbr_kit(root)
        if CINEMA_KIT_SOURCE.is_file():
            cinema_kit_path = ensure_project_cinema_kit(root)
        if VOXEL_KIT_SOURCE.is_file():
            voxel_kit_path = ensure_project_voxel_kit(root)

    tex_base = root / "blender" / "textures"
    hdri_base = root / "blender" / "hdri"
    models_base = root / "blender" / "models"

    for idx, tex_name in enumerate(requested_textures, start=1):
        safe_key = re.sub(r"[^a-zA-Z0-9_-]+", "_", tex_name).strip("_") or f"tex_{idx}"
        if progress:
            progress(6, f"CC0 PBR doku hazırlanıyor ({idx}/{len(requested_textures)}): {tex_name}...")
        try:
            fetched = fetch_pbr_texture(
                tex_name,
                resolution=eff_res,
                cache_dir=cache_dir,
                include_displacement=include_displacement,
                session=session,
            )
            dest_dir = tex_base / safe_key
            dest_dir.mkdir(parents=True, exist_ok=True)
            rel_maps: dict[str, str] = {}
            for ch, src_path in fetched["maps"].items():
                dst = dest_dir / src_path.name
                shutil.copy2(src_path, dst)
                rel_maps[ch] = dst.relative_to(root).as_posix()
            index_textures[tex_name] = {
                "slug": fetched["slug"],
                "resolution": fetched["resolution"],
                "license": fetched["license"],
                "maps": rel_maps,
            }
        except Exception as exc:
            warnings.append(f"PBR doku atlandı ({tex_name}): {exc}")

    if requested_hdri:
        safe_h = re.sub(r"[^a-zA-Z0-9_-]+", "_", requested_hdri).strip("_") or "world"
        if progress:
            progress(7, f"CC0 HDRI ortam ışığı hazırlanıyor: {requested_hdri}...")
        try:
            fetched_h = fetch_pbr_hdri(
                requested_hdri,
                resolution=eff_res,
                cache_dir=cache_dir,
                session=session,
            )
            hdri_base.mkdir(parents=True, exist_ok=True)
            dst_h = hdri_base / f"{safe_h}{fetched_h['path'].suffix}"
            shutil.copy2(fetched_h["path"], dst_h)
            entry_h = {
                "name": requested_hdri,
                "slug": fetched_h["slug"],
                "resolution": fetched_h["resolution"],
                "license": fetched_h["license"],
                "path": dst_h.relative_to(root).as_posix(),
            }
            index_hdris[requested_hdri] = entry_h
            default_hdri_entry = entry_h
        except Exception as exc:
            warnings.append(f"PBR HDRI atlandı ({requested_hdri}): {exc}")

    for idx, model_name in enumerate(requested_models, start=1):
        safe_m = re.sub(r"[^a-zA-Z0-9_-]+", "_", model_name).strip("_") or f"model_{idx}"
        if progress:
            progress(7, f"CC0 3D model hazırlanıyor ({idx}/{len(requested_models)}): {model_name}...")
        try:
            fetched_m = fetch_pbr_model(
                model_name,
                resolution=eff_res,
                cache_dir=cache_dir,
                session=session,
            )
            dest_dir = models_base / safe_m
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            dest_dir.mkdir(parents=True, exist_ok=True)
            for rel_f in fetched_m["files"]:
                safe_rel = _safe_rel_model_path(rel_f)
                src_f = fetched_m["dir"] / safe_rel
                dst_f = dest_dir / safe_rel
                dst_f.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_f, dst_f)
            gltf_dst = dest_dir / fetched_m["gltf_rel"]
            index_models[model_name] = {
                "slug": fetched_m["slug"],
                "resolution": fetched_m["resolution"],
                "license": fetched_m["license"],
                "gltf": gltf_dst.relative_to(root).as_posix(),
            }
        except Exception as exc:
            warnings.append(f"PBR 3D model atlandı ({model_name}): {exc}")

    # Preserve any user-supplied glTF/GLB models already placed in blender/models/
    if models_base.is_dir():
        for sub in sorted(models_base.iterdir()):
            if not sub.is_dir() or sub.name.startswith(".") or sub.name in index_models:
                continue
            cands = sorted(list(sub.glob("*.gltf")) + list(sub.glob("*.glb")))
            if cands:
                index_models[sub.name] = {
                    "slug": sub.name,
                    "resolution": "local",
                    "license": "local",
                    "gltf": cands[0].relative_to(root).as_posix(),
                }

    # Preserve any user-supplied texture folders already placed in blender/textures/
    if tex_base.is_dir():
        for sub in sorted(tex_base.iterdir()):
            if not sub.is_dir() or sub.name.startswith("."):
                continue
            if sub.name in index_textures:
                continue
            local_maps = _scan_local_texture_folder(sub, root)
            if local_maps:
                index_textures[sub.name] = {
                    "slug": sub.name,
                    "resolution": "local",
                    "license": "local",
                    "maps": local_maps,
                }

    index_path: Path | None = None
    if requested_textures or requested_hdri or requested_models or index_textures or index_models or (tex_base / "pbr_index.json").is_file():
        tex_base.mkdir(parents=True, exist_ok=True)
        index_path = tex_base / "pbr_index.json"
        payload = {
            "resolution": eff_res,
            "license": LICENSE_LABEL,
            "textures": index_textures,
            "hdri": default_hdri_entry,
            "hdris": index_hdris,
            "models": index_models,
        }
        index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "kit_path": kit_path,
        "cinema_kit_path": cinema_kit_path,
        "voxel_kit_path": voxel_kit_path,
        "index_path": index_path,
        "textures": index_textures,
        "models": index_models,
        "hdri": default_hdri_entry,
        "warnings": warnings,
    }


def _main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CC0 Poly Haven PBR Doku & HDRI Hazırlayıcı")
    parser.add_argument("--list", action="store_true", help="Hazır CC0 preset listesini göster")
    parser.add_argument("--project", type=str, help="Hedef Blender proje klasörü")
    parser.add_argument("--textures", type=str, default="", help="Virgülle ayrılmış doku preset/slug listesi")
    parser.add_argument("--models", type=str, default="", help="Virgülle ayrılmış 3D glTF model preset/slug listesi")
    parser.add_argument("--hdri", type=str, default=None, help="HDRI preset/slug adı")
    parser.add_argument("--resolution", type=str, default="1k", choices=_VALID_RESOLUTIONS)
    parser.add_argument("--displacement", action="store_true", help="Displacement haritasını da indir")
    args = parser.parse_args(argv)

    if args.list:
        print(json.dumps(list_presets(), ensure_ascii=False, indent=2))
        return 0

    tex_list = [x.strip() for x in args.textures.split(",") if x.strip()]
    model_list = [x.strip() for x in args.models.split(",") if x.strip()]
    if args.project:
        res = prepare_project_pbr_assets(
            Path(args.project),
            textures=tex_list if args.textures else None,
            models=model_list if args.models else None,
            hdri=args.hdri,
            resolution=args.resolution,
            include_displacement=args.displacement,
        )
        summary = {
            "kit_path": str(res["kit_path"]) if res["kit_path"] else None,
            "cinema_kit_path": str(res["cinema_kit_path"]) if res["cinema_kit_path"] else None,
            "index_path": str(res["index_path"]) if res["index_path"] else None,
            "textures": list(res["textures"].keys()),
            "models": list(res["models"].keys()),
            "hdri": res["hdri"]["path"] if res["hdri"] else None,
            "warnings": res["warnings"],
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    out: dict[str, Any] = {"textures": {}, "models": {}, "hdri": None}
    for t in tex_list:
        info = fetch_pbr_texture(t, resolution=args.resolution, include_displacement=args.displacement)
        out["textures"][t] = {k: str(v) for k, v in info["maps"].items()}
    for m in model_list:
        minfo = fetch_pbr_model(m, resolution=args.resolution)
        out["models"][m] = str(minfo["gltf_path"])
    if args.hdri:
        hinfo = fetch_pbr_hdri(args.hdri, resolution=args.resolution)
        out["hdri"] = str(hinfo["path"])
    if not tex_list and not model_list and not args.hdri:
        parser.print_help()
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())

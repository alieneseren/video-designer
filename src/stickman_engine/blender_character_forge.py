"""
blender_character_forge.py
==========================
High-Level Controller for Bespoke Channel 3D Character Generation.
Orchestrates Blender headless character forging, SMPL-22 auto-rigging,
and channel asset catalog registration.
"""

import os
import sys
import shutil
import logging
import subprocess
from pathlib import Path
from typing import Dict, Any, List, Optional

logger = logging.getLogger("BlenderCharacterForge")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")

_ENGINE_DIR = Path(__file__).resolve().parent
_PROJ_ROOT = _ENGINE_DIR.parent.parent
_CHARACTERS_ROOT = _PROJ_ROOT / "assets" / "characters"
_SCRIPT_PATH = _ENGINE_DIR / "blender_scripts" / "forge_character_asset.py"


def detect_blender_binary() -> Optional[str]:
    """Finds the Blender executable on macOS, Linux, or custom environment paths."""
    # 1. Environment variable override
    env_blender = os.environ.get("BLENDER_PATH")
    if env_blender and os.path.isfile(env_blender) and os.access(env_blender, os.X_OK):
        return env_blender

    # 2. PATH lookup
    path_blender = shutil.which("blender")
    if path_blender:
        return path_blender

    # 3. Standard macOS Application path
    mac_app = "/Applications/Blender.app/Contents/MacOS/Blender"
    if os.path.isfile(mac_app) and os.access(mac_app, os.X_OK):
        return mac_app

    # 4. Standard Linux paths
    linux_paths = ["/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"]
    for lp in linux_paths:
        if os.path.isfile(lp) and os.access(lp, os.X_OK):
            return lp

    return None


# Archetype mappings based on channel topic categories
TOPIC_ARCHETYPES = {
    "simulation": ["scientist", "engineer", "philosopher"],
    "ya_soyle_olsaydi": ["scientist", "engineer", "philosopher"],
    "science": ["scientist", "engineer", "analyst"],
    "space": ["scientist", "engineer", "general"],
    "aviation": ["pilot", "engineer", "general"],
    "tactical": ["pilot", "general", "engineer"],
    "finance": ["analyst", "general", "philosopher"],
    "reddit_stories": ["general", "philosopher", "analyst"],
    "history": ["philosopher", "general", "scientist"],
    "default": ["general", "scientist", "philosopher"]
}


class BlenderCharacterForge:
    """
    Manages generation and storage of 3D characters per channel.
    """

    def __init__(self, root_dir: Optional[Path] = None):
        self.root_dir = root_dir or _CHARACTERS_ROOT
        self.root_dir.mkdir(parents=True, exist_ok=True)
        self.blender_bin = detect_blender_binary()

        if self.blender_bin:
            logger.info(f"🎨 [BlenderCharacterForge] Ready with Blender: {self.blender_bin}")
        else:
            logger.warning("⚠️ [BlenderCharacterForge] Blender executable not found! Fallback mode active.")

    def is_available(self) -> bool:
        return self.blender_bin is not None

    def get_character_paths(self, channel_id: str, archetype: str) -> Dict[str, Path]:
        """Returns standard file paths for a channel's character."""
        channel_dir = self.root_dir / channel_id
        channel_dir.mkdir(parents=True, exist_ok=True)
        return {
            "blend": channel_dir / f"{archetype}.blend",
            "preview": channel_dir / f"preview_{archetype}.png",
            "metadata": channel_dir / f"{archetype}.json"
        }

    def character_exists(self, channel_id: str, archetype: str) -> bool:
        paths = self.get_character_paths(channel_id, archetype)
        return paths["blend"].exists() and paths["preview"].exists()

    def forge_character(
        self,
        channel_id: str,
        archetype: str = "general",
        style: str = "stylized_3d",
        palette: str = "blue",
        force: bool = False
    ) -> Optional[Dict[str, Any]]:
        """
        Synthesizes a bespoke 3D character for the specified channel using Blender headless.
        """
        paths = self.get_character_paths(channel_id, archetype)

        if not force and self.character_exists(channel_id, archetype):
            logger.info(f"✨ [BlenderCharacterForge] Character '{archetype}' already exists for channel '{channel_id}'.")
            return {
                "channel_id": channel_id,
                "archetype": archetype,
                "blend_path": str(paths["blend"]),
                "preview_path": str(paths["preview"]),
                "status": "cached"
            }

        if not self.is_available():
            logger.error("❌ [BlenderCharacterForge] Cannot forge character: Blender not found.")
            return None

        cmd = [
            self.blender_bin,
            "--background",
            "--python", str(_SCRIPT_PATH),
            "--",
            "--archetype", archetype,
            "--style", style,
            "--palette", palette,
            "--out_blend", str(paths["blend"]),
            "--out_preview", str(paths["preview"])
        ]

        logger.info(f"🔨 [BlenderCharacterForge] Forging 3D character: {channel_id} -> {archetype}...")
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=True)
            logger.info(f"✅ [BlenderCharacterForge] Character successfully created: {paths['blend']}")
            return {
                "channel_id": channel_id,
                "archetype": archetype,
                "blend_path": str(paths["blend"]),
                "preview_path": str(paths["preview"]),
                "status": "created"
            }
        except subprocess.CalledProcessError as e:
            logger.error(f"❌ [BlenderCharacterForge] Blender forge failed: {e.stderr or e.stdout}")
            return None

    def forge_channel_cast(
        self,
        channel_id: str,
        topic_category: str = "simulation",
        force: bool = False
    ) -> Dict[str, Any]:
        """
        Synthesizes the complete character cast for a new or existing channel.
        """
        archetypes = TOPIC_ARCHETYPES.get(topic_category.lower(), TOPIC_ARCHETYPES["default"])
        logger.info(f"🎭 [BlenderCharacterForge] Forging cast for channel '{channel_id}' ({topic_category}): {archetypes}")

        results = {}
        for arch in archetypes:
            res = self.forge_character(channel_id=channel_id, archetype=arch, force=force)
            if res:
                results[arch] = res

        return {
            "channel_id": channel_id,
            "topic_category": topic_category,
            "cast": results,
            "total_forged": len(results)
        }


if __name__ == "__main__":
    forge = BlenderCharacterForge()
    print("Blender Available:", forge.is_available())
    res = forge.forge_channel_cast("ya_soyle_olsaydi", "simulation")
    print("Cast Result:", res)

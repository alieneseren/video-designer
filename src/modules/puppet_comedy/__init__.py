"""Isolated 2D Vector Puppet Comedy Shorts Studio."""

from pathlib import Path

MODULE_DIR = Path(__file__).resolve().parent
BASE_DIR = MODULE_DIR.parents[2]
EPISODES_DIR = MODULE_DIR / "episodes"
RENDERER_DIR = MODULE_DIR / "renderer"
OUTPUT_DIR = BASE_DIR / "output" / "puppet_comedy"

__all__ = [
    "MODULE_DIR",
    "BASE_DIR",
    "EPISODES_DIR",
    "RENDERER_DIR",
    "OUTPUT_DIR",
]

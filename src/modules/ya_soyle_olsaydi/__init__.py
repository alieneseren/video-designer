"""
Ya Şöyle Olsaydı? - Educational Satire Channel Engine
"""

from .prompt_templates import build_what_if_script_prompt, SYSTEM_PROMPT
from .dynamic_scene_synthesizer import DynamicSceneSynthesizer

__all__ = ["build_what_if_script_prompt", "SYSTEM_PROMPT", "DynamicSceneSynthesizer"]

import json
import logging
from typing import Dict, Any, List

logger = logging.getLogger("SatireScriptEngine")

class SatireScriptEngine:
    """
    Generates structured 'Explain Like I'm 5' satirical narrative arcs
    for corporate, finance, and tech scandals in the Crayon Capital format.
    """

    def __init__(self):
        pass

    def build_sample_satire_script(self, topic: str = "The Nvidia GPU Monopoly") -> Dict[str, Any]:
        """
        Creates a high-retention corporate satire script with visual metaphors,
        caricature puppet states, and kinetic evidence callouts.
        """
        clean_topic = topic.strip()
        return {
            "title": f"{clean_topic} Explained Like You're 5",
            "channel_badge": "CRAYON SATIRE",
            "scenes": [
                {
                    "scene_index": 0,
                    "duration_sec": 4.5,
                    "setpiece": "keynote_stage",
                    "narration": "Meet Jensen. He doesn't just sell shovels in an AI gold rush. He owns the only shovel factory on planet Earth.",
                    "puppet": {
                        "archetype": "tech_ceo",
                        "name": "Jensen",
                        "pose": "keynote_preach",
                        "outfit": "leather_jacket",
                        "scale": 1.15,
                        "positionX": 50,
                        "positionY": 65,
                        "holdingProp": "gpu_chip"
                    },
                    "headline": "THE SHUTTER FACTORY"
                },
                {
                    "scene_index": 1,
                    "duration_sec": 7.5,
                    "setpiece": "chessboard",
                    "narration": "Imagine playing a game of chess, except every time your opponent makes a move, they have to pay you thirty thousand dollars for each pawn.",
                    "puppet": {
                        "archetype": "tech_ceo",
                        "name": "Jensen",
                        "pose": "idle",
                        "outfit": "leather_jacket",
                        "scale": 1.05,
                        "positionX": 35,
                        "positionY": 60,
                        "holdingProp": "money_bag"
                    },
                    "secondary_puppet": {
                        "archetype": "wall_st_banker",
                        "name": "Wall Street",
                        "pose": "boardroom_sweat",
                        "outfit": "suit_tie",
                        "scale": 1.0,
                        "positionX": 68,
                        "positionY": 62,
                        "isFlipped": True
                    },
                    "headline": "THE CHESSBOARD TRAP"
                },
                {
                    "scene_index": 2,
                    "duration_sec": 8.5,
                    "setpiece": "boardroom",
                    "narration": "Behind closed executive doors, competitors begged for chips. But then, an internal confidential memo leaked straight to the regulators.",
                    "document": {
                        "documentTitle": "INTERNAL EMAIL // SUBJECT: ALLOCATION",
                        "documentSnippet": "If Microsoft buys from AMD, cut their Blackwell delivery quota by eighty percent immediately.",
                        "highlightWords": ["cut", "Blackwell", "delivery", "quota", "by", "eighty", "percent"],
                        "highlighterColor": "lime",
                        "stampText": "LEAKED",
                        "stampColor": "red"
                    },
                    "puppet": {
                        "archetype": "tech_ceo",
                        "name": "Jensen",
                        "pose": "boardroom_sweat",
                        "outfit": "leather_jacket",
                        "scale": 0.95,
                        "positionX": 80,
                        "positionY": 65
                    },
                    "headline": "THE SMOKING GUN"
                },
                {
                    "scene_index": 3,
                    "duration_sec": 7.0,
                    "setpiece": "chessboard",
                    "narration": "The Department of Justice slammed down formal antitrust subpoenas. The King piece was officially in check.",
                    "puppet": {
                        "archetype": "tech_ceo",
                        "name": "Jensen",
                        "pose": "chess_collapse",
                        "outfit": "leather_jacket",
                        "scale": 1.1,
                        "positionX": 45,
                        "positionY": 62
                    },
                    "secondary_puppet": {
                        "archetype": "regulator",
                        "name": "Regulator",
                        "pose": "accusing",
                        "outfit": "judge_robe",
                        "scale": 1.05,
                        "positionX": 80,
                        "positionY": 58,
                        "isFlipped": True,
                        "holdingProp": "gavel"
                    },
                    "headline": "CHECKMATE BY REGULATORS"
                },
                {
                    "scene_index": 4,
                    "duration_sec": 6.0,
                    "setpiece": "keynote_stage",
                    "narration": "So can anyone actually break the AI monopoly, or are we all just playing on Jensen's board? Tell me in the comments.",
                    "puppet": {
                        "archetype": "tech_ceo",
                        "name": "Jensen",
                        "pose": "talking",
                        "outfit": "leather_jacket",
                        "scale": 1.1,
                        "positionX": 50,
                        "positionY": 65,
                        "holdingProp": "gpu_chip"
                    },
                    "headline": "WHO WINS?"
                }
            ]
        }

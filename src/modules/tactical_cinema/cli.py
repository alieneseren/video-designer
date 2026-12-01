#!/usr/bin/env python3
"""
cli.py
======
Autonomous Command-Line Interface for Tactical Crayon Cinema Production.
Allows single-command generation of 9:16 60 FPS multi-shot tactical military reels.

Usage:
  python -m src.modules.tactical_cinema.cli \
    --title "BVR ENGAGEMENT AUDIT" \
    --dialogue "Radar kilitlendi! Rota sıfır kırk beş." \
    --route "Ankara,Kiev,Warsaw" \
    --output "final_tactical_reel.mp4"
"""

import sys
import argparse
import logging
from pathlib import Path

from .tactical_scene_producer import TacticalCinemaProducer
from src.modules.world_map.map_route_engine import WorldMapRouteEngine

logger = logging.getLogger("TacticalCinemaCLI")
logging.basicConfig(level=logging.INFO, format="[%(asctime)s] [%(levelname)s] %(message)s")


def main():
    parser = argparse.ArgumentParser(description="Autonomous Tactical Crayon Cinema Generator")
    parser.add_argument("--title", type=str, default="AIR COMBAT AUDIT // BVR ENGAGEMENT")
    parser.add_argument("--dialogue", type=str, default="Radar kilitlendi! Rota sıfır kırk beş, hedef yirmi sekiz mil mesafede tespit edildi.")
    parser.add_argument("--callsign", type=str, default="VIPER 1-1")
    parser.add_argument("--route", type=str, default=None, help="Optional comma-separated cities (e.g. 'Ankara,Warsaw')")
    parser.add_argument("--output", type=str, default="tactical_cinema_final.mp4")
    parser.add_argument("--fps", type=int, default=60)
    args = parser.parse_args()

    producer = TacticalCinemaProducer()
    cockpit_vid = producer.render_tactical_scene(
        mission_title=args.title,
        dialogue=args.dialogue,
        callsign=args.callsign,
        output_filename=args.output,
        fps=args.fps
    )

    if args.route:
        cities = [c.strip() for c in args.route.split(",") if c.strip()]
        if len(cities) >= 2:
            logger.info(f"🌍 [TacticalCLI] Generating accompanying 3D World Map route for: {cities}...")
            map_engine = WorldMapRouteEngine()
            route_vid = map_engine.render_route(
                cities=cities,
                vehicle="jet",
                style="tactical",
                duration_sec=3.0,
                fps=args.fps,
                resolution=(1080, 1920)
            )
            logger.info(f"✅ Route scene ready: {route_vid}")

    print(f"🎬 [TacticalCLI] Master video generated successfully: {cockpit_vid}")


if __name__ == "__main__":
    main()

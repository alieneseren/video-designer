"""
world_map module
================
Autonomous 3D Global Map Route Simulation System.
"""

from .map_route_engine import WorldMapRouteEngine
from .cities_db import lookup_city, CITIES_COORDINATES

__all__ = ["WorldMapRouteEngine", "lookup_city", "CITIES_COORDINATES"]

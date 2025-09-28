
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
import math
import random

@dataclass
class Node:
    id: str
    x: float
    y: float

@dataclass
class Edge:
    u: str
    v: str
    distance_km: float
    speed_kmh: float
    green_zone: bool = False
    construction: bool = False
    bottleneck: bool = False
    one_way: bool = False

@dataclass
class Graph:
    nodes: Dict[str, Node] = field(default_factory=dict)
    adj: Dict[str, List[Edge]] = field(default_factory=dict)

    def add_node(self, node: Node):
        self.nodes[node.id] = node
        self.adj.setdefault(node.id, [])

    def add_edge(self, e: Edge):
        self.adj.setdefault(e.u, []).append(e)
        if not e.one_way:
            self.adj.setdefault(e.v, []).append(Edge(
                u=e.v, v=e.u, distance_km=e.distance_km, speed_kmh=e.speed_kmh,
                green_zone=e.green_zone, construction=e.construction, bottleneck=e.bottleneck, one_way=False
            ))

    def neighbors(self, u: str) -> List[Edge]:
        return self.adj.get(u, [])

    def heuristic_time_s(self, a: str, b: str) -> float:
        """Euclidean straight-line heuristic converted to seconds at 60 km/h default."""
        na, nb = self.nodes[a], self.nodes[b]
        dx, dy = na.x - nb.x, na.y - nb.y
        d_km = math.hypot(dx, dy)
        speed_kmh = 60.0
        return (d_km / speed_kmh) * 3600.0

@dataclass
class Vehicle:
    id: str
    loc: str
    fuel: str  # 'diesel', 'hybrid', 'ev'
    busy: bool = False
    route: List[str] = field(default_factory=list)   # node ids for current leg
    remaining_route: List[str] = field(default_factory=list)
    assigned_task: Optional[str] = None
    time_to_next_edge_s: float = 0.0

@dataclass
class Task:
    id: str
    origin: str
    dest: str
    priority: str   # 'P0','P1','P2'
    ready_at: int   # seconds since sim start
    status: str = "waiting"  # waiting, enroute_pickup, picking, enroute_drop, done
    assigned_vehicle: Optional[str] = None
    t_assigned: Optional[int] = None
    t_arrived_origin: Optional[int] = None
    t_arrived_dest: Optional[int] = None

class TrafficModel:
    """Simple dynamic traffic multipliers by edge key (u,v)."""
    def __init__(self, base_multiplier: float = 1.0, seed: int = 7):
        self.base = base_multiplier
        random.seed(seed)
        self.bump_edges = {}

    def tick(self, t: int):
        # Decay bumps
        remove = []
        for k, (mul, until) in self.bump_edges.items():
            if t >= until: remove.append(k)
        for k in remove:
            self.bump_edges.pop(k, None)

    def multiplier(self, u: str, v: str) -> float:
        return self.bump_edges.get((u, v), (self.base, 0))[0]

    def incident(self, u: str, v: str, mul: float, duration_s: int, now: int):
        self.bump_edges[(u, v)] = (mul, now + duration_s)
        # Make symmetric
        self.bump_edges[(v, u)] = (mul, now + duration_s)

EMISSION_FACTORS = {
    # grams CO2 per km
    "diesel": 270.0,
    "hybrid": 120.0,  # approximate under city drive
    "ev": 0.0         # tailpipe; consider grid mix externally
}

IDLE_G_PER_S = {
    "diesel": 2.0,
    "hybrid": 0.8,
    "ev": 0.0
}

def edge_time_s(edge: Edge, traffic_mul: float = 1.0) -> float:
    speed = max(5.0, edge.speed_kmh) / traffic_mul  # traffic reduces effective speed
    return (edge.distance_km / speed) * 3600.0

def edge_emissions_g(edge: Edge, fuel: str, stop_penalty_s: float = 0.0) -> float:
    base = EMISSION_FACTORS.get(fuel, 250.0) * edge.distance_km
    idle = IDLE_G_PER_S.get(fuel, 1.5) * stop_penalty_s
    return base + idle

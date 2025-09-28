
from typing import Dict, List, Optional, Tuple, Set
from heapq import heappush, heappop
from .models import Graph, Edge, Vehicle, edge_time_s, edge_emissions_g

class Router:
    def __init__(self, graph: Graph, emission_lambda: float = 0.3, policies: Optional[Dict]=None):
        self.g = graph
        self.lmb = emission_lambda
        self.policies = policies or {"respect_green_zones": True, "ev_green_zone_discount": 0.7}
        self.traffic_callback = None  # function(u,v)->multiplier

    def set_traffic_callback(self, f):
        self.traffic_callback = f

    def cost(self, edge: Edge, fuel: str) -> float:
        mul = 1.0
        if self.traffic_callback:
            mul = self.traffic_callback(edge.u, edge.v) or 1.0
        t = edge_time_s(edge, mul)
        # assume small stop penalty at intersections (5s)
        stop_s = 5.0 if edge.bottleneck else 2.0
        e = edge_emissions_g(edge, fuel, stop_s)
        green_pen = 0.0
        if edge.green_zone and self.policies.get("respect_green_zones", True):
            if fuel == "ev":
                green_pen = 0.0 if self.policies.get("ev_green_zone_discount", 0.7) < 0.2 else 0.0
            else:
                green_pen = 60.0  # soft seconds penalty for ICEs in green zones
        if edge.construction:
            t *= 1.4
        if edge.bottleneck:
            t *= 1.25
        return t + self.lmb * e + green_pen

    def astar(self, start: str, goal: str, fuel: str) -> Optional[List[str]]:
        if start == goal: return [start]
        openh: List[Tuple[float, str]] = []
        heappush(openh, (0.0, start))
        gscore: Dict[str, float] = {start: 0.0}
        came: Dict[str, Optional[str]] = {start: None}
        closed: Set[str] = set()
        while openh:
            _, u = heappop(openh)
            if u in closed: 
                continue
            closed.add(u)
            if u == goal:
                # reconstruct
                path = []
                cur = u
                while cur is not None:
                    path.append(cur)
                    cur = came[cur]
                return list(reversed(path))
            for e in self.g.neighbors(u):
                v = e.v
                if v in closed: 
                    continue
                c = self.cost(e, fuel)
                tentative = gscore[u] + c
                if tentative < gscore.get(v, float("inf")):
                    gscore[v] = tentative
                    came[v] = u
                    heur = self.g.heuristic_time_s(v, goal)  # optimistic
                    heappush(openh, (tentative + heur, v))
        return None

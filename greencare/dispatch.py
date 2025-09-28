
from typing import List, Dict, Optional, Tuple
from .models import Vehicle, Task, Graph
from .routing import Router

PRIO_ORDER = {"P0": 0, "P1": 1, "P2": 2}

def estimate_eta_s(router: Router, g: Graph, veh: Vehicle, node: str) -> float:
    path = router.astar(veh.loc, node, veh.fuel)
    if not path or len(path) < 2:
        return float("inf")
    # Sum raw time components (no emission term) to estimate ETA
    t = 0.0
    for i in range(len(path)-1):
        # Find edge
        for e in g.neighbors(path[i]):
            if e.v == path[i+1]:
                mul = 1.0
                if router.traffic_callback:
                    mul = router.traffic_callback(e.u, e.v) or 1.0
                # approximate pure time
                speed = max(5.0, e.speed_kmh) / mul
                t += (e.distance_km / speed) * 3600.0
                break
    return t

def greedy_assign(vehicles: List[Vehicle], tasks: List[Task], router: Router, g: Graph, now: int) -> List[Tuple[str, str]]:
    """Return list of (veh_id, task_id) to assign. Greedy by (priority, ETA)."""
    idle = [v for v in vehicles if not v.busy]
    candidates = [t for t in tasks if t.status == "waiting" and t.ready_at <= now]
    # sort by priority
    candidates.sort(key=lambda t: PRIO_ORDER.get(t.priority, 3))
    pairs = []
    taken_v = set()
    taken_t = set()
    for task in candidates:
        best = None
        best_eta = float("inf")
        for v in idle:
            if v.id in taken_v: 
                continue
            eta = estimate_eta_s(router, g, v, task.origin)
            score = (PRIO_ORDER.get(task.priority, 3), eta)
            if eta < best_eta:
                best_eta = eta
                best = v
        if best is not None:
            pairs.append((best.id, task.id))
            taken_v.add(best.id)
            taken_t.add(task.id)
    return pairs

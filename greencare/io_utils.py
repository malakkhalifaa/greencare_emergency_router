
import json
from typing import Dict, List
from .models import Graph, Node, Edge, Vehicle, Task

def load_graph(path: str) -> Graph:
    with open(path, "r") as f:
        data = json.load(f)
    g = Graph()
    for nd in data["nodes"]:
        g.add_node(Node(id=nd["id"], x=nd["x"], y=nd["y"]))
    for ed in data["edges"]:
        g.add_edge(Edge(
            u=ed["u"], v=ed["v"],
            distance_km=ed["distance_km"], speed_kmh=ed["speed_kmh"],
            green_zone=ed.get("green_zone", False),
            construction=ed.get("construction", False),
            bottleneck=ed.get("bottleneck", False),
            one_way=ed.get("one_way", False),
        ))
    return g

def load_tasks(path: str) -> List[Task]:
    with open(path, "r") as f:
        arr = json.load(f)
    tasks = []
    for t in arr:
        tasks.append(Task(
            id=t["id"], origin=t["origin"], dest=t["dest"],
            priority=t.get("priority", "P1"), ready_at=int(t.get("ready_at", 0))
        ))
    return tasks

def load_config(path: str) -> Dict:
    with open(path, "r") as f:
        return json.load(f)

def vehicles_from_config(cfg: Dict) -> List[Vehicle]:
    vs = []
    for v in cfg.get("vehicles", []):
        vs.append(Vehicle(id=v["id"], loc=v["start_node"], fuel=v.get("fuel","diesel")))
    return vs


from typing import List, Dict, Optional
from dataclasses import asdict
import csv, os, math, random

from .models import Graph, Node, Edge, Vehicle, Task, TrafficModel, edge_time_s, edge_emissions_g
from .routing import Router
from .dispatch import greedy_assign, PRIO_ORDER

class Simulation:
    def __init__(self, graph: Graph, vehicles: List[Vehicle], tasks: List[Task],
                 emission_lambda: float, policies: Dict, config: Dict, outdir: str):
        self.g = graph
        self.vehicles = {v.id: v for v in vehicles}
        self.tasks = {t.id: t for t in tasks}
        self.router = Router(graph, emission_lambda, policies)
        self.traffic = TrafficModel(seed=config.get("seed", 7))
        self.router.set_traffic_callback(self.traffic.multiplier)
        self.now = 0
        self.reroute_interval = config.get("reroute_interval_s", 30)
        self.dispatch_interval = config.get("dispatch_interval_s", 10)
        self.last_reroute = -10**9
        self.last_dispatch = -10**9
        self.outdir = outdir
        os.makedirs(outdir, exist_ok=True)
        self.events_path = os.path.join(outdir, "events.log")
        self.routes_path = os.path.join(outdir, "routes.csv")
        self.metrics_path = os.path.join(outdir, "metrics.csv")
        # accounting
        self.route_rows = []
        self.total_emissions_g = 0.0
        self.low_emission_km = 0.0
        self.total_km = 0.0
        self.random = random.Random(config.get("seed", 7))
        self.sla = config.get("sla_seconds", {"P0":480, "P1":900, "P2":1800})

    def log(self, msg: str):
        with open(self.events_path, "a") as f:
            f.write(f"[t={self.now:05d}] {msg}\n")

    def plan_leg(self, v: Vehicle, src: str, dst: str):
        path = self.router.astar(src, dst, v.fuel)
        if not path:
            self.log(f"ROUTE_FAIL veh={v.id} {src}->{dst}")
            return False
        v.route = path
        v.remaining_route = path[1:]  # next nodes to visit
        v.time_to_next_edge_s = 0.0
        return True

    def assign_pairs(self, pairs):
        for vid, tid in pairs:
            v = self.vehicles[vid]
            t = self.tasks[tid]
            if v.busy or t.assigned_vehicle:
                continue
            v.busy = True
            v.assigned_task = t.id
            t.assigned_vehicle = v.id
            t.status = "enroute_pickup"
            t.t_assigned = self.now
            ok = self.plan_leg(v, v.loc, t.origin)
            self.log(f"ASSIGN veh={vid} task={tid} ok={ok}")

    def maybe_dispatch(self):
        if self.now - self.last_dispatch >= self.dispatch_interval:
            pairs = greedy_assign(list(self.vehicles.values()), list(self.tasks.values()), self.router, self.g, self.now)
            self.assign_pairs(pairs)
            self.last_dispatch = self.now

    def maybe_reroute(self):
        if self.now - self.last_reroute >= self.reroute_interval:
            # Simulate random incident 10% chance
            if self.random.random() < 0.1:
                # pick random edge from any vehicle route and worsen traffic for a while
                for v in self.vehicles.values():
                    if len(v.remaining_route) >= 1:
                        u = v.loc
                        w = v.remaining_route[0]
                        self.traffic.incident(u, w, mul=2.0, duration_s=120, now=self.now)
                        self.log(f"INCIDENT {u}<->{w} x2 for 120s")
                        break
            # Reroute all busy vehicles
            for v in self.vehicles.values():
                if v.busy and len(v.remaining_route) >= 1:
                    cur = v.loc
                    nxt_target = v.remaining_route[-1]  # naive: stay on same final target
                    # Determine actual final depending task status
                    t = self.tasks.get(v.assigned_task) if v.assigned_task else None
                    if t:
                        if t.status in ("enroute_pickup", "picking"):
                            nxt_target = t.origin
                        elif t.status in ("enroute_drop",):
                            nxt_target = t.dest
                    ok = self.plan_leg(v, cur, nxt_target)
                    self.log(f"REROUTE veh={v.id} -> {nxt_target} ok={ok}")
            self.last_reroute = self.now

    def step_move(self, v: Vehicle, dt: int = 1):
        if not v.busy or not v.remaining_route:
            return
        # Traverse towards next node
        u = v.loc
        w = v.remaining_route[0]
        # Find edge u->w
        e = None
        for ed in self.g.neighbors(u):
            if ed.v == w:
                e = ed; break
        if not e:
            # route invalid; force reroute later
            v.remaining_route = []
            return
        mul = self.traffic.multiplier(u, w)
        total_edge_time = edge_time_s(e, mul)
        if v.time_to_next_edge_s <= 0.0:
            v.time_to_next_edge_s = total_edge_time
        v.time_to_next_edge_s -= dt
        if v.time_to_next_edge_s <= 0.0:
            # Arrive at next node
            v.loc = w
            v.remaining_route.pop(0)
            # accounting: record the fully traversed edge
            km = e.distance_km
            self.total_km += km
            if not e.green_zone: 
                self.low_emission_km += 0.0
            else:
                self.low_emission_km += km
            # emissions
            idle_s = 5.0 if e.bottleneck else 2.0
            g = edge_emissions_g(e, v.fuel, idle_s)
            self.total_emissions_g += g
            # write route row
            self.route_rows.append({
                "t": self.now,
                "vehicle": v.id,
                "from": u,
                "to": w,
                "fuel": v.fuel,
                "distance_km": km,
                "emissions_g": g,
                "traffic_mul": mul
            })

    def update_tasks(self, v: Vehicle):
        if not v.assigned_task:
            return
        t = self.tasks[v.assigned_task]
        if t.status == "enroute_pickup" and v.loc == t.origin and not v.remaining_route:
            t.status = "picking"
            t.t_arrived_origin = self.now
            self.log(f"ARRIVE_ORIGIN veh={v.id} task={t.id}")
            # immediately start towards dest (loading time 15s)
            self.plan_leg(v, v.loc, t.dest)
            t.status = "enroute_drop"
        elif t.status == "enroute_drop" and v.loc == t.dest and not v.remaining_route:
            t.status = "done"
            t.t_arrived_dest = self.now
            self.log(f"ARRIVE_DEST veh={v.id} task={t.id}")
            # free vehicle
            v.busy = False
            v.assigned_task = None
            v.route = []
            v.remaining_route = []

    def run(self, until_s: int = 3600):
        # init logs
        open(self.events_path, "w").close()
        with open(self.routes_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["t","vehicle","from","to","fuel","distance_km","emissions_g","traffic_mul"])
            writer.writeheader()
        # main loop
        while self.now <= until_s and any(t.status != "done" for t in self.tasks.values()):
            self.traffic.tick(self.now)
            self.maybe_dispatch()
            self.maybe_reroute()
            # move vehicles
            for v in self.vehicles.values():
                self.step_move(v, dt=1)
                self.update_tasks(v)
            self.now += 1
        # write routes
        with open(self.routes_path, "a", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["t","vehicle","from","to","fuel","distance_km","emissions_g","traffic_mul"])
            for r in self.route_rows:
                writer.writerow(r)
        # metrics
        self.write_metrics()

    def write_metrics(self):
        # SLA stats
        rows = []
        for t in self.tasks.values():
            if t.t_assigned is None: continue
            resp = (t.t_arrived_origin - t.t_assigned) if (t.t_arrived_origin and t.t_assigned is not None) else None
            total = (t.t_arrived_dest - t.t_assigned) if (t.t_arrived_dest and t.t_assigned is not None) else None
            late = 1 if (t.t_arrived_dest and self.sla.get(t.priority, 1e9) < (t.t_arrived_dest - (t.t_assigned or 0))) else 0
            rows.append({
                "task": t.id,
                "priority": t.priority,
                "response_s": resp,
                "total_s": total,
                "late": late
            })
        # aggregate
        n_done = sum(1 for t in self.tasks.values() if t.status == "done")
        avg_resp = sum(r["response_s"] for r in rows if r["response_s"] is not None)/max(1, sum(1 for r in rows if r["response_s"] is not None))
        avg_total = sum(r["total_s"] for r in rows if r["total_s"] is not None)/max(1, sum(1 for r in rows if r["total_s"] is not None))
        late_rate = sum(r["late"] for r in rows)/max(1, len(rows))
        low_share = (self.low_emission_km / max(1e-9, self.total_km)) * 100.0
        with open(self.metrics_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["n_completed","avg_response_s","avg_total_s","late_rate","total_km","low_emission_km","low_emission_share_pct","total_emissions_g"])
            writer.writeheader()
            writer.writerow({
                "n_completed": n_done,
                "avg_response_s": round(avg_resp,2) if rows else None,
                "avg_total_s": round(avg_total,2) if rows else None,
                "late_rate": round(late_rate,3),
                "total_km": round(self.total_km,3),
                "low_emission_km": round(self.low_emission_km,3),
                "low_emission_share_pct": round(low_share,2),
                "total_emissions_g": round(self.total_emissions_g,2)
            })

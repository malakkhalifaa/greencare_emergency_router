
from greencare.io_utils import load_graph, load_tasks, load_config, vehicles_from_config
from greencare.simulation import Simulation
import os, tempfile

def test_run():
    g = load_graph("data/city_grid.json")
    cfg = load_config("data/config.json")
    tasks = load_tasks("data/tasks.json")
    vs = vehicles_from_config(cfg)
    out = tempfile.mkdtemp()
    sim = Simulation(g, vs, tasks, cfg["emission_lambda"], cfg["policies"], cfg, out)
    sim.run(until_s=1200)
    assert os.path.exists(os.path.join(out, "metrics.csv"))

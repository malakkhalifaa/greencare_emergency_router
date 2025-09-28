
import argparse, os
from .io_utils import load_graph, load_tasks, load_config, vehicles_from_config
from .simulation import Simulation
import pandas as pd
import matplotlib.pyplot as plt

def plot_csv(csv_path: str, out_png: str, title: str, xcol: str, ycol: str):
    df = pd.read_csv(csv_path)
    plt.figure()
    plt.plot(df[xcol], df[ycol])
    plt.title(title)
    plt.xlabel(xcol)
    plt.ylabel(ycol)
    plt.savefig(out_png, bbox_inches="tight")
    plt.close()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--city", required=True, help="Path to city graph JSON")
    ap.add_argument("--tasks", required=True, help="Path to tasks JSON")
    ap.add_argument("--config", required=True, help="Path to config JSON")
    ap.add_argument("--out", required=True, help="Output folder")
    ap.add_argument("--sim_seconds", type=int, default=3600)
    ap.add_argument("--plots", action="store_true")
    args = ap.parse_args()

    g = load_graph(args.city)
    cfg = load_config(args.config)
    tasks = load_tasks(args.tasks)
    vehicles = vehicles_from_config(cfg)

    sim = Simulation(g, vehicles, tasks, cfg.get("emission_lambda",0.35), cfg.get("policies",{}), cfg, args.out)
    sim.run(until_s=args.sim_seconds)

    # optional plots
    if args.plots:
        # plot emissions over time sum per minute
        import pandas as pd
        import numpy as np
        df = pd.read_csv(os.path.join(args.out, "routes.csv"))
        if len(df):
            df["minute"] = (df["t"]//60).astype(int)
            agg = df.groupby("minute", as_index=False)["emissions_g"].sum()
            out_png = os.path.join(args.out, "emissions_per_minute.png")
            plt.figure()
            plt.plot(agg["minute"], agg["emissions_g"])
            plt.title("Emissions per Minute")
            plt.xlabel("Minute")
            plt.ylabel("Emissions (g CO2e)")
            plt.savefig(out_png, bbox_inches="tight")
            plt.close()

        m = pd.read_csv(os.path.join(args.out, "metrics.csv"))
        print(m.to_string(index=False))

if __name__ == "__main__":
    main()

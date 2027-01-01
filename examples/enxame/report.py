"""Aggregate SWARM rows from a CSV, or collect complete eight-run device dumps."""
import argparse
import csv
from pathlib import Path
import re

COLUMNS = "n lp frames wall_us sim_us render_us hits sent dual drops faces state slow agents".split()


def collect(paths):
    for path in paths:
        lines = path.read_text().splitlines()
        rows = [list(map(int, line.split("SWARM ")[1].split())) for line in lines
                if re.search(r"SWARM (?:384|416|448|512) [01] 180 ", line)]
        rows = rows[-8:]
        if (len(rows) != 8 or [r[1] for r in rows] != [0, 1, 1, 0, 1, 0, 0, 1]
                or [r[0] for r in rows] not in ([384]*4 + [512]*4, [416]*4 + [448]*4)):
            raise ValueError(f"Incomplete device log in {path}")
        yield from rows


def summary(rows):
    print("n   hp_fps lp_fps delta   hp_sim_ms lp_sim_ms hp_draw_ms lp_draw_ms hits/frames agents/frame")
    for row in rows:
        n, lp, frames, wall, sim, draw, hits, sent, dual, drops, faces, _, slow, agents = row
        if (lp not in (0, 1) or frames != 180 or wall <= 0 or sim <= 0 or draw <= 0
                or not 0 <= hits <= sent <= frames or bool(hits) != bool(lp) or drops
                or dual != frames or faces != n*8*frames or not 0 <= slow <= frames
                or not hits <= agents <= 256*hits):
            raise ValueError(f"Invalid workload at {n} with LP={lp}")
    for n in sorted({r[0] for r in rows}):
        sample = [r for r in rows if r[0] == n]
        if len({r[11] for r in sample}) != 1:
            raise ValueError(f"State mismatch at {n}")
        times = []
        for enabled in (0, 1):
            runs = [r for r in sample if r[1] == enabled]
            if len(runs) != len(sample)//2 or not runs:
                raise ValueError("Unbalanced sample")
            _, _, frames, wall, sim, draw, hits, sent, dual, drops, faces, _, slow, agents = map(sum, zip(*runs))
            times.append((frames*1e6/wall, sim/frames/1000, draw/frames/1000))
        a, b = times
        print(f"{n} {a[0]:6.2f} {b[0]:6.2f} {b[0]/a[0]-1:+6.2%}  {a[1]:7.3f} {b[1]:7.3f} "
              f"{a[2]:10.3f} {b[2]:10.3f} {hits}/{frames} {agents/frames:8.2f} sim {1-b[1]/a[1]:.2%}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="*", type=Path)
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    if args.logs:
        rows = list(collect(args.logs))
    else:
        with Path(__file__).with_name("s31.csv").open() as f:
            rows = [list(map(int, r)) for r in list(csv.reader(f))[1:]]
    summary(rows)
    if args.save:
        with args.save.open("x") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(COLUMNS)
            writer.writerows(rows)

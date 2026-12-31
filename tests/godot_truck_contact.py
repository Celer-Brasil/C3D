"""Compare the fixed-step S31 tire diagnostics from two separate runs."""

import argparse
import json
from pathlib import Path
import re

SAMPLE = re.compile(r"TIRES frame=(\d+) contacts=(\d+) air=(\d+) missing=(\d+) deep=(\d+) peak_um=(\d+) x_mm=(-?\d+)")


def read_run(log):
    samples = {}
    for row in SAMPLE.findall(log.read_text()):
        frame, contacts, air, missing, deep, peak, x = map(int, row)
        sample = dict(contacts=contacts, airborne_frames=air, below_5mm=deep, peak_um=peak, x_mm=x)
        if missing or samples.setdefault(frame, sample) != sample:
            raise ValueError(f"{log}: contato sem piso ou amostras conflitantes no quadro {frame}")
    if sorted(samples) != [*range(6, 95, 10), 94]:
        raise ValueError(f"{log}: percurso incompleto")
    return samples


def compare(before, after):
    a, b = read_run(before), read_run(after)
    for frame in a:
        for field in ("contacts", "airborne_frames", "x_mm"):
            if a[frame][field] != b[frame][field]:
                raise ValueError(f"{field} divergiu no quadro {frame}")
    if b[94]["peak_um"] >= a[94]["peak_um"] or b[94]["below_5mm"] >= a[94]["below_5mm"]:
        raise ValueError("O ajuste não reduziu a penetração máxima e a quantidade de contatos profundos")
    return dict(before=a, after=b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.before, args.after), indent=2))

"""Build or read an isolated APP1 replay. Never connects to the board."""

import argparse
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot import build, addon_app  # noqa: E402


def instrument(scene, target, frames, trace=None):
    if not re.fullmatch("VaelBench[A-Za-z0-9]{1,15}", target.name) or not 90 <= frames <= 9000 or frames % 90:
        raise ValueError("Use VaelBench + nome curto e um múltiplo de 90 quadros")
    if not addon_app.required(scene):
        raise ValueError("A cena precisa usar APP1 com controlador 3D")
    target.mkdir()
    previous = os.environ.get("C3D_PROFILE")
    try:
        os.environ["C3D_PROFILE"] = "1"
        src = build.package(scene, target)
    finally:
        if previous is not None:
            os.environ["C3D_PROFILE"] = previous
        else:
            os.environ.pop("C3D_PROFILE", None)
    (target.parent / "behaviors.inc").write_text(src)
    rows = []
    for row in addon_app.replay(trace or [None]):
        values = list(map(int, row.split()))
        for v, low, high in zip(
            values, [-1, -1, 0, 0, 0, 0, -127, -127], [1023, 599, 255, 1, 8191, 15, 127, 127], strict=True
        ):
            if not low <= v <= high:
                raise ValueError("Entrada inválida")
        rows.append("{" + ",".join(map(str, values)) + "}")
    (target.parent / "meter.inc").write_text(
        f'constexpr unsigned sampleFrames={frames};\nconstexpr char sampleName[]="{target.name}";\n'
        "constexpr short route[][8]={" + ",".join(rows) + "};\n"
    )
    manifest = target / "app.json"
    data = json.loads(manifest.read_text())
    data.update(permissions=[], description="Teste APP1 temporário. Toque para encerrar.")
    manifest.write_text(json.dumps(data, indent=2) + "\n")
    addon_app.compile_app(target, ROOT / "tests/addon_meter.cpp")
    build.lint(build.sdk_path(), target)


def parse(log, tag, expected=270):
    parts = re.split(r"\[CLRN\] " + re.escape(tag) + r"(?=\s|$)", log)
    if len(parts) != 2:
        raise ValueError("Marcador da execução ausente ou repetido")
    window, end, status = parts[1].partition("[APP1] exit ")
    if not end or not re.match(r"1(?:\s|$)", status) or "[APP1] /" in window:
        raise ValueError("Fim da execução APP1 ausente ou inválido")
    rows = [
        dict((k, int(v)) for k, v in re.findall(r"(\w+)=(\d+)", line))
        for line in window.splitlines()
        if "[CLRN] C3D APP1 frames=" in line
    ]
    fields = {"frames", "ms", "ticks", "drops", "slow", "peak", "flags", "scale"}
    if (
        not rows
        or len(rows) * 90 != expected
        or any(not fields.issubset(r) or r["frames"] != 90 or r["ms"] <= 0 for r in rows)
    ):
        raise ValueError("Amostra APP1 incompleta")
    first = re.search(r"\[CLRN\] C3D APP1 first_us=(\d+)", window)
    sums = {k: sum(r[k] for r in rows) for k in ["frames", "ms", "ticks", "drops", "slow"]}
    return dict(
        **sums,
        first_us=int(first[1]) if first else None,
        peak=max(r["peak"] for r in rows),
        flags=rows[-1]["flags"],
        scales=[r["scale"] for r in rows],
        fps=1000 * sums["frames"] / sums["ms"],
        hz=1000 * sums["ticks"] / sums["ms"],
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--frames", type=int, default=270)
    parser.add_argument("--report", action="store_true")
    args = parser.parse_args()
    if args.report:
        print(json.dumps(parse(args.source.read_text(), args.target.name, args.frames), indent=2))
    else:
        instrument(
            json.loads(args.source.read_text()),
            args.target,
            args.frames,
            json.loads(args.trace.read_text()) if args.trace else None,
        )

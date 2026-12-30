"""Compare complete S31 Archipel replays in capture order."""

import argparse
from pathlib import Path
import re
from statistics import median


def compare_frames(pc, device):
    """Compare the original RGB565 bits despite different PNG channel expansion."""
    from PIL import Image

    def pixels(path):
        with Image.open(path) as image:
            if image.size != (1024, 600):
                raise ValueError(f"{path}: captura fora de 1024 × 600")
            return image.convert("RGB").tobytes()

    a, b = pixels(pc), pixels(device)
    different = sum(
        bool((a[i] ^ b[i]) & 248 or (a[i+1] ^ b[i+1]) & 252 or (a[i+2] ^ b[i+2]) & 248)
        for i in range(0, len(a), 3)
    )
    print(f"RGB565, {different} de {len(a) // 3} pixels diferentes entre PC e placa")
    return different


def read_log(path):
    samples = []
    for line in path.read_text().splitlines():
        if "ISLAND k=" not in line:
            continue
        fields = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", line.split("ISLAND ", 1)[1])}
        if not {"k", "state", "rgb", "step", "cast", "total", "collision", "rows"} <= fields.keys():
            raise ValueError(f"{path}: linha incompleta {line}")
        if not (0 < fields["collision"] <= fields["step"] <= fields["total"]
                and 0 < fields["cast"] <= fields["total"] and fields["rows"] > 0):
            raise ValueError(f"{path}: perfil do Bullet ausente ou inválido")
        if ("push" in fields) != ("pull" in fields):
            raise ValueError(f"{path}: tempo de sincronização incompleto")
        if "push" in fields:
            fields["sync"] = fields["push"] + fields["cast"] + fields["pull"]
        accounted = sum(fields.get(k, 0) for k in ("push", "cast", "step", "pull", "ui"))
        if accounted > fields["total"]:
            raise ValueError(f"{path}: tempos parciais excedem o quadro")
        # Consecutive logcat dumps overlap when the device ring wraps. Merge
        # only identical rows. A second run with the same k must stay separate.
        if fields in samples:
            continue
        samples.append(fields)
    if [s["k"] for s in samples] != list(range(8, 65, 8)):
        raise ValueError(f"{path}: esperado um único percurso de 64 quadros")
    for key in ("ui", "push", "pull"):
        if len({key in s for s in samples}) != 1:
            raise ValueError(f"{path}: {key} ausente em parte do percurso")
    return samples


def read_shots(path):
    """Read the three shot probes, accepting overlap between logcat dumps."""
    samples = {}
    for line in path.read_text().splitlines():
        if "SHOT k=" not in line:
            continue
        match = re.search(r"SHOT k=(\d+) held=(\d+) emitters=(\d+) particles=(\d+)\s*$", line)
        if not match:
            raise ValueError(f"{path}: disparo incompleto {line}")
        k, held, active, live = map(int, match.groups())
        if held != 1 or not 1 <= active <= 3 or not active <= live <= 16 * active:
            raise ValueError(f"{path}: toque, emissor ou partículas inválidos no quadro {k}")
        if samples.setdefault(k, (active, live)) != (active, live):
            raise ValueError(f"{path}: amostras de disparo conflitantes no quadro {k}")
    if list(samples) != [18, 23, 41]:
        raise ValueError(f"{path}: sequência de disparos incompleta ou fora de ordem")
    return samples


def compare_logs(before, after, *, visual_change=False, require_shots=False):
    if not before or len(before) != len(after):
        raise ValueError("Use a mesma quantidade de percursos por versão")
    groups = [[read_log(p) for p in paths] for paths in (before, after)]
    if require_shots:
        shots = [read_shots(path) for path in after]
        if any(run != shots[0] for run in shots[1:]):
            raise ValueError("Os disparos da versão nova divergiram entre percursos")
        for k, (active, live) in shots[0].items():
            sources = "emissor" if active == 1 else "emissores"
            print(f"Quadro {k}, toque ativo, {active} {sources}, {live} partículas")
    if visual_change and len(before) < 2:
        raise ValueError("Para comparar uma mudança visual, repita cada versão ao menos duas vezes")
    for paths, group in zip((before, after), groups):
        for path, samples in zip(paths, group):
            for ref, own, obs in zip(groups[0][0], group[0], samples):
                for key in ("state", "rows"):
                    if ref[key] != obs[key]:
                        raise ValueError(f"{path}: {key} divergiu no quadro {obs['k']}")
                if (own if visual_change else ref)["rgb"] != obs["rgb"]:
                    raise ValueError(f"{path}: rgb divergiu no quadro {obs['k']}")
    if visual_change:
        changed = [a["k"] for a, b in zip(groups[0][0], groups[1][0]) if a["rgb"] != b["rgb"]]
        print(f"{2 * len(before)} percursos de 1024 passos, física coincidente e RGB565 repetível por versão")
        print(f"Resumos RGB565 diferentes entre as versões nos quadros {changed}")
    else:
        print(f"{2 * len(before)} percursos de 1024 passos, estados e RGB565 coincidentes")
    # Older replays did not isolate the canvas pass or synchronization.
    # Keep their state checks usable without reporting missing times as zero.
    for key in ("collision", "step", "push", "cast", "pull", "sync", "ui", "total"):
        if not all(key in run[0] for group in groups for run in group):
            continue
        a, b = [median(sum(s[key] for s in run) for run in group) / 64000 for group in groups]
        delta = f"{(b/a-1)*100:+.2f}%" if a else "n/d"
        print(f"{key:10s} {a:8.3f} -> {b:8.3f} ms/quadro  {delta}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, nargs="+", required=True)
    parser.add_argument("--after", type=Path, nargs="+", required=True)
    parser.add_argument("--visual-change", action="store_true",
                        help="Conferir RGB565 entre repetições de cada versão e física entre todas")
    parser.add_argument("--require-shots", action="store_true",
                        help="Exigir as três amostras SHOT em cada registro de --after")
    parser.add_argument("--frames", type=Path, nargs=2, metavar=("PC", "S31"),
                        help="Contar diferenças RGB565 entre a prévia e a captura da placa")
    args = parser.parse_args()
    compare_logs(args.before, args.after, visual_change=args.visual_change, require_shots=args.require_shots)
    if args.frames:
        compare_frames(*args.frames)

"""Compare two complete PinPal S31 replays captured with celerctl logcat."""

import argparse
import re
from pathlib import Path

SAMPLE = re.compile(
    r"REPLAY k=(\d+) hash=(\d+) solver=(\d+) steps=(\d+) draw=(\d+)"
    r"(?: rgb=(\d+) pixels=(\d+)(?: ui=(\d+) total=(\d+))?)?[ \t]*$",
    re.MULTILINE,
)


def read_replay(path):
    rows = {}
    # Multiple logcat dumps can repeat rows. Conflicting rows mean the file
    # mixes runs and cannot be trusted as a single measurement.
    for match in SAMPLE.finditer(path.read_text(errors="replace")):
        frame, digest, physics, steps, draw = map(int, match.groups()[:5])
        if steps != (56 if frame == 9 else 72) or min(physics, draw) <= 0:
            raise ValueError(f"{path}: amostra inválida em k={frame}")
        row = (digest, physics, draw)
        if match[6]:
            row += (int(match[6]), int(match[7]))
        if match[8]:
            ui, total = int(match[8]), int(match[9])
            if total < physics + draw + ui:
                raise ValueError(f"{path}: tempos inconsistentes em k={frame}")
            row += (ui, total)
        if rows.setdefault(frame, row) != row:
            raise ValueError(f"{path}: amostras conflitantes em k={frame}")
    if sorted(rows) != list(range(9, 73, 9)):
        raise ValueError(f"{path}: esperado k=9,18,…,72, recebido {sorted(rows)}")
    if len({len(row) for row in rows.values()}) != 1:
        raise ValueError(f"{path}: campos de medição incompletos")
    return rows


def read_bullet(path):
    blocks = {}
    for match in re.finditer(
        r"BULLET k=(\d+) collision=(\d+) constraints=(\d+) iterations=(\d+) rows=(\d+) fast=(\d+)",
        path.read_text(errors="replace"),
    ):
        k, collision, constraints, iterations, rows, fast = map(int, match.groups())
        sample = (collision, constraints, iterations, rows, fast)
        if fast > rows or iterations > constraints or blocks.setdefault(k, sample) != sample:
            raise ValueError(f"{path}: contadores do Bullet inconsistentes em k={k}")
    if blocks and sorted(blocks) != list(range(9, 73, 9)):
        raise ValueError(f"{path}: contadores do Bullet incompletos")
    return blocks


def compare(before, after):
    a, b = map(read_replay, (before, after))
    if (len(a[9]) >= 5) != (len(b[9]) >= 5):
        raise ValueError("Replays de versões diferentes, repita a medição")
    for k in sorted(a):
        if a[k][0] != b[k][0]:
            raise ValueError(f"Estado físico divergente em k={k}")
        if a[k][3:4] != b[k][3:4]:
            raise ValueError(f"Imagem RGB565 divergente em k={k}")
    print("560 passos, 8 blocos com estados coincidentes")
    left, right = map(read_bullet, (before, after))
    if left and right:
        for k in left:
            if left[k][3] != right[k][3]:
                raise ValueError(f"Quantidade de contatos divergente em k={k}")
        for i, name in enumerate(("Detecção", "Restrições", "Iterações dentro das restrições")):
            old, new = (sum(row[i] for row in run.values()) for run in (left, right))
            print(f"{name} {old/1000:.3f} → {new/1000:.3f} ms")
        print(f"{sum(row[3] for row in left.values())} linhas de contato em cada execução")
    fields = [(1, "Física"), (2, "Desenho 3D")]
    if len(a[9]) == len(b[9]) == 7:
        fields.extend([(5, "Interface"), (6, "Total")])
    for index, label in fields:
        old, new = (sum(row[index] for row in run.values()) for run in (a, b))
        delta = f" ({new/old - 1:+.2%})" if old else ""
        print(f"{label} {old/1000:.3f} → {new/1000:.3f} ms{delta}")
    if len(a[9]) >= 5:
        old, new = (sum(row[4] for row in run.values()) for run in (a, b))
        print(f"RGB565 coincide nos 8 blocos. Pixels enviados {old} → {new}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        compare(args.before, args.after)
    except ValueError as error:
        parser.error(str(error))

"""Turn a day from ElementsKernel into a compact light and weather track."""

import math
import numpy as np

from .biome import number


def intensity(row):
    # Same rates and snow partition as Elements3D.advance().
    rain = min(1, row["rain"] * (1 - row["snow"]) / 8)
    snow = min(1, row["rain"] * row["snow"] / 4)
    return round(96 * rain), round(96 * snow)


def track(rows):
    """Bound linear interpolation error in each channel before packing.

    Break exactly on storm transitions so AI always sees the same flags.
    The last sample belongs to the next day, never the start of this day.
    """

    def features(row):
        colors = (row["top"], row["horizon"], row["ambient"], row["sun"]["color"])
        return [
            *((rgb >> shift & 255) / 1.5 for rgb in colors for shift in (0, 8, 16)),
            *(x / 0.001 for k in ("sun", "moon") for x in row[k]["direction"]),
            *(row[k]["power"] / 0.004 for k in ("sun", "moon")),
            *(x / 0.02 for x in row["wind"]),
            row["gust"] / 0.01,
            *intensity(row),
        ]

    table = np.array([features(row) for row in rows])
    if not np.isfinite(table).all():
        raise ValueError("Amostra de clima não finita")
    keys = (
        [0]
        + [i for i in range(1, 1440) if rows[i]["storm"] != rows[i - 1]["storm"]]
        + [1440]
    )
    queue = list(zip(keys, keys[1:]))
    while queue:
        start, end = queue.pop()
        if end <= start + 1:
            continue
        t = np.arange(1, end - start)[:, None] / (end - start)
        line = table[start] + t * (table[end] - table[start])
        errors = np.max(abs(line - table[start + 1 : end]), axis=1)
        index = int(errors.argmax())
        if errors[index] > 1:
            mid = start + index + 1
            keys.append(mid)
            queue.extend(((start, mid), (mid, end)))
    return sorted(keys)


def sample(row, minute):
    def direction(name):
        xyz = row[name]["direction"]
        if len(xyz) != 3 or not math.isclose(math.hypot(*xyz), 1, abs_tol=0.001):
            raise ValueError("Direção de luz inválida em Elements")
        return (round(x * 32767) for x in xyz)

    def power(name):
        value = row[name]["power"]
        if not 0 <= value < 64:
            raise ValueError("Intensidade de luz fora da faixa do perfil Elements")
        return min(65535, round(value * 1024))

    fields = (
        int(row["top"]),
        int(row["horizon"]),
        int(row["ambient"]),
        int(row["sun"]["color"]),
        *direction("sun"),
        *direction("moon"),
        power("sun"),
        power("moon"),
        *(round(x * 256) for x in row["wind"]),
        round(row["gust"] * 255),
        int(row["storm"]),
        *intensity(row),
        minute,
    )
    return "{" + ",".join(map(str, fields)) + "}"


def compile_day(program, day, init, steps):
    if not day:
        return
    scale = int(day["scale"])
    rows = day["rows"]
    if not 0 <= scale <= 3600000 or len(rows) != (1441 if scale else 1):
        raise ValueError("Ciclo inválido de Elements3D")
    first = rows[0]
    program.sky_gain = float(day["gain"])
    if not 1 <= program.sky_gain <= 64:
        raise ValueError("Luz ambiente fora da faixa do perfil Elements")
    rain, snow = intensity(first)
    program.precipitation = any(any(intensity(row)) for row in rows)
    program.fields.append(
        "struct { unsigned time,key; float hour,x,z,gust; bool storm; int rain,snow; unsigned drift; } climate;"
    )
    x, z = map(number, first["wind"])
    hour = number(day["hour"])
    init.extend(
        [
            f"s.skyTop={int(first['top'])}u;",
            f"vars.climate={{0,0,{hour},{x},{z},{number(first['gust'])},{int(first['storm'])},{rain},{snow},0}};",
        ]
    )
    if program.precipitation:
        steps.append(
            "vars.climate.drift+=int(-16*(vars.climate.z*s.right.x+vars.climate.x*s.right.y));"
        )
    if not scale:
        return
    program.day_cycle = True
    keys = track(rows)
    print(
        f"Elements: {len(keys)} amostras, {44 * len(keys)} bytes para um ciclo de 24 h"
    )
    # Scope the table to the current level, keeping it out of the JS setup.
    program.steps.extend(
        [
            "static constexpr biome::SkySample skyDay[]={"
            + ",".join(sample(rows[k], k) for k in keys)
            + "};",
            "bool skyChanged=false;",
        ]
    )
    steps.extend(
        [
            f"skyChanged |= biome::advanceSky(skyDay,vars.climate,{scale}u,{hour});",
        ]
    )

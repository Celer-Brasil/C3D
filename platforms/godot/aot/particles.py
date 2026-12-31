"""Native APP1 burst parameters. Identical emitter resources share one table."""

from .ui import paint, record


def emitter_data(nodes):
    settings = []
    emitters = []
    trails = []
    body_slots = {}
    slot = 0
    for node in nodes:
        if "body3" in node:
            count = len(node.get("shifts", [0]))
            for child in node["children"]:
                body_slots[id(child)] = range(slot, slot + count)
            slot += count
    points = 0

    def num(x):
        return f"{float(x)}f"

    def vector(values):
        return record(map(num, values))

    for index, node in enumerate(nodes, 1):
        if "particles" not in node:
            continue
        p = node["particles"]
        if p not in settings:
            settings.append(p)
        if p.get("trail"):
            for body in body_slots[id(node)]:
                trails.append(record([index, settings.index(p), body, points]))
                points += p["amount"]
        else:
            emitters.append(record([index, settings.index(p)]))
    rows = []
    for p in settings:
        rows.append(
            record(
                [
                    p["amount"],
                    int(p["additive"]),
                    int(p["volume"]),
                    *(
                        num(p[k])
                        for k in ("duration", "velocity", "minimum", "radius", "spread", "randomness")
                    ),
                    *(
                        vector(p[k])
                        for k in ("origin", "direction", "gravity", "sizes")
                    ),
                    record(map(paint, p["colors"])),
                    record(p["mask"]),
                ]
            )
        )
    lines = [
        "struct Burst { int count,additive,volume; float duration,speed,minimum,radius,spread,randomness,origin[3],axis[3],gravity[3],size[17]; int color[17]; uint8_t mask[256]; };",
        "const Burst bursts[]=" + record(rows) + ";",
        f"#define BURST_COUNT {len(emitters)}",
        f"#define TRAIL_COUNT {len(trails)}",
    ]
    if any("motion" in p for p in settings):
        lines.extend([
            "#define WITH_TRAIL_MOTION 1",
            "const float trailMotion[][4]=" + record(vector(p.get("motion", (0, 0, 0, 0)))
                                                     for p in settings) + ";",
        ])
    if emitters:
        lines.append("const uint16_t emitters[][2]=" + record(emitters) + ";")
    if trails:
        lines += [
            "struct TrailSpec { int def, preset, body, first; };",
            "constexpr TrailSpec trails[]=" + record(trails) + ";",
            f"constexpr int TRAIL_POINTS={points};",
        ]
    return lines

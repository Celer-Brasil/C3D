"""Encode authored Joint3D frames for the same Bullet register ABI as dynamics/joints.js."""

import math

from .ir import quote


def fixed(x):
    if not math.isfinite(x) or not -32768 <= x < 32768:
        raise ValueError(f"APP1: parâmetro da junta fora de Q16.16 ({x})")
    return math.floor(x * 65536 + 0.5)


def registers(d, jolt):
    # op 182 snapshots the local B frame and per-axis solver settings.
    # The following bank sets local A, limits, springs and collision flags.
    a, b = d["frames"]
    config = list(b)
    reg = list(a) + [0] * 12
    reg[12] = int(d["collide"])
    p, f = d["params"], d.get("flags")
    kind = d["kind"]
    if kind == 5:
        target = None
        if "target" in d:
            x, y, z, w = d["target"]
            target = [math.atan2(2*(w*x+y*z), 1-2*(x*x+y*y)),
                      math.asin(max(-1, min(1, 2*(w*y-x*z)))),
                      math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z))]
        reg = reg[:16]
        for k in range(6):
            v, enabled = p[k % 3], f[k % 3]
            if k < 3:
                reg += [enabled[0], v[0], v[1], enabled[3], v[7], v[8], v[9]]
                config += [enabled[5], v[5], min(32767, v[6] or v[22], v[22]), v[3], v[2]]
            else:
                reg += [enabled[1], v[10], v[11], enabled[2], v[19], v[20],
                        target[k-3] if target else v[21]]
                config += [enabled[4], v[17], min(32767, v[18], v[23]), v[14], v[16]]
        config += [v[4] for v in p] + [x for v in p for x in v[12:14]]
    elif kind == 4:
        scale = 1024 if all(abs(x) < 32 for x in p) else 1
        config += [x * scale for x in p] + [scale]
        reg[7:9] = p[:2]
    else:
        config += p
        if kind == 2:
            if jolt:
                config += [jolt["steps"], jolt["bias"]]
        elif kind == 1:
            reg[6:12] = [f[0], p[2], p[1], f[1], p[6], p[7]]
            reg[15:18] = p[3:6]
        elif kind == 3:
            reg[7:9] = [p[1], p[0]]
            reg[13:15] = [p[12], p[11]]
        else:
            raise ValueError("APP1: tipo de junta não suportado")
    if len(config) > 45 or len(reg) > 58:
        raise ValueError("APP1: dados de junta incompatíveis")
    return [fixed(v) for v in config], [fixed(v) for v in reg]


def compile_joints(defs, jolt):
    entries, data = [], []
    for index, node in enumerate(defs, 1):
        d = node.get("link3")
        if not d:
            continue
        if not d["a"] or not d["b"] or d["a"] == d["b"]:
            raise ValueError(d["path"] + ": a junta precisa de dois corpos diferentes")
        config, reg = registers(d, jolt)
        entries.append("{" + ",".join(map(str, [
            index, d["kind"], d["priority"], quote(d["a"]), quote(d["b"]),
            len(data), len(config), len(reg)])) + "}")
        data.extend(config + reg)
    if not entries:
        return []
    print(f"APP1: {len(entries)} juntas Bullet em cenas instanciáveis")
    return [f"#define APP_JOINTS {len(entries)}",
            f"constexpr int jointProjection={fixed(1 + jolt['projection']) if jolt else 0};",
            "constexpr struct JointDef {int def,kind,priority; const char *a,*b; int offset,config,count;} "
            "jointDefs[]={" + ",".join(entries) + "};",
            "constexpr int jointData[]={" + ",".join(map(str, data)) + "};"]

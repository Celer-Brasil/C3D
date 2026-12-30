"""Bake sampled local skeleton tracks for the native BlendTree evaluator."""

import struct
from .ir import quote


def walk(n):
    yield n
    for child in n.get("children", []):
        yield from walk(child)


def slots(data):
    result = [
        n["rig"]["slot"]
        for root in data["scenes"].values()
        for n in walk(root)
        if "rig" in n
    ]
    if len(set(result)) != len(result):
        raise ValueError("Use uma AnimationTree por esqueleto")
    return result


def compile_graph(project, packed, dense):
    meshes = slots(project.data)
    if not meshes:
        return []
    raw = bytearray()
    ops = []
    names = []
    frames = {}
    desc = []
    longest = 0
    for i, node in enumerate(project.defs, 1):
        if "rig" not in node:
            continue
        rig = node["rig"]
        count = len(rig["ops"])
        longest = max(longest, count)
        if count > 64 or not 1 <= rig["count"] <= 24:
            raise ValueError("AnimationTree: máximo de 64 operações e 24 ossos")
        desc.append(
            "{%d,%d,%d,%d,%d,%d,%s,%d}"
            % (
                i,
                meshes.index(rig["slot"]),
                rig["slot"],
                len(ops),
                count,
                rig["count"],
                quote(rig["pivot"]),
                int(rig.get("direct", False)),
            )
        )
        for op in rig["ops"]:
            names.append(quote(op["clip"]) if rig.get("direct") else "nullptr")
            if "clip" not in op:
                ops.append(
                    "{%d,%d,%d,%du,0,false}"
                    % (op["left"], op["right"], project.prop(op["field"]), op["mask"])
                )
                continue
            key = project.prop(op["speed"]) if op["speed"] else 0
            encoded = bytearray()
            for frame in op["samples"]:
                for bone in frame:
                    values = [
                        round(x * (32767 if j < 4 else 2048))
                        for j, x in enumerate(bone)
                    ]
                    if any(abs(x) > 32767 for x in values):
                        raise ValueError(
                            "AnimationTree: deslocamento ou escala fora da faixa"
                        )
                    encoded.extend(struct.pack("<8h", *values))
            block = bytes(encoded)
            if block not in frames:
                frames[block] = len(raw) // 16
                raw.extend(block)
            ops.append(
                "{%d,%d,%d,0,%sf,%d}"
                % (
                    frames[block],
                    len(op["samples"]) - 1,
                    key,
                    float(op["length"]),
                    int(op["loop"]),
                )
            )
    return [
        "const char *const rigClipNames[]={" + ",".join(names) + "};",
        packed("motionData", bytes(raw), dense),
        "struct RigOp {int a,b,key; unsigned mask; float length; bool loop;};",
        "struct Rig {int def,index,slot,start,count,bones; const char *pivot; bool direct;};",
        "const RigOp rigOps[]={" + ",".join(ops) + "};",
        "const Rig rigs[]={" + ",".join(desc) + "};",
        f"constexpr int rigScratch={longest}, rigOpCount={len(ops)};",
    ]

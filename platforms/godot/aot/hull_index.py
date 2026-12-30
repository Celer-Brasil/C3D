"""Conservative support tables for immutable Q16.16 convex hulls in APP1."""

import itertools
import os


def support_table(stream):
    """Return offsets and original point indices for 6 faces × 4 × 4 cells.

    Normalize a query by its largest absolute component. In this cube-face
    parameterization dot products are affine. If a single witness beats a
    vertex at all four corners, it beats that vertex everywhere in the cell.
    Ties and near ties stay in original order for Bullet's first-max rule.
    """
    import numpy as np

    # Match world.cpp f(): int32 -> float, then exact power-of-two scaling.
    points = np.asarray(stream, dtype=np.int32).reshape(-1, 3).astype(np.float32)
    points = points.astype(np.float64)
    size = len(points)
    if not 48 <= size <= 4096:
        return None
    # In units of max(|p|) * max(|dir|), the FP32 product + two FMAs
    # accumulate less than 7 * 2^-23 error per dot. Allow 128 * 2^-23 for
    # the difference, including conversion and tiny components. The runtime
    # falls back for extreme directions. Corners are exact dyadic numbers.
    guard = np.max(np.abs(points)) * 2.0**-16
    offsets = []
    entries = []
    for axis, sign, row, col in itertools.product(range(3), (1, -1), range(4), range(4)):
        corners = np.array([
            (sign, (row + a - 2) * .5, (col + b - 2) * .5)
            for a, b in itertools.product(range(2), repeat=2)
        ])
        scores = points[:, [axis, (axis + 1) % 3, (axis + 2) % 3]] @ corners.T
        keep = np.ones(size, dtype=bool)
        # Corner winners are inexpensive witnesses. Missing a witness just
        # increases the scan length; no assumption about the hull topology.
        for witness in np.unique(scores.argmax(axis=0)):
            keep &= ~(scores[witness] - scores > guard).all(axis=1)
        offsets.append(99 + len(entries))
        entries.extend(np.flatnonzero(keep).tolist())
        if len(entries) > 65535 - 99:
            return None
    if len(entries) > size * 96 // 2:
        return None
    # Bound all coordinates for the triangle filter, even when the winning
    # point is close to zero. APP1 constructs these hulls with unit scaling.
    extent = int(np.ceil(np.abs(points).max() / 65536))
    return [size, *offsets, 99 + len(entries), extent, *entries]


def source(streams):
    """One read-only index per shared stream, independent of live instances."""
    mode = os.environ.get("C3D_HULL_INDEX", "1")
    if mode not in ("0", "1"):
        raise ValueError("C3D_HULL_INDEX deve ser 0 ou 1")
    scan = "1" if os.environ.get("C3D_DYNAMICS_OPT", "s") == "s" else "0"
    if mode == "0" or os.environ.get("C3D_HULL_SCAN", scan) == "0":
        return ""
    tables = []
    budget = 12 * 1024
    for offset, stream in streams.items():
        if len(stream) < 3 * 48:
            continue
        table = support_table(stream)
        if table is None or len(table) * 2 > budget:
            continue
        budget -= len(table) * 2
        print(f"APP1 convexa: {table[0]} vértices, {(len(table)-99)/96:.1f} candidatos por célula, {2*len(table)} B")
        tables.append(
            f"case {offset}: {{ static const uint16_t indices[]={{"
            + ",".join(map(str, table)) + "}; return indices; }"
        )
    if not tables:
        return ""
    return "\n".join([
        "#if defined(__riscv) && !defined(C3D_SKIP_HULL_INDEX)",
        "#define WITH_HULL_INDEX 1",
        "const uint16_t *supportIndex(int offset) { switch(offset) {",
        *tables,
        "default: return nullptr; } }",
        "#endif",
    ])

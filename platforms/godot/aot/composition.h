// The renderer and Bullet slots are compiled from all reachable scenes.
// Bind their definitions to live nodes only when the subtree enters the tree.
void forgetSpatial(int id) {
    int d = nodes[id].def;
    if (byDef[d] == id)
        byDef[d] = 0;
    if (camera == id)
        camera = 0;
}

void bindSubtree(int id) {
    const Node &n = nodes[id];
    const auto &meta = spatialMeta[n.def];
#if WITH_POOL
    if (meta.pooled)
        return;
#endif
    if (def(id).kind >= K_Node3D) {
        // A non-pooled scene has one set of renderer slots and body IDs.
        if (byDef[n.def] && byDef[n.def] != id) {
            fail(96);
            return;
        }
        byDef[n.def] = id;
        if (meta.camera)
            camera = id;
    }
    for (int child = n.first; child && !error; child = nodes[child].next)
        bindSubtree(child);
}

// The exporter already baked the transform inside the resource into a
// body's initial pose. Apply only the ancestry outside the PackedScene.
void mountBody(int id) {
    int packed = id;
    while (packed && !nodes[packed].packedRoot)
        packed = nodes[packed].parent;
    int parent = nodes[packed].parent;
    if (!parent || def(parent).kind < K_Node3D)
        return;
    V t = transformAt(parent, true);
    V basis{BASIS, t.i, t.rx, t.ry, t.rz};
    if (basisScale(basis) != 1.f) {
        fail(97);
        return;
    }
    auto &v = nodes[id].v;
    V p = composeBasis(basis, v[P_position]);
    V r = composeBasis(basis, basisOf(v[P_rotation]));
    v[P_position] = vec3(p.x + t.x, p.y + t.y, p.z + t.z);
    v[P_rotation] = vec3(r.x, r.y, r.z);
}

void activateBranch(int id) {
    bool started = worldActive;
    bindSubtree(id);
    for (int i = 0; i < BODY_COUNT && !error; ++i) {
        int body = byDef[bodies[i].def];
        if (!body || states[i].id)
            continue;
        mountBody(body);
        registerBody(i, body);
    }
#if WITH_VEHICLES
    if (!error)
        openVehicles();
#endif
    if (!started && worldActive && !error && !rasterInit())
        fail(72);
}

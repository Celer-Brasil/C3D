// APP1 owns one 3D space. Handles keep its RID distinct from body RIDs.
V spaceOf(V world3d, bool direct) {
    if (world3d.t != WORLD_3D) {
        fail(92);
        return {};
    }
    return {direct ? DIRECT_SPACE : SPACE_RID, 1};
}
V bodyRid(int id) {
    return id ? V{BODY_RID, id, float(nodes[id].gen)} : V{};
}
// Godot stores the RID set independently of both the input array and
// the array returned by the getter. Mutating either must not alter a ray.
V copyExcludes(V src) {
    V copy = array();
    if (src.t != ARRAY) {
        fail(92);
        return {};
    }
    for (int i = 0; i < length(src); ++i)
        append(copy, at(src, i));
    return copy;
}
// Slots are ordered as in ir.RAY_FIELDS. Parameters have reference semantics
// and can be retained across frames by a script.
V rayParameters(V from, V to, V mask = integer(-1), V exclude = {}) {
    V q = array(RAY_QUERY);
    append(q, from);
    append(q, to);
    append(q, mask);
    append(q, exclude.t ? copyExcludes(exclude) : array());
    append(q, boolean(true));
    append(q, boolean(false));
    append(q, boolean(false));
    append(q, boolean(true));
    return q;
}
// A query consumed immediately by intersect_ray has no observable identity.
// No script runs during this synchronous cast, so borrow the exclusions.
// The result still owns a normal Dictionary and can outlive the call.
V directRay(V state, V from, V to, V mask = integer(-1), V exclude = {}, int flags = 9) {
    if (state.t != DIRECT_SPACE || from.t != VEC3 || to.t != VEC3 ||
        (exclude.t && exclude.t != ARRAY)) {
        fail(92);
        return {};
    }
    V result = array(DICT);
    if (!worldActive || error)
        return result;
    const int count = exclude.t ? length(exclude) : 0;
    for (int i = 0; i < count; ++i) {
        V rid = at(exclude, i);
        // A freed instance may already have lent its slot to another body.
        if (rid.t != BODY_RID || !validNode({OBJECT, rid.i, rid.x}))
            continue;
        int body = bodyFor[rid.i];
        if (body >= 0 && states[body].id == rid.i)
            send((body << 8) + 125);
    }
    pose(from, to);
    send(38, mask.num());
    send(39, -1);
    send(40, flags);
    send(50, 0);
    int index = world(10, 3) - 1;
    if (index < 0 || error)
        return result;
    if (index >= BODY_COUNT || !states[index].id) {
        fail(93);
        return {};
    }
    // Copy all fields before another query can overwrite Bullet's scratch.
    int id = states[index].id;
    auto add = [&](const char *key, V value) {
        append(result, text(key));
        append(result, value);
    };
    auto vectorAt = [](int k) {
        constexpr float unit = 1.f / 65536;
        return vec3(world(14, k) * unit, world(14, k + 1) * unit, world(14, k + 2) * unit);
    };
    add("position", vectorAt(0));
    add("normal", vectorAt(3));
    add("collider", node(id));
    add("collider_id", integer(nodes[id].gen));
    add("rid", bodyRid(id));
    add("shape", integer(world(128)));
    add("face_index", integer(rayFaceIndex ? world(129) : -1));
    return result;
}
V intersectRay(V state, V q) {
    if (state.t != DIRECT_SPACE || q.t != RAY_QUERY || at(q, 3).t != ARRAY) {
        fail(92);
        return {};
    }
    int flags = 0;
    for (int i = 0; i < 4; ++i)
        flags |= int(truth(at(q, i + 4))) << i;
    return directRay(state, at(q, 0), at(q, 1), at(q, 2), at(q, 3), flags);
}

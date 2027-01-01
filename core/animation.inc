struct Pose { int root[3]; int16_t turn[kBones][3]; };
enum { AsPacked, Once, Repeat, PingPong };
static void sample(const Pack* pack, const Mesh& m, int clip, float time, int mode, Pose& p) {
    const auto* base = reinterpret_cast<const uint8_t*>(pack);
    const Clip& c = reinterpret_cast<const Clip*>(base + m.clipAt)[clip];
    const auto* data = reinterpret_cast<const int16_t*>(base + c.data);
    const int stride = 3 + 3 * int(m.bones);
    const float at = lower(time * float(c.fps), 2147483520.0f);
    int f = int(at);
    const float k = at - float(f);
    int g = f + 1;
    const int last = int(c.frames) - 1;
    if (mode == PingPong && last > 0) {
        // Espelhar os dois indices preserva a interpolacao na volta.
        f %= 2*last; g %= 2*last;
        if (f > last) f = 2*last - f;
        if (g > last) g = 2*last - g;
    } else if (mode == Repeat || (mode == AsPacked && c.loop)) {
        f %= int(c.frames); g %= int(c.frames);
    } else { f = min(f, last); g = min(g, last); }
    const int16_t *a = data + f * stride, *b = data + g * stride;
    for (int i = 0; i < 3; ++i) p.root[i] = a[i] + int(float(b[i] - a[i]) * k);
    a += 3; b += 3;
    for (uint32_t i = 0; i < m.bones; ++i) for (int j = 0; j < 3; ++j, ++a, ++b)
        p.turn[i][j] = int16_t(*a + int(float(int16_t(*b - *a)) * k));
}

#ifdef C3D_GAME_RIG
static Mat liveBones[C3D_GAME_RIG][kBones];
#endif
static void pose(State& s, int index) {
    Object& o = s.object[index];
    const Mesh& m = s.pack->mesh[o.mesh];
    const auto* base = reinterpret_cast<const uint8_t*>(s.pack);
    const auto* bone = reinterpret_cast<const Bone*>(base + m.boneAt);
    Mat world = euler(o.roll, o.pitch, o.yaw, o.pos);
#ifdef C3D_OCEAN
    // No Godot, proa = -Z e bombordo = -X. Na C3D sao +X e +Y.
    // Preservar o centro logico do personagem e da camera de seguimento.
    if (s.ocean.active && s.ocean.support[index]) {
        const auto& motion = s.ocean.hull[s.ocean.support[index]-1].pose;
        world = euler(toInt(-motion.z*10430.37835f), toInt(-motion.y*10430.37835f),
                      o.yaw, o.pos + Vec{0,0,motion.x});
    }
#endif
    o.worldScale = o.scale;
    if (o.parent >= 0 && o.parent < index && s.object[o.parent].mesh >= 0) {
        world = s.joint[o.parent][o.bone] * world;
        o.worldScale *= s.object[o.parent].worldScale;
    }
    world.x = world.x * o.scale; world.y = world.y * o.scale; world.z = world.z * o.scale;
#ifdef C3D_GAME_RIG
    for (int r = 0; r < C3D_GAME_RIG; ++r) if (::rigSlots[r] == index) {
        for (uint32_t i = 0; i < m.bones; ++i) {
            const int parent = bone[i].parent;
            s.joint[index][i] = (parent < 0 ? world : s.joint[index][parent]) * liveBones[r][i];
        }
        return;
    }
#endif
    Pose p;
    bool moves = o.clip >= 0 && uint32_t(o.clip) < m.clips;
    if (moves) {
        sample(s.pack, m, o.clip, o.time, o.mode, p);
        if (o.blend > 0 && o.oldClip >= 0) {
            Pose q;
            sample(s.pack, m, o.oldClip, o.oldTime, o.oldMode, q);
            const float k = o.blend / o.blendLength;
            for (int i = 0; i < 3; ++i) p.root[i] += int(float(q.root[i] - p.root[i]) * k);
            for (uint32_t i = 0; i < m.bones; ++i) for (int j = 0; j < 3; ++j)
                p.turn[i][j] = int16_t(p.turn[i][j] + int(float(int16_t(q.turn[i][j] - p.turn[i][j])) * k));
        }
    }
#ifdef C3D_POSE_MODIFIER
    if (const auto* modifier = C3D_POSE_MODIFIER(s,index)) {
        if (!moves) p = {};
        modifier->apply(p);
        moves = true;
    }
#endif
    for (uint32_t i = 0; i < m.bones; ++i) {
        Vec at = {bone[i].x, bone[i].y, bone[i].z};
        if (moves && !i) at = at + Vec{float(p.root[0]), float(p.root[1]), float(p.root[2])} * (1.0f/2048.0f);
        const Mat local = moves ? euler(p.turn[i][0], p.turn[i][1], p.turn[i][2], at) : euler(0, 0, 0, at);
        s.joint[index][i] = (bone[i].parent < 0 ? world : s.joint[index][bone[i].parent]) * local;
    }
}

static void animate(State& s, float dt) {
#ifdef C3D_OCEAN
    if (s.ocean.active && dt > 0) advanceOcean(s,dt);
#endif
    for (Object& o : s.object) {
        if (o.mesh < 0) continue;
        o.time += dt * o.speed;
        o.oldTime += dt * o.speed;
        o.blend = max(o.blend - dt, 0.0f);
    }
}

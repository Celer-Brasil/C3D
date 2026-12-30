// Short soft shadows on the actual visible surfaces, including steps and
// slopes. No assumed floor height or extra triangles in either geometry bin.
static void prepareContacts(State& s) {
    struct Caster { int slot; Vec offset; float radius; };
    static constexpr Caster casters[] = C3D_CONTACTS;
    static_assert(sizeof(casters)/sizeof(Caster) <= kObjects);
    s.contacts = 0;
    for (const auto& caster : casters) {
        const int i = caster.slot;
        const Object& o = s.object[i];
        if (o.mesh < 0 || !s.slotVisible(i)) continue;
        const Vec source = place(s.joint[i][0], caster.offset);
        const float radius = caster.radius * o.worldScale;
        const Vec center = toView(s, source);
        if (center.z + 6 * radius <= kNear || radius <= 0) continue;

        // Combine overlapping lamps so an object casts a single soft
        // shadow instead of darkening the same pixel once per lamp.
        Vec sum{};
        for (int j = 0; j < sceneLightCount; ++j) {
            if (!(s.lampShadows & (1u << j)) || s.lampPower[j] <= 0) continue;
            const auto& lamp = sceneLights[j];
            Vec toward;
            const float energy = lamp.incident(source, toward) * s.lampPower[j];
            if (energy > 0)
                sum = sum - toward * (energy * (lamp.energy.x + lamp.energy.y + lamp.energy.z));
        }
        const float length = root(dot(sum, sum));
        if (length < 0.001f) continue;
        const Vec dir = Vec{dot(sum,s.right), dot(sum,s.up), dot(sum,s.fwd)} * (1.0f/length);
        const Vec tail = center + dir * (4.5f * radius);
        // Project conservative camera-aligned boxes at both ends of the
        // cylinder. The shadow test below never extends beyond 1.25 radii.
        const float pad = 1.25f * radius;
        int l = s.w, r = 0, top = s.h, end = 0;
        auto bound = [&](Vec p) {
            float nearScale = s.zoom / upper(kNear, p.z - pad);
            float farScale = s.zoom / upper(kNear, p.z + pad);
            const float x = p.x - pad, y = -p.y - pad;
            const float x1 = p.x + pad, y1 = -p.y + pad;
            l = min(l, floorInt(s.w*0.5f + x * (x < 0 ? nearScale : farScale)));
            r = max(r, ceilInt(s.w*0.5f + x1 * (x1 > 0 ? nearScale : farScale)));
            top = min(top, floorInt(s.h*0.5f + y * (y < 0 ? nearScale : farScale)));
            end = max(end, ceilInt(s.h*0.5f + y1 * (y1 > 0 ? nearScale : farScale)));
        };
        bound(center);
        bound(tail);
        l = max(0,l); r = min(s.w,r); top = max(0,top); end = min(s.h,end);
        if (l >= r || top >= end) continue;
        s.contact[s.contacts++] = {center * (1.0f / radius), dir, kDepth / radius,
                                  21.0f * length / (0.5f + length), l, r, top, end};
#ifdef C3D_RETAIN_STRIPS
        s.batch[0].bounds[i].include(~0ull, top/kStrip, (end+kStrip-1)/kStrip);
#endif
    }
}

static void shadeContacts(const State& s, Work& work, int top, int end) {
    const float invZoom = 1.0f/s.zoom;
    for (int k = 0; k < s.contacts; ++k) {
        const auto& c = s.contact[k];
        for (int y = max(top,c.top); y < min(end,c.end); ++y) {
            uint32_t* row = work.px[y-top];
            const float v = (0.5f * s.h - y - 0.5f) * invZoom;
            for (int x = c.left; x < c.right; ++x) {
                const unsigned z = row[x] >> 16;
                if (!z) continue;
                const float depth = c.depthScale / float(z);
                const float u = (x + 0.5f - 0.5f * s.w) * invZoom;
                const Vec delta = Vec{u*depth, v*depth, depth} - c.center;
                const float d = dot(delta,c.dir);
                if (d < 0.65f || d >= 4.5f) continue;
                const float distance2 = dot(delta,delta);
                if (distance2 <= 1.04f) continue; // Inside the caster, including depth quantization.
                const float dist2 = distance2 - d*d;
                const float opacity = lower(1.0f, (1.5625f-dist2) * 1.25f);
                if (opacity <= 0) continue;
                const unsigned amount = toInt(c.strength * opacity * lower(1.0f, (4.5f-d)*0.45f));
                // Independent RGB565 lanes, preserving the original Z.
                const uint32_t mask = 0x07e0f81fu;
                uint32_t rgb = uint16_t(row[x]);
                rgb = (((rgb | (rgb << 16)) & mask) * (32-amount) >> 5) & mask;
                row[x] = (row[x] & 0xffff0000u) | uint16_t(rgb | (rgb >> 16));
            }
        }
    }
}

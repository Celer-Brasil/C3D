#ifdef C3D_LIGHT_SHADOWS
// Projecao curta no piso. A soma ponderada impede saltos na passagem entre
// lampadas. Um claro proximo desloca a penumbra sem soltar o pe do chao.
static Vec floorCast(const State& s, Vec center) {
    Vec sum{0,0,0};
    float weight = 0.2f;
    for (const Light& light : s.light) {
        const float power = light.r + light.g + light.b;
        if (power <= 0 || light.kind != PointLight || light.pos.z <= center.z) continue;
        const Vec d = center - light.pos;
        const float r2 = dot(d,d) + 0.05f;
        const float k = power / r2;
        sum = sum + d * (k / root(r2));
        weight += k;
    }
    return {sum.x/weight, sum.y/weight, 0};
}
#endif

static void shadow(const State& s, Batch& b, const Object& o, Vec center) {
#ifdef C3D_LIGHT_SHADOWS
    const Vec cast = floorCast(s, center);
    const float stretch = 1.1f / root(dot(cast,cast) + 0.01f);
    center = center + cast * (0.77f * o.shadow);
    constexpr int sides = 8;
#else
    constexpr int sides = 12;
#endif
    for (int ring = 0; ring < 2; ++ring) {
        Projected rim[sides];
        const float r = o.shadow * (ring ? 0.68f : 1.0f);
        for (int i = 0; i < sides; ++i) {
            Projected& p = rim[i];
            const int angle = i * (65536/sides);
            Vec offset{cosine(angle)*r, sine(angle)*r, 0};
#ifdef C3D_LIGHT_SHADOWS
            offset = offset * 0.86f + cast * (dot(cast,offset)*stretch);
#endif
            const Vec q = toView(s, center + offset);
            if (q.z < kNear) return;
            project(s, p, q);
        }
        const float none[3][3] = {{0, 0, 0}, {0, 0, 0}, {0, 0, 0}};
        for (int i = 2; i < sides; ++i) {
            const Projected* q[3] = {&rim[0], &rim[i-1], &rim[i]};
            clipTri(s, b, q, none, Shade);
        }
    }
}

#ifdef C3D_MESH_COPIES
// Immutable while the two geometry jobs consume this frame.
struct MeshCopy {
    Vec origin;
    int slot;
#ifdef C3D_MOVING_COPIES
    int rx, ry, rz;
    float scale;
#endif
};
static MeshCopy copies[C3D_MESH_COPIES];
static int copyCount;
#ifdef C3D_MOVING_COPIES
static inline Mat copyPose(const MeshCopy& copy, const Mat& model) {
    // Both geometry jobs start with the model basis for each instance.
    Mat pose = euler(copy.rx, copy.ry, copy.rz, {}) * model;
    pose.x = pose.x * copy.scale;
    pose.y = pose.y * copy.scale;
    pose.z = pose.z * copy.scale;
    pose.o = copy.origin;
    return pose;
}
#endif
static bool instanced(int slot) {
    return unsigned(slot) < kObjects && (ObjectMask(C3D_COPY_MASK) & (ObjectMask(1) << slot));
}
#endif
template<bool Cached>
static void mesh(const State& s, Batch& b, int index, int half, int model
#ifdef C3D_MESH_COPIES
                 , const Mat* poseOverride = nullptr
#endif
                 ) {
    const Object& o = s.object[index];
    const Mesh& m = s.pack->mesh[model];
    const Mat* joint = s.joint[index];
#ifdef C3D_MESH_COPIES
    if (poseOverride) joint = poseOverride;
#endif
    const auto* base = reinterpret_cast<const uint8_t*>(s.pack);
    const auto* v = reinterpret_cast<const Vertex*>(base + m.vertAt);
    const auto* f = reinterpret_cast<const Face*>(base + m.faceAt);
    const uint32_t count = min(m.verts, uint32_t(kVerts));
    const uint32_t v0 = half ? min(m.splitVert, count) : 0, v1 = half ? count : min(m.splitVert, count);
    const uint32_t f0 = half ? m.splitFace : 0, f1 = half ? m.faces : m.splitFace;
#ifdef C3D_PROFILE_GEOMETRY
    b.submitted += f1 - f0;
#endif
    Lighting light;
    // As faces de uma peca compartilham o osso. Guardar so o ultimo
    // preparo deixa espaco para o recorte na pilha de 4 KiB do clrn-video.
    Lighting::Local local;
    if constexpr (!Cached) {
        light.init(s,o);
        local.joint = nullptr;
    }
    const float halfW = float(s.w) * 0.5f, midY = middleY(s), zoom = s.zoom;
    const float depthK = kDepth * (s.bias ? 1.004f : 1.0f);
    Mat to{};
#ifdef C3D_SHADERS
    WaterEnv waterEnv;
    if (!Cached && o.shader.id == Water) initWaterEnv(s, index, waterEnv);
#endif
    for (uint32_t i = v0, last = ~0u; i < v1; ++i) {
#ifdef C3D_SHADERS
        if (!Cached && o.shader.id) {
            shaderVertex(s,b,index,i,v[i],&waterEnv);
            const auto& p = b.point[i];
            b.outside[i] = p.deep < kNear ? 16 :
                (p.x < 0) | ((p.x >= s.w)<<1) | ((p.y < 0)<<2) | ((p.y >= s.h)<<3);
            continue;
        }
#endif
        if (v[i].bone != last) {
            last = v[i].bone;
            const Mat& j = joint[last];
            const auto axis = [&](Vec a) { return Vec{dot(a, s.right), dot(a, s.up), dot(a, s.fwd)} * (1.0f/2048.0f); };
            to = {axis(j.x), axis(j.y), axis(j.z), toView(s, j.o)};
        }
        Projected& p = b.point[i];
#ifndef C3D_FLAT_MATERIALS
#ifdef C3D_GLOSS
        b.shade[i].r = -1;
#else
        if constexpr (!Cached) b.shade[i].r = -1;
#endif
#endif
        const Vec q = place(to, {float(v[i].x), float(v[i].y), float(v[i].z)});
        p.deep = q.z;
        if (q.z < kNear) {
            p.x = q.x; p.y = q.y;
            b.outside[i] = 16;
        } else {
            const float k = 1.0f / q.z;
            p.x = halfW + q.x * k * zoom;
            p.y = midY - q.y * k * zoom;
            p.z = lower(depthK * k, 65000.0f);
            // O mesmo vertice pertence a varias faces da malha. Guardar os
            // lados de fora uma vez, sem misturar coordenadas atras da camera.
            b.outside[i] = (p.x < 0) | ((p.x >= s.w)<<1) | ((p.y < 0)<<2) | ((p.y >= s.h)<<3);
        }
    }
    const int before = b.count;
#ifdef C3D_FLAT_MATERIALS
    uint32_t material = ~0u;
    float uniform[3][3]{};
#endif
    for (uint32_t i = f0; i < f1; ++i) {
        if (min(f[i].a, min(f[i].b, f[i].c)) < v0 || max(f[i].a, max(f[i].b, f[i].c)) >= v1) continue;
        uint16_t corner[3] = {f[i].a, f[i].b, f[i].c};
#ifdef C3D_REFLECTIONS
        // A camera espelhada inverte a orientacao das faces.
        if (s.mirror.capturing) { corner[1] = f[i].c; corner[2] = f[i].b; }
#endif
        const Projected* p[3] = {&b.point[corner[0]], &b.point[corner[1]], &b.point[corner[2]]};
        const int a=b.outside[corner[0]], d=b.outside[corner[1]], c=b.outside[corner[2]];
        if (a & d & c) continue;
        const int front = ((a | d | c) & 16) ? 1 : 3;
        if (!(f[i].flags & FaceDouble)) {
            // Na tela o y desce: a frente tem area negativa. Recortados, pelo volume.
            if (front == 3) {
                if ((p[1]->x - p[0]->x) * (p[2]->y - p[0]->y) - (p[1]->y - p[0]->y) * (p[2]->x - p[0]->x) >= 0) continue;
            } else {
                const Vec q = unproject(s, *p[0]);
                if (dot(cross(unproject(s, *p[1]) - q, unproject(s, *p[2]) - q), q) <= 0) continue;
            }
        }
        [[maybe_unused]] float lit[3][3];
#ifdef C3D_SHADERS
        if (!Cached && o.shader.id) {
            for (int j = 0; j < 3; ++j) {
                const Shading& q = b.shade[corner[j]];
                lit[j][0] = q.r; lit[j][1] = q.g; lit[j][2] = q.b;
            }
            clipTri(s,b,p,lit,ShaderKind+index);
            continue;
        }
#endif
#ifdef C3D_FLAT_MATERIALS
        const uint32_t rgb = uint32_t(f[i].r)<<16 | uint32_t(f[i].g)<<8 | f[i].b8;
        if (rgb != material) {
            material = rgb;
            if constexpr (Cached) {
                for (int c = 0; c < 3; ++c) uniform[0][c] = o.baked[corner[0]].rgb[c];
            } else light.color(s,f[i],nullptr,Shading{},uniform[0]);
            for (int c = 0; c < 3; ++c) uniform[1][c] = uniform[2][c] = uniform[0][c];
        }
        clipTri(s,b,p,uniform,Solid);
#else
#ifdef C3D_SWAY
        if (!Cached && s.fogFar <= 0 &&
#ifdef C3D_METALS
            (unsigned(index)>=sizeof(metals)/sizeof(*metals) || metals[index].amount==0) &&
#endif
            (f[i].flags == FaceGlow || f[i].flags == (FaceGlow | FaceDouble))) {
            // Cor por face em cenas Godot sem nevoa. Texturas e cores
            // interpoladas continuam usando o caminho geral.
            light.color(s,f[i],nullptr,Shading{},lit[0]);
            for (int c=0; c<3; ++c) lit[1][c] = lit[2][c] = lit[0][c];
            clipTri(s,b,p,lit,Uniform);
            continue;
        }
#endif
        const TexCoords* surface = nullptr;
#ifdef C3D_TEXTURE_TRIS
        TexCoords uv;
        const unsigned id = f[i].flags >> 3;
        if (id && s.textures && s.pack->magic == kTextureMagic) {
            const auto* offsets = reinterpret_cast<const uint32_t*>(base + 8 + s.pack->meshes*sizeof(Mesh));
            uv.image = reinterpret_cast<const Texture*>(base + offsets[id-1]);
            const auto* coords = reinterpret_cast<const UV*>(v + m.verts);
            for (int j = 0; j < 3; ++j) {
                const UV a = coords[corner[j]];
                uv.uv[j][0] = float(a.u) * (1.0f/2048);
                uv.uv[j][1] = float(a.v) * (1.0f/2048);
#ifdef C3D_CLEARCOAT
                uv.uv[j][2] = 0;
#endif
            }
            surface = &uv;
        }
#endif
        for (int j = 0; j < 3; ++j) {
            const unsigned k = corner[j];
            if constexpr (Cached) {
                const auto &entry = o.baked[k];
#ifdef C3D_GLOSS
                if (entry.specular > 0) {
                    // Each half owns its vertices. Reuse the final color across
                    // adjacent triangles while the camera stays fixed this frame.
                    auto& shade = b.shade[k];
                    if (shade.r < 0)
                        shadeGloss(s, *joint, v[k], entry, finishes[index], shade);
                    lit[j][0] = shade.r; lit[j][1] = shade.g; lit[j][2] = shade.b;
                    continue;
                }
#endif
                for (int c = 0; c < 3; ++c) lit[j][c] = entry.rgb[c];
            } else {
                auto& q = b.shade[k];
                if (q.r < 0) {
                    // Emissivos usam somente a nevoa. Manter r negativo ate
                    // uma face difusa pedir iluminacao deste mesmo vertice.
                    if (f[i].flags & FaceGlow) {
                        q.fog = s.fogFar > 0 ? clamp(p[j]->deep/s.fogFar,0.0f,1.0f) : 0;
                    } else {
                        const Mat& bone = joint[v[k].bone];
                        if (local.joint != &bone) light.prepare(local,bone,o);
                        light.shine(s,local,v[k],p[j]->deep,q);
                    }
                }
                const auto* rgb = vertexColors(base, m);
                light.color(s,f[i],(f[i].flags & FaceVertexRGB) ? rgb+3*k : rgb,q,lit[j],surface != nullptr);
#ifdef C3D_CLEARCOAT
                if (!(f[i].flags & FaceGlow) && q.coat > 0) {
                    if (surface) uv.uv[j][2] = q.coat;
                    else for (float& c : lit[j]) c = lower(247.0f,c + q.coat);
                }
#endif
            }
#ifdef C3D_METALS
            if (unsigned(index)<sizeof(metals)/sizeof(*metals) && metals[index].amount>0)
                reflectMetal(s,joint[v[k].bone],v[k],metals[index],lit[j]);
#endif
        }
        clipTri(s, b, p, lit, Solid, surface);
#endif
    }
#ifdef C3D_DECALS
    for (int k = before; k < b.count; ++k) b.receiver[k] = index;
#endif
    b.visible += b.count - before;
#ifdef C3D_SHADERS
    if (o.shader.id) b.shaded += b.count - before;
#endif
}

static void bin(State& s) {
    uint32_t total = 0;
    const int strips = (s.h + kStrip - 1) / kStrip;
    for (int i = 0; i < strips; ++i) s.first[i] = total += s.batch[0].first[i] + s.batch[1].first[i];
    s.first[strips] = total;
    // De tras para diante: cada faixa termina na ordem de envio, com os
    // triangulos da primeira lista (que tem as sombras) antes.
    for (int b = 1; b >= 0; --b) for (int i = s.batch[b].count - 1; i >= 0; --i) {
        const uint32_t rows = s.batch[b].rows[i];
        for (uint32_t k = (rows >> 16) / kStrip, e = ((rows & 0xffff) - 1) / kStrip; k <= e; ++k) s.ref[--s.first[k]] = uint16_t(b << 15 | i);
    }
}

struct Share { State* s; int batch; const int* models; };
// Distancia aos planos sem normalizar. O recorte vertical pode deslocar
// o centro da projecao ate para fora do alvo.
struct Frustum {
    float x, top, bottom, nx, nt, nb;
    explicit Frustum(const State& s) : Frustum(s.w, s.h, middleY(s), s.zoom) {}
    Frustum(float width, float height, float middle, float zoom) {
        const float inv = 1.0f/max(zoom,0.001f);
        x = 0.5f*width*inv;
        top = middle*inv;
        bottom = (height-middle)*inv;
        nx = root(1+x*x); nt = root(1+top*top); nb = root(1+bottom*bottom);
    }
    bool outside(Vec v, float r) const {
        return v.z+r < kNear || size(v.x) > x*v.z + nx*r ||
               v.y > top*v.z + nt*r || -v.y > bottom*v.z + nb*r;
    }
};

static void geometry(void* arg) {
    const auto& job = *static_cast<Share*>(arg);
    State& s = *job.s;
    Batch& b = s.batch[job.batch];
#ifdef C3D_FOOTPRINTS
    for (auto& box : b.bounds) box = {};
    b.current = 0;
#endif
    for (auto& v : b.dirty) v = 0;
    for (auto& v : b.first) v = 0;
    b.refs = 0;
#ifdef C3D_SHADERS
    b.shaded = 0;
#endif
#ifdef C3D_TEXTURE_TRIS
    b.mapped = b.fallback = 0;
#ifdef C3D_MIPMAPS
    b.minified = 0;
#endif
#endif
    b.count = b.visible = b.dropped = 0;
#ifdef C3D_PROFILE_GEOMETRY
    b.submitted = 0;
#endif
    bool shadows = !job.batch;
#ifdef C3D_REFLECTIONS
    shadows = shadows && !s.mirror.capturing;
#endif
#ifdef C3D_NO_FLOOR_SHADOWS
    shadows = false;
#endif
    if (shadows) for (int i = 0; i < kObjects; ++i) {
        const Object& o = s.object[i];
        if (o.mesh < 0 || o.shadow <= 0 || !s.slotVisible(i)) continue;
#ifdef C3D_FOOTPRINTS
        b.current = i;
#endif
        shadow(s, b, o, {s.joint[i][0].o.x, s.joint[i][0].o.y, o.pos.z + 0.01f});
    }
#ifdef C3D_SWAY
    const int first = s.sway.regions;
    if (first < kObjects) {
        auto& prefix = s.sway.prefix[job.batch];
        const int strips = (s.h + kStrip-1)/kStrip;
        if (s.sway.stationary && prefix.valid) {
            b.visible = b.count = prefix.count;
            b.refs = prefix.refs;
            for (int i=0; i<strips; ++i) {
                b.dirty[i] = s.sway.retained ? 0 : prefix.dirty[i];
                b.first[i] = prefix.first[i];
            }
        } else {
            for (int i=0; i<s.shownCount; ++i)
                if (s.order[i] >= first && job.models[i] >= 0)
                    mesh<false>(s,b,s.order[i],job.batch,job.models[i]);
            prefix.valid = !b.dropped;
#ifdef C3D_TEXTURE_TRIS
            prefix.valid = prefix.valid && !b.mapped && !b.fallback;
#endif
            prefix.count = b.count;
            prefix.refs = b.refs;
            for (int i=0; i<strips; ++i) {
                prefix.dirty[i] = b.dirty[i];
                prefix.first[i] = b.first[i];
            }
        }
    }
#endif
    for (int i = 0; i < s.shownCount; ++i) {
        const int index = s.order[i];
#ifdef C3D_SWAY
        if (index >= first) continue;
#endif
        const Object& o = s.object[index];
        const int model = job.models[i];
        if (model < 0) continue;
#ifdef C3D_FOOTPRINTS
        b.current = index;
#endif
#ifdef C3D_MESH_COPIES
        if (instanced(index)) {
            Mat pose = s.joint[index][0];
            const Frustum frustum(s);
            const float radius = s.pack->mesh[model].radius * o.worldScale;
            for (int j = 0; j < copyCount; ++j) {
                const auto& copy = copies[j];
                if (copy.slot != index) continue;
#ifdef C3D_MOVING_COPIES
                if (frustum.outside(toView(s, copy.origin), radius * size(copy.scale))) continue;
                pose = copyPose(copy, s.joint[index][0]);
#else
                if (frustum.outside(toView(s, copy.origin), radius)) continue;
                pose.o = copy.origin;
#endif
                mesh<false>(s, b, index, job.batch, model, &pose);
            }
            continue;
        }
#endif
        // As cores em cache seguem os indices da malha original.
        if (o.baked && model == o.mesh) mesh<true>(s,b,index,job.batch,model);
        else mesh<false>(s,b,index,job.batch,model);
    }
}

static void buildGeometry(State& s, CelerIO* io) {
    // A vista principal roda depois do espelho e deixa seus contadores.
    s.culled = 0;
#ifdef C3D_LOD
    s.lodCount = s.savedFaces = 0;
#endif
    const Frustum frustum(s);
    int models[kObjects];
    for (int i = 0; i < s.shownCount; ++i) {
        const int index = s.order[i];
        const Object& o = s.object[index];
        int& model = models[i];
        model = o.mesh;
#ifdef C3D_LOD
        if (o.reduced) model = o.lodMesh;
#endif
#ifdef C3D_REFLECTIONS
        if (s.mirror.capturing) {
            if (o.shader.id) { model = -1; continue; }
            if (o.reflectionMesh >= 0) model = o.reflectionMesh;
        }
#endif
#ifdef C3D_SHADERS
        // Um shader pode deslocar vertices para fora da esfera original.
        const bool movable = o.shader.id != 0;
#else
        constexpr bool movable = false;
#endif
#ifdef C3D_MESH_COPIES
        if (instanced(index)) continue; // Each origin has its own frustum test.
#endif
        if (!movable && frustum.outside(toView(s,s.joint[index][0].o),
                                         s.pack->mesh[model].radius*o.worldScale)) {
            ++s.culled;
            model = -1;
            continue;
        }
#ifdef C3D_LOD
        if (o.reduced) {
            ++s.lodCount;
            s.savedFaces += s.pack->mesh[o.mesh].faces - s.pack->mesh[o.lodMesh].faces;
        }
#endif
    }
    Share share[2] = {{&s, 0, models}, {&s, 1, models}};
    const bool pair = io && io->forkFrame(io->ctx,geometry,&share[1]);
    geometry(&share[0]);
    if (pair) io->joinFrame(io->ctx);
    else geometry(&share[1]);
}

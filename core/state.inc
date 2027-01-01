// ---- Arquivos. Gerados por modelkit.py e packroom.py, little endian, blocos alinhados em 4.
struct Bone { int32_t parent; float x, y, z; };
struct Vertex { int16_t x, y, z; int8_t nx, ny, nz; uint8_t bone; uint8_t pad[2]; }; // 1/2048 m
struct Face { uint16_t a, b, c; uint8_t r, g, b8, flags; };                    // cor linear
enum { FaceGlow = 1, FaceDouble = 2, FaceVertexRGB = 4 };
struct Clip { uint32_t frames, fps, loop, data; };   // data: por quadro, raiz xyz e rx ry rz por osso
/** Ate splitVert e splitFace as faces so usam vertices da primeira metade. */
struct Mesh { uint32_t bones, verts, faces, clips, boneAt, vertAt, faceAt, clipAt, splitVert, splitFace; float radius; };
// Quando a malha tem UV e RGB, a tabela de cores vem depois dos UVs,
// alinhada a quatro bytes e imediatamente antes das faces.
static inline const uint8_t* vertexColors(const uint8_t* base, const Mesh& m) {
    const auto* table = base + m.vertAt + m.verts*sizeof(Vertex);
#if defined(C3D_TEXTURE_TRIS) && defined(C3D_VERTEX_RGB)
    if (m.faceAt >= m.vertAt + (sizeof(Vertex)+4+3)*m.verts) table += 4*m.verts;
#endif
    return table;
}
struct Pack { uint32_t magic, meshes; Mesh mesh[1]; };
struct View { float eye[3], right[3], up[3], fwd[3], focal; uint32_t color, colorSize, depth, depthSize; uint16_t palette[256]; };
struct Room { uint32_t magic, views, w, h; View view[1]; };
constexpr uint32_t kPackMagic = 0x314d3343u, kRoomMagic = 0x31523343u; // C3M1, C3R1
constexpr uint32_t kTextureMagic = 0x324d3343u; // C3M2: tabela de offsets depois das malhas
struct TexCoords;
#ifdef C3D_TEXTURE_TRIS
static_assert(C3D_TEXTURE_TRIS > 0 && C3D_TEXTURE_TRIS <= kTris && !(C3D_TEXTURE_TRIS & 1));
struct UV { int16_t u, v; }; // Q5.11
// Clamp bits 0/1 select U/V edges, 2..5 count smaller mips, 6 selects RGBA4444.
struct Texture { uint16_t width, height; uint32_t clamp; };
#ifdef C3D_CLEARCOAT
constexpr int kAttributes = 3; // UV plus screen-space coat intensity
#else
constexpr int kAttributes = 2;
#endif
struct TexCoords { const Texture* image; float uv[3][kAttributes]; };
// (u/z, v/z, 1/z) no centro do pixel de referencia e gradientes na tela.
struct Mapping {
    const Texture* image;
    Vec at, dx, dy;
#ifdef C3D_CLEARCOAT
    Vec coat;
#endif
};
#endif

/** Pronto para somar inteiros: bordas em 16.16, z em 16.14, cores em 8.16. As
 *  contas podem dar a volta em 32 bits, so o valor final precisa caber. */
struct Tri {
    int16_t y0, y1, y2, x;        // linhas [y0,y1) e [y1,y2); coluna de referencia
    int32_t edge[3], slope[3];    // borda longa, curta de cima, curta de baixo
    int32_t at[4];                 // em (x, y0)
#ifdef C3D_FLAT_MATERIALS
    int32_t dx[1], dy[1];          // somente profundidade
#else
    int32_t dx[4], dy[4];
#endif
    uint32_t kind;
};
enum { Solid = 0, Shade = 1, Uniform = 2, Mapped = 3 }; // Mapped + indice no lote
#ifdef C3D_SHADERS
constexpr uint32_t ShaderKind = 65536; // + indice do objeto, fora da faixa de Mapping
struct Shader {
    int id;
    uint32_t color, accent;
    float time, speed, u[4];
};
struct Impact { int slot; float x, y, height, age; };
#ifdef C3D_REFLECTIONS
struct Reflection {
#ifndef C3D_LANTERN
    uint16_t image[(kMaxH+3)/4][kMaxW/4];
#endif
    uint32_t coverage[(kMaxH+31)/32];
    int slot, strength, tris, dropped;
    uint32_t ticks;
    bool capturing;
    float plane;
};
#endif
#endif

struct Lit {
    float rgb[3];
#ifdef C3D_GLOSS
    float specular;
    int8_t lx, ly, lz;
    uint8_t lamp;
#endif
};
struct Object {
#ifdef C3D_LOD
    int lodMesh;
    uint16_t lodBelow;
    uint8_t lodMargin;
    bool reduced;
#endif
#ifdef C3D_REFLECTIONS
    int reflectionMesh;
#endif
#ifdef C3D_SHADERS
    Shader shader;
#endif
    const Lit* baked;
    int mesh, clip, oldClip, parent, bone;
    uint8_t mode, oldMode;
    Vec pos;
    int yaw, pitch, roll;
    float scale, worldScale, time, speed, oldTime, blend, blendLength, shadow;
    int tint;
};
enum { PointLight, DirectionalLight, SpotLight };
struct Light {
    Vec pos;
    float r, g, b;
    Vec direction; // sentido dos raios no mundo
    float outer, inner, invWidth;
    int kind;
};
#ifdef C3D_OCEAN
struct SwellPoint { int x, z, height; };
#endif
/** Pixel = profundidade << 16 | cor, numa linha de cache so. O passo foge de
 *  potencias de dois para as linhas nao disputarem os mesmos conjuntos. */
struct Work {
#ifdef C3D_ATMOSPHERE
    bool lightFaces;
    int grade;
    uint16_t sunR[32], sunG[64], sunB[32];
    uint32_t pairR[32], pairG[64], pairB[32];
#endif
#ifdef C3D_OCEAN
    SwellPoint sea[2][130];
#endif
    alignas(16) uint32_t px[kStrip][kMaxW + 16];
#ifdef C3D_DECALS
    uint8_t receiver[kStrip][kMaxW];
#endif
#ifdef C3D_WATER_PERSPECTIVE
    struct Scan { int owner; uint32_t u, v, du, dv; } scan[kStrip];
#endif
};
/** deep = distancia da camera. Atras do plano proximo,
 *  x e y guardam a posicao na camera em vez da tela. */
struct alignas(16) Projected { float x, y, z, deep; };
static_assert(sizeof(Projected) == 16);
struct Shading {
    float r, g, b, fog; // r < 0: ainda sem luz
#ifdef C3D_CLEARCOAT
    float coat;
#endif
};

/** Saida de um nucleo na fase de geometria. Cada um enche a sua. */
#if defined(C3D_CANVAS_OFFSET) && defined(C3D_STATIC_LAYER)
// Rigid meshes in a fixed-camera world. Preserve independent projected
// bounds for both halves of each mesh and both buffers of the display.
#define C3D_POSE_DAMAGE
#endif
#if defined(C3D_POSE_DAMAGE) || defined(C3D_RETAIN_STRIPS)
#define C3D_FOOTPRINTS
struct Footprint {
    uint64_t columns;
    int top, end;
    void include(uint64_t bits, int a, int b) {
        if (!bits) return;
        if (!columns || a<top) top=a;
        if (!columns || b>end) end=b;
        columns |= bits;
    }
    void mark(uint64_t* rows) const {
        for (int i=top; i<end; ++i) rows[i] |= columns;
    }
};
#endif
struct Batch {
#ifdef C3D_FOOTPRINTS
    Footprint bounds[kObjects];
    int current;
#endif
#ifdef C3D_SHADERS
    int shaded;
#endif
    Projected point[kVerts];
    uint8_t outside[kVerts];
    Shading shade[kVerts];
    Tri tri[kTris / 2];
#ifdef C3D_DECALS
    uint8_t receiver[kTris / 2];
#endif
#ifdef C3D_TEXTURE_TRIS
    Mapping mapping[C3D_TEXTURE_TRIS / 2];
    int mapped, fallback;
#ifdef C3D_MIPMAPS
    int minified;
#endif
#endif
    uint32_t rows[kTris / 2];     // primeira linha << 16 | fim, para distribuir
    uint64_t dirty[kStrips];
    uint32_t first[kStrips], refs;
    int count, visible, dropped;
#ifdef C3D_PROFILE_GEOMETRY
    uint32_t submitted;
#endif
};

#ifdef C3D_SWAY
#ifndef C3D_SWAY_TRIS
#ifdef C3D_DENSE_SWAY
#define C3D_SWAY_TRIS 10000
#else
#define C3D_SWAY_TRIS C3D_MAX_TRIANGLES
#endif
#endif
constexpr int kBlades = C3D_SWAY_TRIS;
struct Sway {
    struct Blade {
        int16_t start, middle, end, slot;
        uint32_t edge[3], slope[3], z, dx, dy, color;
    };
    // Superficies paralelas ao mar: cada linha tem profundidade constante.
    // Um intervalo por triangulo e linha, sem armazenar pixels da imagem.
    struct Span { uint16_t left, right, id; uint8_t slot, row; uint32_t depthColor; };
    // Vegetacao densa: guardar tambem a inclinacao de 1/z de cada linha.
    struct Run { uint16_t start, end, id, color; uint32_t depth, step; };
    static constexpr int capacity = kBlades * sizeof(Blade) / sizeof(Run);
    // Folhas pequenas costumam ocupar um ou dois pixels por linha. Guardar
    // cada amostra com o Z ja arredondado aproveita a mesma reserva das faces.
    // slotX = primeira amostra da face | slot (5) | x+4 (10). rowId = linha (2) | face (14).
    struct Sample { uint16_t slotX, rowId; uint32_t depthColor; };
    struct Samples {
        static constexpr int rawLimit = kBlades * sizeof(Blade) / (sizeof(Sample)+sizeof(uint16_t));
        static constexpr int limit = rawLimit > 65534 ? 65534 : rawLimit;
        Sample data[limit];
        uint16_t order[limit];
    };
    static_assert(sizeof(Samples) <= sizeof(Blade)*kBlades);
    union { Blade faces[kBlades]; Span spans[kTris*4]; Run runs[capacity]; Samples samples; };
    bool sampled;
    bool linear;
    struct Bounds { uint8_t top, bottom, lo, hi; };
    Bounds bounds[kBlades];
    uint16_t refs[kRefs];
    // As regioes sem textura ocupam o inicio dos dois lotes. Se a
    // camera parar, suas listas continuam validas para nova pintura.
    struct Prefix {
        uint64_t dirty[kStrips];
        uint32_t first[kStrips], refs;
        int count;
        bool valid;
    } prefix[2];
    Vec eye;
    bool stationary, retained;
    uint64_t stopped[2][kStrips];
    int regions, follow;
    Vec offset[kObjects];
    ObjectMask mask;
    uint64_t dirty[kStrips], group[kObjects][kStrips];
    int begin[kObjects], shown[2][kObjects], previous[2];
    int first[kStrips+1], shift[kObjects], painted[kStrips];
    uint8_t slotMap[32];
    int count, limit, slots;
    bool ready;
};
#endif

#ifdef C3D_ATMOSPHERE
// Composicao no alvo 512 x 300 antes do HUD de 1024 x 600.
struct Atmosphere {
    bool active, flat, aimed;
    Vec target;
    float warning, ground;
    struct Profile { int slot, water; uint16_t color; Vec point[8]; };
    const Profile* profiles;
    int layers, surface[kStrips];
    struct Edge { int16_t lo, hi; } edges[300];
    float clock, rain, strike, speed, slope;
    int lamp, amount, x, y, boltX, boltY;
    uint16_t color;
    struct Mark { int16_t x, y, end, next; uint16_t color; };
    Mark marks[2048];
    int count, head[kStrips];
    uint64_t previous[2][kStrips], mask[kStrips];
    int8_t grade[2][kStrips];
};
#endif

#ifdef C3D_LANTERN
struct Lantern {
    static constexpr int Across = (kBgW/8+1+7) & ~7, Down = kBgH/8+1, Bodies = 6;
    static constexpr int Columns = 64, Depth = 3;
    struct Point { int16_t x, y, z; int8_t nx, ny, nz; uint8_t base; }; // 1/1024 m
    struct Block { float at, slope; };
    struct Body { float x, y, r, height; };
    struct Key { Vec origin, ahead; float power, glow, burst; };
    bool on, fresh, stale;
    int slot, bone, night, dim, across, down, bodies;
    float offsetX, offsetZ, strength, inner, outer, pitch, falloff, glowRadius, glowStrength, flash;
    Vec origin, ahead;
    float power, glow, burst;
    Key key;
    Body body[Bodies], last[Bodies];
    float height[kSolids];
    Block block[Columns][Depth];
    uint64_t edge[Down][2], touched[kStrips];
    // Blocos de 8 x 8 celulas. Os que ficam fora do cone nem sao lidos.
    static constexpr int Cells = (Across/8)*(Down/8+1);
    struct Bound { float x, y, z, r; } bound[Cells];
    uint8_t inside[Cells], busy[Cells], moved[2][Cells];
    uint32_t beat;
    bool all, half, hold, late; // hold: so a area do clarao muda neste quadro. late: degraus pequenos ainda na fila
    alignas(8) uint8_t level[Across*Down];
    alignas(8) uint8_t shown[2][Across*Down];
};
#endif

struct State {
#ifdef C3D_LANTERN
    Lantern lantern;
    // O reflexo so existe com camera livre e a lanterna so com vista fixa.
    // Cada volta a uma vista refaz os pontos, entao os dois dividem a memoria.
    union {
        Lantern::Point point[Lantern::Across*Lantern::Down];
#ifdef C3D_REFLECTIONS
        uint16_t image[(kMaxH+3)/4][kMaxW/4];
#endif
    } shared;
#endif
#ifdef C3D_DECALS
    uint32_t layers[kObjects];
    struct Projector {
        const uint32_t* pixels;
        const uint8_t* fade;
        unsigned mask;
        Vec origin, axis[3], center, view[3];
        int left, right, top, end;
    } decals[C3D_DECALS];
    int decalCount;
#endif
#ifdef C3D_SCENE_LIGHTS
    float lampPower[32];
    uint32_t lampShadows;
#endif
#ifdef C3D_CONTACTS
    struct Contact {
        Vec center, dir;
        float depthScale, strength;
        int left, right, top, end;
    } contact[kObjects];
    int contacts;
#endif
#ifdef C3D_RETAIN_STRIPS
    // Only the APP1 rigid renderer supplies this frame-to-frame contract.
    struct Damage {
        ObjectMask moved;
        int first, end;
        bool full;
        void include(const Batch& batch) {
            for (int i = 0; i < kObjects; ++i) {
                if (!(moved & (ObjectMask(1) << i))) continue;
                const auto& box = batch.bounds[i];
                if (box.columns) {
                    first = min(first, box.top);
                    end = max(end, box.end);
                }
            }
        }
    } damage;
#endif
#ifdef C3D_POSE_DAMAGE
    Footprint previous[2][kObjects];
    ObjectMask changed[2];
    bool packet;
#endif
#ifdef C3D_ATMOSPHERE
    Atmosphere weather;
#endif
#ifdef C3D_OCEAN
    struct Ocean {
        bool active;
        float time;
        float storm;
        bool dark[2];
        ObjectMask hulls;
        uint8_t support[kObjects]; // zero ou indice do casco + 1
        struct Hull {
            float length, width; // bracos a partir do centro, em metros
            Vec pose, velocity;  // altura, arfagem e balanco
        } hull[kObjects];
        int segments[kStrips+1], painted[kStrips];
        int16_t wave[256], wave6[256], wave3[256];
        float lastEye, lastStorm, factor[321];
        uint32_t factorQ30[321];
        uint64_t highlights[2][kStrips];
    } ocean;
#endif
#ifdef C3D_SWAY
    Sway sway;
#endif
#ifdef C3D_SCRIPT_STATE
    C3D_SCRIPT_STATE scripts;
#endif
#ifdef C3D_STATIC_GEOMETRY
    bool projected;
#ifdef C3D_RETAIN_RIGID
    struct {
        unsigned redraw;
        ObjectMask visible;
        Vec eye, target;
        float focal;
        struct { Vec pos; int yaw, pitch, roll, tint; float scale; } pose[kObjects];
    } retained;
#endif
#endif
    uint32_t culled;
#ifdef C3D_LOD
    uint32_t lodCount, savedFaces;
#endif
#ifdef C3D_SHADERS
    int8_t ripple[64*64];
    uint16_t water[kObjects][256];
    const int8_t* fastRipple;
    const uint16_t* fastWater;
    int fastWaterSlot;
    Impact hits[4];
#ifdef C3D_WATER_RANGE
    int waterTop[kObjects];
#endif
#ifdef C3D_REFLECTIONS
    Reflection mirror;
#endif
#endif
#ifdef C3D_STATIC_LAYER
    // Cor RGB565 e profundidade em uma so leitura por pixel.
    alignas(16) uint32_t layer[512*300];
    ObjectMask layerMask;
    int layerVisible;
    bool layerReady;
#endif
#if defined(C3D_STATIC_LAYER) || defined(C3D_SWAY)
    bool layerWriting;
#endif
    Work work[2];
    Batch batch[2];
    uint32_t first[kStrips+1];
    uint16_t ref[kRefs];
    uint64_t dirty[kStrips], shown[2][kStrips], paintedMask[kStrips];
    Mat joint[kObjects][kBones];
    Object object[kObjects];
#ifdef C3D_HALOS
    struct Emitter { uint32_t rgb; int radius; float height; } emitter[kObjects];
    struct Halo { int x,y,r,depth,red,green,blue; } halos[kObjects];
    int haloCount;
#endif
#ifdef C3D_LIGHT_CACHE_VERTS
    Lit lighting[C3D_LIGHT_CACHE_VERTS];
#endif
    Light light[kLights];
#ifdef C3D_LANTERN
    uint16_t lut[32][256];
#else
    uint16_t lut[256];
#endif
#ifdef C3D_DITHER_SKY
    uint16_t sky[kMaxH][4];
#else
    uint16_t sky[kMaxH];
#endif
    float gamma[256];             // raiz de 0..1
#ifdef C3D_TEXTURE_TRIS
    bool textures;
#ifdef C3D_MIPMAPS
    bool mipmaps;
#endif
    float fogScale;
    int haze[3];
#endif
    const Pack* pack;
    const Room* room;
    const View* view;
    Vec eye, right, up, fwd, target, ambient, fog;
    float focal, zoom, fogFar;
    uint32_t skyTop, skyBottom, skyDone[4];
#ifdef C3D_PROCEDURAL_SKY
    const uint32_t* skyRamp;
    float skyGain;
    uint32_t fogRGB;
#endif
    int fade, fadeDone, slot, valid, visible, dropped, tiles, bias;
#ifdef C3D_SCALE_OFFSET
    bool scaled;
#endif
#ifdef C3D_PIXEL_SCALE
    int pixelScale, trimX;
#ifdef C3D_RETAIN_HUD
    uint64_t cover[kStrips], overlay[2][kStrips];
    bool refreshHud;
#ifdef C3D_RETAIN_SIX
    // Final RGB565, before the HUD. Each panel buffer owns its previous frame.
    uint32_t previousSix[2][100][88];
    unsigned relight;
#endif
#endif
#endif
    CelerScreen* screen;
    uint32_t ticks[4];
    float solid[kSolids][4];      // x0, y0, x1, y1
    int solids;
#ifdef C3D_NAVIGATION
    // Coordenadas em mm. Cada bit da consulta representa uma esquina.
    int navWalls, navCorners;
    int16_t navWall[kSolids][4], navCorner[32][2];
#endif
    int w, h, cropY, shownCount;
    uint32_t nextStrip;
    ObjectMask visibleMask;
    bool slotVisible(int slot) const { return (visibleMask & (ObjectMask(1) << slot)) != 0; }
    uint8_t order[kObjects];
    uint8_t index[kBgW * kBgH];
    uint16_t depth[kBgW * kBgH];
};
constexpr uint32_t kStateAt = 128;
constexpr uint32_t kArena = (kStateAt + sizeof(State) + 63) & ~63u;
static State& state(void* scratch) { return *reinterpret_cast<State*>(static_cast<uint8_t*>(scratch) + kStateAt); }

static uint16_t pack565(int r, int g, int b) { return uint16_t((r >> 3) << 11 | (g >> 2) << 5 | b >> 3); }
static uint16_t swap(uint16_t v) { return uint16_t(v << 8 | v >> 8); }

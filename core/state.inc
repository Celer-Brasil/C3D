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
// Bits 0 e 1 de clamp: bordas U/V. Os demais contam niveis menores apos RGB565.
struct Texture { uint16_t width, height; uint32_t clamp; };
struct TexCoords { const Texture* image; float uv[3][2]; };
// (u/z, v/z, 1/z) no centro do pixel de referencia e gradientes na tela.
struct Mapping { const Texture* image; Vec at, dx, dy; };
#endif

/** Pronto para somar inteiros: bordas em 16.16, z em 16.14, cores em 8.16. As
 *  contas podem dar a volta em 32 bits, so o valor final precisa caber. */
struct Tri {
    int16_t y0, y1, y2, x;        // linhas [y0,y1) e [y1,y2); coluna de referencia
    int32_t edge[3], slope[3];    // borda longa, curta de cima, curta de baixo
    int32_t at[4], dx[4], dy[4];  // em (x, y0)
    uint32_t kind;
};
enum { Solid = 0, Shade = 1, Mapped = 2 }; // Mapped + indice no lote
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
    uint16_t image[(kMaxH+3)/4][kMaxW/4];
    uint32_t coverage[(kMaxH+31)/32];
    int slot, strength, tris, dropped;
    uint32_t ticks;
    bool capturing;
    float plane;
};
#endif
#endif

struct Lit { float rgb[3]; };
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
/** Pixel = profundidade << 16 | cor, numa linha de cache so. O passo foge de
 *  potencias de dois para as linhas nao disputarem os mesmos conjuntos. */
struct Work {
    uint32_t px[kStrip][kMaxW + 16];
#ifdef C3D_WATER_PERSPECTIVE
    struct Scan { int owner; uint32_t u, v, du, dv; } scan[kStrip];
#endif
};
/** deep = distancia da camera. Atras do plano proximo,
 *  x e y guardam a posicao na camera em vez da tela. */
struct alignas(16) Projected { float x, y, z, deep; };
static_assert(sizeof(Projected) == 16);
struct Shading { float r, g, b, fog; }; // r < 0: ainda sem luz

/** Saida de um nucleo na fase de geometria. Cada um enche a sua. */
struct Batch {
#ifdef C3D_SHADERS
    int shaded;
#endif
    Projected point[kVerts];
    Shading shade[kVerts];
    Tri tri[kTris / 2];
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
};

struct State {
#ifdef C3D_SCRIPT_STATE
    C3D_SCRIPT_STATE scripts;
#endif
    uint32_t culled;
#ifdef C3D_LOD
    uint32_t lodCount, savedFaces;
#endif
#ifdef C3D_SHADERS
    int8_t ripple[64*64];
    uint16_t water[kObjects][256];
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
    uint32_t layer[512*300], layerMask;
    bool layerReady, layerWriting;
#endif
    Work work[2];
    Batch batch[2];
    uint32_t first[kStrips+1];
    uint16_t ref[kRefs];
    uint64_t dirty[kStrips], shown[2][kStrips];
    Mat joint[kObjects][kBones];
    Object object[kObjects];
#ifdef C3D_LIGHT_CACHE_VERTS
    Lit lighting[C3D_LIGHT_CACHE_VERTS];
#endif
    Light light[kLights];
    uint16_t lut[256];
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
    int fade, fadeDone, slot, valid, visible, dropped, tiles, bias;
#ifdef C3D_SCALE_OFFSET
    bool scaled;
#endif
#ifdef C3D_PIXEL_SCALE
    int pixelScale, trimX;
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
    uint32_t visibleMask;
    bool slotVisible(int slot) const { return (visibleMask & (1u << slot)) != 0; }
    uint8_t order[kObjects];
    uint8_t index[kBgW * kBgH];
    uint16_t depth[kBgW * kBgH];
};
constexpr uint32_t kStateAt = 128;
constexpr uint32_t kArena = (kStateAt + sizeof(State) + 63) & ~63u;
static State& state(void* scratch) { return *reinterpret_cast<State*>(static_cast<uint8_t*>(scratch) + kStateAt); }

static uint16_t pack565(int r, int g, int b) { return uint16_t((r >> 3) << 11 | (g >> 2) << 5 | b >> 3); }
static uint16_t swap(uint16_t v) { return uint16_t(v << 8 | v >> 8); }

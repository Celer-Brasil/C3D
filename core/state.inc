// ---- Arquivos. Gerados por modelkit.py e packroom.py, little endian, blocos alinhados em 4.
struct Bone { int32_t parent; float x, y, z; };
struct Vertex { int16_t x, y, z; int8_t nx, ny, nz; uint8_t bone; uint8_t pad[2]; }; // 1/2048 m
struct Face { uint16_t a, b, c; uint8_t r, g, b8, flags; };                    // cor linear
enum { FaceGlow = 1, FaceDouble = 2, FaceVertexRGB = 4 };
struct Clip { uint32_t frames, fps, loop, data; };   // data: por quadro, raiz xyz e rx ry rz por osso
/** Ate splitVert e splitFace as faces so usam vertices da primeira metade. */
struct Mesh { uint32_t bones, verts, faces, clips, boneAt, vertAt, faceAt, clipAt, splitVert, splitFace; float radius; };
struct Pack { uint32_t magic, meshes; Mesh mesh[1]; };
struct View { float eye[3], right[3], up[3], fwd[3], focal; uint32_t color, colorSize, depth, depthSize; uint16_t palette[256]; };
struct Room { uint32_t magic, views, w, h; View view[1]; };
constexpr uint32_t kPackMagic = 0x314d3343u, kRoomMagic = 0x31523343u; // C3M1, C3R1

/** Pronto para somar inteiros: bordas em 16.16, z em 16.14, cores em 8.16. As
 *  contas podem dar a volta em 32 bits, so o valor final precisa caber. */
struct Tri {
    int16_t y0, y1, y2, x;        // linhas [y0,y1) e [y1,y2); coluna de referencia
    int32_t edge[3], slope[3];    // borda longa, curta de cima, curta de baixo
    int32_t at[4], dx[4], dy[4];  // em (x, y0)
    uint32_t kind;
};
enum { Solid = 0, Shade = 1 };

struct Object {
    int mesh, clip, oldClip, parent, bone, flags;
    Vec pos;
    int yaw, pitch, roll;
    float scale, time, speed, oldTime, blend, blendLength, shadow;
    int tint;
};
struct Light { Vec pos; float r, g, b; };
/** Pixel = profundidade << 16 | cor, numa linha de cache so. O passo foge de
 *  potencias de dois para as linhas nao disputarem os mesmos conjuntos. */
struct Work { uint32_t px[kStrip][kMaxW + 16]; };
/** Meia linha de cache. deep = distancia da camera. Atras do plano proximo,
 *  x e y guardam a posicao na camera em vez da tela. r < 0: ainda sem luz. */
struct alignas(32) Projected { float x, y, z, deep, r, g, b, fog; };

/** Saida de um nucleo na fase de geometria. Cada um enche a sua. */
struct Batch {
    Projected point[kVerts];
    Tri tri[kTris / 2];
    uint32_t rows[kTris / 2];     // primeira linha << 16 | fim, para distribuir
    uint64_t dirty[kStrips];
    uint32_t first[kStrips], refs;
    int count, visible, dropped;
};

struct State {
    Work work[2];
    Batch batch[2];
    uint32_t first[kStrips+1];
    uint16_t ref[kRefs];
    uint64_t dirty[kStrips], shown[2][kStrips];
    Mat joint[kObjects][kBones];
    Object object[kObjects];
    Light light[kLights];
    uint16_t lut[256];
#ifdef C3D_DITHER_SKY
    uint16_t sky[kMaxH][4];
#else
    uint16_t sky[kMaxH];
#endif
    float gamma[256];             // raiz de 0..1
    const Pack* pack;
    const Room* room;
    const View* view;
    Vec eye, right, up, fwd, target, ambient, fog;
    float focal, zoom, fogFar;
    uint32_t skyTop, skyBottom, skyDone[4];
    int fade, fadeDone, slot, valid, visible, dropped, tiles, bias;
    CelerScreen* screen;
    uint32_t ticks[4];
    float solid[kSolids][4];      // x0, y0, x1, y1
    int solids;
    int w, h, cropY, only, shownCount;
    uint8_t order[kObjects];
    uint8_t index[kBgW * kBgH];
    uint16_t depth[kBgW * kBgH];
};
constexpr uint32_t kStateAt = 128;
constexpr uint32_t kArena = (kStateAt + sizeof(State) + 63) & ~63u;
static State& state(void* scratch) { return *reinterpret_cast<State*>(static_cast<uint8_t*>(scratch) + kStateAt); }

static uint16_t pack565(int r, int g, int b) { return uint16_t((r >> 3) << 11 | (g >> 2) << 5 | b >> 3); }
static uint16_t swap(uint16_t v) { return uint16_t(v << 8 | v >> 8); }

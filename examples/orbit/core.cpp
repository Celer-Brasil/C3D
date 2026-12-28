// Camera livre: o Orbit nao precisa reservar 800 x 600 de fundo e profundidade.
#define C3D_BG_WIDTH 16
#define C3D_BG_HEIGHT 8
#define C3D_STRIP_HEIGHT 4
#define C3D_MAX_VERTICES 256
#define C3D_MAX_TRIANGLES 2048
#define C3D_PIXEL_SCALE
#define C3D_LOD
#define C3D_DITHER_SKY
#define C3D_SHADERS
#define C3D_WATER_PERSPECTIVE
// Os raios de sombra delimitam a espuma. O piso fica submerso.
#define C3D_NO_FLOOR_SHADOWS
#define C3D_WATER_RANGE 2.15f
#define C3D_REFLECTIONS
#define C3D_SKY_HORIZON
#define C3D_TEXTURE_TRIS 256
#define C3D_MIPMAPS
#include "../../engine.cpp"
static_assert(c3d::kArena <= 448 * 1024, "Reserve 64 KiB para os modelos do Orbit");

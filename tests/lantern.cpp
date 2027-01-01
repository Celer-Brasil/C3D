// Dense grid light over a baked view: map, cone, furniture shadow, flash and damage.
#define C3D_LANTERN
#define C3D_BG_WIDTH 704
#define C3D_BG_HEIGHT 528
#include "../engine.cpp"
#include <cstdio>
#include <memory>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "line %d: %s\n", __LINE__, #x); return 1; } } while (0)

// Os degraus pequenos esperam a vez da banda. Um ciclo de bandas esvazia a fila.
static void settle(State& s) {
    for (int i = 0; i < C3D_LANTERN_WAIT+1; ++i) prepareLantern(s,nullptr,22);
}

int main() {
    auto owner = std::make_unique<State>();
    State& s = *owner;
    
    Room room{};
    room.w = 704; room.h = 528;
    s.room = &room; s.view = room.view; 
    s.w = 704; s.h = 528; s.fade = 256; s.focal = 1;
    // Camera a 6 m do chao, apontada para baixo. O piso cobre a imagem inteira.
    s.eye = {0,0,6}; s.right = {1,0,0}; s.up = {0,1,0}; s.fwd = {0,0,-1};
    for (auto& z : s.depth) z = uint16_t(toInt(kDepth/6));
    resetLantern(s);
    Lantern& t = s.lantern;
    s.object[0].mesh = 0; s.object[0].scale = 1;
    s.joint[0][0].x = {1,0,0}; s.joint[0][0].o = {-1.5f,0,1.5f};
    CHECK(setLantern(s,0,0));
    CHECK(!setLantern(s,0,kObjects));
    CHECK(!setLantern(s,1,255 | 80<<8 | 40<<16 | 100<<24));   // cone interno maior
    CHECK(setLantern(s,1,int(255u | 30u<<8 | 77u<<16 | 110u<<24)));
    CHECK(setLantern(s,2,(-60 & 255) << 16));
    CHECK(!setLantern(s,4,256));
    CHECK(setLantern(s,5,217 | 159<<8));
    t.fresh = true;
    settle(s);
    CHECK(!t.fresh && !t.stale);
    const auto level = [&](float x, float y) {
        const float px = 352 + x/6*704, py = 264 - y/6*704;
        return int(t.level[toInt(py/8)*t.across + toInt(px/8)]);
    };
    const int ahead = level(1.7f,0), behind = level(-2.7f,0);
    CHECK(ahead > behind + 60);                              // o facho aponta para +X
    CHECK(level(1.7f,0.2f)-level(1.7f,-0.2f) <= 16 && level(1.7f,-0.2f)-level(1.7f,0.2f) <= 16);
    CHECK(s.light[kLights-1].kind == SpotLight);
    // Todos os niveis andam de oito em oito, condicao do caminho plano.
    for (int i = 0; i < t.across*t.down; ++i) CHECK(!(t.level[i] & 7));

    // Cada buffer pede o dano uma vez e depois descansa.
    const int strips = 528/kStrip;
    const auto damaged = [&](int slot) {
        s.slot = slot; lanternDamage(s,strips);
        int n = 0;
        for (int j = 0; j < strips; ++j) n += __builtin_popcountll(t.touched[j]);
        return n;
    };
    CHECK(damaged(0) > 0 && damaged(1) > 0 && !damaged(0) && !damaged(1));
    settle(s);
    CHECK(!damaged(0) && !damaged(1));

    // Com o tempo parado, repetir o quadro nao muda a grade nem pede blocos.
    s.joint[0][0].o.x += 0.05f;
    prepareLantern(s,nullptr,22);
    damaged(0); damaged(1);
    prepareLantern(s,nullptr,0);
    CHECK(!damaged(0) && !damaged(1));
    s.joint[0][0].o.x -= 0.05f;
    settle(s);
    damaged(0); damaged(1);

    // Um movel de 1,4 m entre a lente e o piso apaga o ponto antes iluminado.
    s.solids = 1;
    const float box[4] = {0,-1,0.4f,1};
    for (int k = 0; k < 4; ++k) s.solid[0][k] = box[k];
    t.height[0] = 1.4f; t.stale = true;
    settle(s);
    CHECK(level(1.7f,0) + 60 < ahead);
    CHECK(damaged(0) > 0 && damaged(1) > 0);

    // O clarao alcanca tambem o que esta atras do facho.
    setLantern(s,4,255);
    settle(s);
    CHECK(level(-2.7f,0) > behind + 30);
    setLantern(s,4,0);
    settle(s);
    CHECK(level(-2.7f,0) == behind);
    setLantern(s,5,-1);
    CHECK(!t.on);
    std::puts("OK: lanterna, sombra, clarao e dano nos dois buffers");
}

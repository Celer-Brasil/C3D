#include "host.h"

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "Line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main(int argc, char** argv) {
    Host h(160,120);
    CHECK(argc == 2 && h.file(argv[1],kArena) && h.set(SetPack,kArena) == 3);
    CHECK(h.set(SetMesh,0) && h.set(SetAmbient,0));
    CHECK(!h.set(SetMipmaps,1) && !core_get(h.memory.data(),20,0));
    CHECK(!h.set(SetShader,1) && !core_get(h.memory.data(),12,0));
    State& s = state(h.memory.data());
    auto& o = s.object[0];
    // Normal para +Z. Mover a junta nao altera o sol.
    auto red = [&](int x) {
        Lighting light;
        Lighting::Local local;
        Shading p{};
        light.init(s,o);
        pose(s,0);
        light.prepare(local,s.joint[0][0],o);
        light.shine(s,local,{int16_t(x),0,0,0,0,127,0,{}},1,p);
        return p.r;
    };
    CHECK(!h.set(SetLightKind,DirectionalLight));
    CHECK(h.set(SetLightColor,0xff0000) && h.set(SetDirectionZ,-2000000));
    CHECK(h.set(SetLightKind,DirectionalLight));
    CHECK(red(0) > 254 && h.set(SetZ,500) && red(2048) > 254);
    CHECK(h.set(SetRoll,32768) && red(0) == 0);
    CHECK(h.set(SetRoll,0) && h.set(SetZ,0));
    CHECK(h.set(SetLightZ,1000) && h.set(SetConeInner,960000) && h.set(SetConeOuter,800000));
    CHECK(h.set(SetLightKind,SpotLight));
    const float center = red(0), edge = red(1024);
    CHECK(center > 240 && edge > 0 && edge < center && red(2048) == 0);
    CHECK(h.set(SetLightKind,PointLight) && red(1024) > edge && red(2048) > 0);
    CHECK(!h.set(SetLightKind,SpotLight,kLights));

    CHECK(h.set(SetClip,0) && h.set(SetPlayback,PingPong));
    CHECK(!h.set(SetTime,-1) && !h.set(SetSpeed,-1) && !h.set(SetPlayback,4));
    const Mesh& m = s.pack->mesh[0];
    Pose a{}, b{};
    // 30 amostras. Na volta o instante 30.5 equivale a 27.5.
    sample(s.pack,m,0,30.5f/15,PingPong,a);
    sample(s.pack,m,0,27.5f/15,Once,b);
    CHECK(size(float(a.turn[1][2]-b.turn[1][2])) <= 1);
    sample(s.pack,m,0,2,Once,a);
    sample(s.pack,m,0,2,Repeat,b);
    CHECK(a.turn[1][2] != 0 && b.turn[1][2] == 0);
    CHECK(h.set(SetTime,2000) && h.set(SetSpeed,0) && h.draw(100));
    CHECK(core_get(h.memory.data(),9,0) == 2000);
    CHECK(h.set(SetClip,100 << 8) && o.oldMode == PingPong && o.mode == AsPacked);
    CHECK(h.set(SetSpeed,500) && h.draw(50) && core_get(h.memory.data(),9,0) == 25);
    CHECK(!h.set(SetClip,1) && o.clip == 0);
    // A camera pode mudar de tamanho sem trocar as cores do ceu.
    CHECK(h.set(SetSkyTop,0xff0000) && h.set(SetSkyBottom,0x0000ff));
    CHECK(h.draw(0) && s.valid==1 && s.sky[0]==0xf800);
    const auto last = s.sky[119];
    CHECK(h.draw(0) && s.valid==2 && s.sky[119]==last);
    h.h = 80;
    CHECK(h.draw(0) && s.valid==1 && s.sky[79]!=s.sky[60]);
    CHECK(h.set(SetFade,0) && h.draw(0) && s.valid==1 && s.sky[0]==0);
    CHECK(h.set(SetFade,256) && h.draw(0) && s.sky[0]==0xf800);
    CHECK(h.set(SetSkyTop,0x00ff00) && h.draw(0) && s.sky[0]==0x07e0);
    return 0;
}

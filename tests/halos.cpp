// Fixed camera, cropped viewport, high mask bits and foreground depth.
#define C3D_HALOS
#define C3D_BG_WIDTH 704
#define C3D_BG_HEIGHT 528
#include "../engine.cpp"
#include <cstdio>

#define CHECK(x) do { if (!(x)) { std::fprintf(stderr, "line %d: %s\n", __LINE__, #x); return 1; } } while (0)

int main() {
    static State s{};
    Room room{};
    room.h = 528;
    s.view = room.view;
    s.room = &room;
    s.w = 704;
    s.h = 402;
    s.cropY = 126;
    s.fade = 256;
    s.visibleMask = 1;
    s.up = {0,0,1};
    s.right = {1,0,0};
    s.fwd = {0,1,0};
    s.zoom = 400;
    s.joint[0][0].o = {3,4,0};
    s.emitter[0] = {0xff0000,17,1.0f};
    prepareHalos(s);
    CHECK(s.haloCount==1);
    const auto &h = s.halos[0];
    CHECK(h.x==652 && h.y==38 && h.r==17);
    CHECK(s.batch[0].dirty[4] == (7ull<<39));
    auto &w=s.work[0];
    w.px[6][653]=0xffff0123u;
    paintHalos(s,w,32,40);
    CHECK(w.px[6][652]==0xf800);
    CHECK(w.px[6][653]==0xffff0123u);
    CHECK(!w.px[6][634]);
    s.visibleMask = 0;
    prepareHalos(s);
    CHECK(!s.haloCount);
    s.visibleMask = 1;
    s.joint[0][0].o.y = -4;
    prepareHalos(s);
    CHECK(!s.haloCount);
    s.joint[0][0].o = {3.55f,4,0};
    prepareHalos(s);
    CHECK(s.haloCount==1);
    paintHalos(s,w,32,40);
    CHECK(w.px[6][703]);
    s.view=nullptr;
    prepareHalos(s);
    CHECK(!s.haloCount);
}

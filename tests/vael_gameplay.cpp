#include <cassert>
#define C3D_PREVIEW
#include "../platforms/godot/core.cpp"

int main(int argc, char** argv) {
    Host host(1024,600);
    void* mem = host.memory.data();
    auto& s = state(mem);
    assert(argc == 2 && host.file(argv[1],kFileAt));
    assert(host.set(SetPack,kFileAt));
    assert(core_step(mem,0,0));
    auto& v = s.scripts.level0;
    const auto lens = s.focal;
    constexpr int tap=65536, pad=131072, down=32767<<16;
    assert(!v.page && !v.bubble0 && !v.pad);
    assert(core_step(mem,34,0));
    assert(v.bubble0 && v.age0==90 && v.quiet0>0);
    int quiet=v.quiet0;
    assert(core_step(mem,33,0));
    assert(v.age0==89 && v.quiet0==quiet-1);
    assert(core_step(mem,33+tap+pad,0));
    assert(v.page==1 && v.pad && !v.choice && v.speaker==1);
    assert(v.said==1 && v.n1v0==1 && v.lastEvent==1);
    for (int i=0;i<18;++i) assert(core_step(mem,34+pad,down));
    assert(v.choice==1 && v.focus==1 && s.focal>lens);
    // Both buffers must be repainted on a scale change. Once stable, the
    // world stays intact until the next menu input invalidates its rectangle.
    CelerScreen screen{nullptr,host.w,host.w,host.h,2,CELER_SCREEN_SWAP|CELER_SCREEN_RETAINED,nullptr,nullptr};
    int frame=0;
    const auto paint=[&]() {
        screen.px = host.buffer[frame++ & 1].data();
        assert(core_frame(mem,33,&screen));
    };
    for (int scale: {2,4,6,2}) {
        screen.arg=scale;
        paint(); assert(s.tiles);
        paint(); assert(s.tiles);
        paint(); assert(!s.tiles);
        paint(); assert(!s.tiles);
        assert(host.buffer[0]==host.buffer[1]);
    }
    assert(core_step(mem,34+pad+tap,0));
    assert(v.page==3 && !v.choice && v.said==2 && v.lastEvent!=1);
    paint(); assert(s.tiles && s.tiles < 64*75);
    paint(); assert(host.buffer[0]==host.buffer[1]);
    assert(core_step(mem,34+tap,0));
    assert(v.page==1 && !v.pad && v.n1v0==2);
    assert(core_step(mem,34+tap+(4<<18),0));
    assert(v.page==5 && v.said==4);
    assert(core_step(mem,34+tap+(7<<18),0));
    assert(!v.page);
    for (int i=0;i<30;++i) assert(core_step(mem,34,0));
    assert(!v.focus && size(s.focal-lens)<.001f);
    for (int i=0;i<60;++i) assert(core_step(mem,34,0));
    assert(!v.bubble0 && v.quiet0>0);
    s.object[1].pos.x+=12;
    assert(core_step(mem,34+tap,0));
    assert(!v.page);
}

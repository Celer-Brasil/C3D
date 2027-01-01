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
    constexpr int tap=65536;
    assert(s.slotVisible(1) && !v.BAG);
    assert(s.object[13].mesh>=0 && s.object[13].mesh==s.object[14].mesh);
    v.BAG=3;
    assert(core_step(mem,34+tap,0));
    assert(s.slotVisible(1) && v.BAG==3 && !v.page);
    v.BAG=0;
    assert(core_step(mem,33+tap,0));
    assert(!s.slotVisible(1) && v.BAG==1 && !v.page);
    assert(core_step(mem,33+tap,0));
    assert(v.page==1 && v.BAG==1 && v.speaker==0);
    for (int i=0;i<27;++i) assert(core_step(mem,i%3==2?34:33,0));
    for (int i: {13,14}) {
        assert(s.pack->mesh[s.object[i].mesh].clips==3);
        assert(s.object[i].time>0 && s.object[i].pos.z!=0 && size(s.object[i].pos.z)<1);
    }
    assert(v.tick30==30 && v.focus==1 && !v.carry);
    assert(!v.shake && !v.puppet0.life && s.object[0].clip==1);
    pose(s,0);
    const auto talking=s.joint[0][6].x;
    assert(core_step(mem,34+tap+(7<<18),0));
    for (int i=0;i<20;++i) assert(core_step(mem,34,0));
    s.object[0].pos.x+=10;
    assert(core_step(mem,34+tap,0));
    assert(v.shake==8 && !v.puppet0.life && v.puppet0.queued>0);
    assert(s.object[0].clip==0 && !s.object[0].pitch);
    assert(core_step(mem,34,0));
    assert(v.puppet0.life && v.puppet0.angle[6]!=0);
    // Compare with the source clip at the exact same instant. The legs and
    // pelvis must not move in a partial hit. No modification to the atlas.
    pose(s,0);
    Mat upper=s.joint[0][6], foot=s.joint[0][7];
    const int life=v.puppet0.life;
    v.puppet0.life=0;
    pose(s,0);
    assert(dot(upper.x,s.joint[0][6].x)<.99999f);
    assert(dot(talking,s.joint[0][6].x)<.99999f);
    assert(dot(foot.x,s.joint[0][7].x)>.9999f);
    assert(foot.o.z==s.joint[0][7].o.z);
    v.puppet0.life=life;
    for (int i=0;i<65;++i) assert(core_step(mem,34,0));
    assert(!v.shake && !v.puppet0.life && !v.puppet0.angle[6]);
}

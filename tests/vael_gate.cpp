#define C3D_APP_HARNESS
#include "../platforms/godot/addon_host.cpp"

int main() {
    HostApp host;
    unsigned t=0;
    auto& s=state(addon::arena);
    auto& v=s.scripts.level0;
    auto& p=s.object[HERO].pos;
    auto& gate=v.GATE;
    auto tick=[&](bool tap=false,bool forward=false) {
        assert(!host.step((t*1000+29)/30,-1,-1,0,0,tap,forward));
        assert(v.tick30==t && !s.dropped);
        ++t;
    };
    auto swing=[&](int count) {
        for (int i=0;i<count;++i) {
            tick(!i);
            float expected;
            assert(std::scanf("%f",&expected)==1);
            assert(size(gate.angle-expected)<.11f);
        }
    };
    tick();
    assert(gate.angle==42 && v.nearestGate==LEAF && s.solids==WALLS+8);
    const auto spawn=p;
    swing(7);
    swing(17); // reverse mid-swing
    assert(!gate.open && gate.angle==0);
    for (int i=0;i<28;++i) tick(false,true);
    assert(p.x>-.45f && p.x<-.4f);
    swing(17);
    assert(gate.open && gate.angle==102);
    for (int i=0;i<38;++i) tick(false,true);
    assert(p.x>2.5f && spawn.z-p.z>1.4f);
    for (int i=0;i<120;++i) tick(false,true);
    assert(p.x<=14.001f && p.x>=13.99f && v.nearestGate<0);
    std::fprintf(stderr,"APP1: 41 angles, reversal, collision, crossing, slope and map edge OK\n");
}

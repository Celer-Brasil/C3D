#include <cassert>
#include <cmath>
#include <cstdio>
#define C3D_PREVIEW
#include "../platforms/godot/core.cpp"

int main(int argc, char** argv) {
    Host host(1024,600);
    void* mem=host.memory.data();
    assert(argc==3 && host.file(argv[1],kFileAt) && host.set(SetPack,kFileAt));
    assert(core_step(mem,0,0));
    auto& level=state(mem).scripts.level0;
    auto* ref=std::fopen(argv[2],"rb");
    assert(ref);
    float error=0;
    for (int tick=1;tick<=90;++tick) {
        assert(core_step(mem,tick%3==1?34:33,0));
        assert(level.tick30==unsigned(tick));
        for (auto cell : level.RIVER_GRID) {
            float q[3];
            assert(std::fread(q,sizeof(float),3,ref)==3);
            assert(cell.x>0 && std::isfinite(cell.x+cell.y+cell.z));
            error=std::max(error,std::abs(q[0]-cell.x));
            error=std::max(error,std::abs(q[1]-cell.y/cell.x));
            error=std::max(error,std::abs(q[2]-cell.z/cell.x));
        }
    }
    assert(std::fgetc(ref)==EOF);
    std::fclose(ref);
    std::printf("VaelGo river: 90 ticks, 81 cells, max error %g\n",error);
    assert(error<.00003f);
}

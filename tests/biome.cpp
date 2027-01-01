#include <cassert>
#include <cstdio>
#include <cmath>
#define C3D_PREVIEW
#include "../platforms/godot/core.cpp"

int main(int argc, char** argv) {
    Host host(1024,600);
    void* mem = host.memory.data();
    auto& s = state(mem);
    assert(argc == 3 && host.file(argv[1],kFileAt));
    assert(host.set(SetPack,kFileAt));
    assert(core_step(mem,0,0));
    auto& vars = s.scripts.level0;
    unsigned count;
    auto* grass = biome::vertices(s,s.object[GRASS_SLOT],count);
    assert(count && count <= 384 && count%3 == 0);
    auto* water = biome::vertices(s,s.object[WATER_SLOT],count);
    assert(count == 81);
    auto* reference = std::fopen(argv[2],"rb");
    assert(reference);
#define GRID_ID_(i) grid##i
#define GRID_ID(i) GRID_ID_(i)
    auto& cells = vars.GRID_ID(WATER_SLOT);
    float error=0;
    auto compare = [&]() {
        float total=0;
        for (auto cell : cells) {
            float expected[3];
            assert(std::fread(expected,sizeof(float),3,reference)==3);
            assert(cell.x>0 && std::isfinite(cell.x+cell.y+cell.z));
            total+=cell.x;
            error=std::max(error,std::abs(expected[0]-cell.x));
            error=std::max(error,std::abs(expected[1]-cell.y/cell.x));
            error=std::max(error,std::abs(expected[2]-cell.z/cell.x));
        }
        assert(std::abs(total-(.32f*36+.18f*45))<.0002f);
        assert(error<.00002f);
    };
    const auto x = s.object[FAUNA_SLOT].pos.x;
    const auto tip = grass[2];
    const auto depth = water[0].z;
    assert(core_step(mem,65536+33,0));
    assert(vars.tick30 == 0 && water[0].z == depth);
    assert(core_step(mem,1,0));
    assert(vars.tick30 == 1 && s.object[PUPPET_SLOT].pitch);
    compare();
    assert(water[0].z != depth);
    for (int i=0;i<81;i++) assert(water[i].z==int(2048*(cells[i].x+.013f*(i%9))) ||
        std::abs(water[i].z-2048*(cells[i].x+.013f*(i%9)))<1.01f);
    assert(tip.x != grass[2].x || tip.y != grass[2].y);
    // Agent 2 first evaluates utility at tick 2. No synthetic drift.
    assert(x == s.object[FAUNA_SLOT].pos.x && vars.animals[1].act==-1);
    for (int i=0; i<48; ++i) {
        unsigned before=vars.tick30;
        assert(core_step(mem,20,0));
        if (vars.tick30!=before) compare();
    }
    assert(core_step(mem,6,0));
    compare();
    assert(vars.tick30 == 30 && !vars.carry);
    assert(x != s.object[FAUNA_SLOT].pos.x && vars.animals[1].act>=0);
    assert(vars.animals[1].fear>0 && vars.animals[1].act==0 && vars.animals[1].index==1);
    assert(vars.animals[1].hunger<100 && vars.animals[1].hunger>90);
    for (int i=0; i<300; ++i) {
        assert(core_step(mem,i%3 == 0 ? 34 : 33,0));
        compare();
    }
    assert(std::fgetc(reference)==EOF);
    std::fclose(reference);
    std::printf("330 ticks, 81 cells, max error %g\n",error);
    assert(vars.tick30 == 330 && !vars.carry);
#ifdef C3D_PROFILE_TICKS
    assert(core_step(mem,-3,0)==330 && vars.tick30==330 && !vars.carry);
#endif
    assert(!s.object[PUPPET_SLOT].pitch);
    assert(core_step(mem,500,0));
    assert(vars.tick30 == 333);
}

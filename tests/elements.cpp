#include <cassert>
#include <cmath>
#include <cstdio>
#include <algorithm>
#define C3D_PREVIEW
#include "../platforms/godot/core.cpp"

int main(int argc,char** argv) {
    Host host(1024,600);
    void* mem=host.memory.data();
    assert(argc==4 && host.file(argv[1],kFileAt) && host.set(SetPack,kFileAt));
    auto* ref=std::fopen(argv[2],"rb");
    assert(ref);
    auto& s=state(mem);
    auto& vars=s.scripts.level0;
    auto& c=vars.climate;
    const bool snow=!std::strcmp(argv[3],"Snow"), storm=!std::strcmp(argv[3],"Thunderstorm");
    float peak[5]={},maxKey[5]={};
    assert(core_step(mem,0,0));
    const int steps=snow?30:1440;
    int wet=0; unsigned key=~0u;
    for (int i=0;i<steps;++i) {
        float r[20];
        assert(std::fread(r,sizeof(r),1,ref)==1);
        auto check=[&](int metric,float diff) {
            assert(std::isfinite(diff));
            peak[metric]=std::max(peak[metric],std::abs(diff));
            if (c.key!=key) maxKey[metric]=std::max(maxKey[metric],std::abs(diff));
        };
        check(0,c.hour-r[0]);
        check(1,c.x-r[1]); check(1,c.z-r[2]);
        check(2,c.rain/96.f-r[3]); check(2,c.snow/96.f-r[4]);
        for (int k=0;k<2;++k) {
            const auto& lamp=s.light[k];
            assert(lamp.kind==DirectionalLight);
            int j=5+6*k;
            check(3,lamp.direction.x-r[j]); check(3,lamp.direction.y-r[j+1]); check(3,lamp.direction.z-r[j+2]);
            check(4,lamp.r-r[j+3]); check(4,lamp.g-r[j+4]); check(4,lamp.b-r[j+5]);
        }
        check(4,s.ambient.x-r[17]); check(4,s.ambient.y-r[18]); check(4,s.ambient.z-r[19]);
        key=c.key;
        if (c.snow || c.rain) ++wet;
        if (storm) assert(c.storm && c.rain==96 && !c.snow);
        if (snow) assert(!c.storm && c.snow==36 && !c.rain);
        if (i && !snow) assert(vars.ecology.hour==c.hour);
        if (i==0 || i==360 || i==660 || i==960) {
            auto path=std::string(argv[3])+std::to_string(i)+".ppm";
            assert(host.draw(0) && host.save(path.c_str()));
        }
        assert(core_step(mem,i%3==0?34:33,0));
        assert(vars.tick30==unsigned(i+1));
    }
    assert(std::fgetc(ref)==EOF);
    std::fclose(ref);
    assert(c.hour==8 && c.time==0 && wet>0);
    std::printf("%s: %d frames, %d wet. Max abs errors (clock, wind, rain/snow, direction, radiance)\n",argv[3],steps,wet);
    for (auto errors:{peak,maxKey}) std::printf("%g %g %g %g %g\n",errors[0],errors[1],errors[2],errors[3],errors[4]);
    std::fflush(stdout);
    assert(peak[0]<.00001f && peak[1]<.023f && peak[2]<.017f && peak[3]<.0015f && peak[4]<.025f);
    assert(maxKey[0]<.00001f && maxKey[1]<.002f && maxKey[2]<.006f && maxKey[3]<.00004f && maxKey[4]<.015f);
}

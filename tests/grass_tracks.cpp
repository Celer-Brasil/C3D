#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <vector>
#define C3D_PREVIEW
#include "../platforms/godot/core.cpp"

int main(int argc,char** argv) {
    Host host(1024,600);
    void* mem=host.memory.data();
    auto& s=state(mem);
    assert(argc==3 && host.file(argv[1],kFileAt) && host.set(SetPack,kFileAt));
    assert(core_step(mem,0,0));
    auto* ref=std::fopen(argv[2],"rb");
    unsigned n, count;
    auto* v=biome::vertices(s,s.object[FIELD],count);
    assert(ref && std::fread(&n,4,1,ref)==1 && count==3*n && n>0);
    std::vector<Vertex> rest(v,v+count);
    int pressed=0, recovering=0, worst=0;
    for (int t=0;t<150;++t) {
        for (int slot : {LEFT_FOOT, RIGHT_FOOT}) {
            float p[3];
            assert(std::fread(p,4,3,ref)==3);
            s.object[slot].pos={-p[1],-p[0],0};
            if (p[2]) s.visibleMask |= ObjectMask(1)<<slot;
            else s.visibleMask &= ~(ObjectMask(1)<<slot);
        }
        assert(core_step(mem,t%3 ? 33 : 34,0));
        assert(s.scripts.level0.tick30==unsigned(t+1));
        for (unsigned i=0;i<count;i+=3) {
            float q[3];
            assert(std::fread(q,4,3,ref)==3);
            const int x=(v[i].x+v[i+1].x)/2, y=(v[i].y+v[i+1].y)/2;
            const int h=rest[i+2].z-rest[i].z;
            const auto& top=v[i+2];
            if (q[2]>.01f) { ++pressed; recovering+=t>=102; }
            const int dx=int(-q[1]*.96f*h), dy=int(-q[0]*.96f*h);
            int error=std::max({std::abs(top.x-x-dx),std::abs(top.y-y-dy),
                                std::abs(top.z-rest[i+2].z+int(.91f*h*q[2]))});
            worst=std::max(worst,error);
            if (t==149) assert(top.x==x && top.y==y && top.z==rest[i+2].z);
        }
    }
    std::fclose(ref);
    std::fprintf(stderr,"Grass: %u samples, %d pressed, %d recovering, max tip error %d/2048 m\n",
                 n*150,pressed,recovering,worst);
    assert(pressed>80 && recovering>5 && worst<=2);
}

#include <cassert>
#include <cmath>
#include <cstdio>
#define C3D_PREVIEW
#include "../platforms/godot/core.cpp"

int main(int argc,char** argv) {
    Host host(1024,600);
    void* mem=host.memory.data();
    assert(argc==3 && host.file(argv[1],kFileAt) && host.set(SetPack,kFileAt));
    assert(core_step(mem,0,0));
    auto* trace=std::fopen(argv[2],"rb");
    assert(trace);
    auto& s=state(mem);
    auto& level=s.scripts.level0;
    const int slots[]={WILDLIFE_SLOTS};
    constexpr int count=sizeof(slots)/sizeof(slots[0]);
    static_assert(count==sizeof(level.animals)/sizeof(wild::Animal));
    float rows[count][13],player[2],peak=0,targetError=0;
    int reactions=0,frames=0,errors=0,moving=0,kills=0;
    bool failed[count]={};
    unsigned gaits=0;
    for (int slot:slots) {
        const auto& m=s.pack->mesh[s.object[slot].mesh];
        assert(m.bones>=12 && m.bones<=22 && m.clips==3);
        const auto* base=reinterpret_cast<const uint8_t*>(s.pack);
        const auto* clips=reinterpret_cast<const Clip*>(base+m.clipAt);
        for (int k=0;k<3;++k) {
            Pose first,second;
            assert(clips[k].loop && clips[k].fps>0);
            sample(s.pack,m,k,0,AsPacked,first);
            sample(s.pack,m,k,1.f/clips[k].fps,AsPacked,second);
            bool changed=false;
            for (unsigned j=0;j<m.bones;++j)
                for (int axis=0;axis<3;++axis)
                    changed|=first.turn[j][axis]!=second.turn[j][axis];
            assert(changed);
        }
    }
    while (std::fread(player,sizeof(float),2,trace)==2) {
        assert(std::fread(rows,sizeof(rows),1,trace)==1);
        s.eye.x=-player[1]; s.eye.y=-player[0];
        for (int i=0;i<count;++i) {
            auto& p=s.object[slots[i]].pos;
            p.x=-rows[i][1]; p.y=-rows[i][0];
        }
        assert(core_step(mem,frames%3==0?34:33,0));
        ++frames;
        assert(level.tick30==unsigned(frames));
        for (int i=0;i<count;++i) {
            auto& a=level.animals[i];
            const auto& r=rows[i];
            if (a.hp) {
                const auto& obj=s.object[slots[i]];
                assert(obj.clip>=0 && obj.clip<3 && obj.time>0);
                gaits|=1u<<obj.clip;
                pose(s,slots[i]);
                const auto& m=s.pack->mesh[obj.mesh];
                for (unsigned j=0;j<m.bones;++j) {
                    const auto& joint=s.joint[slots[i]][j];
                    assert(std::isfinite(joint.o.z) && std::abs(dot(joint.x,joint.x)-1)<.01f);
                }
            }
            if (!a.hp && frames==900) ++kills;
            if (a.node) ++reactions;
            if (a.speed>0) ++moving;
            float actual[]={a.hp,a.speed,a.fear,a.hunger,a.thirst,a.fatigue};
            float error=0;
            for (int j=0;j<6;++j) {
                assert(std::isfinite(actual[j]));
                error=std::max(error,std::abs(actual[j]-r[4+j]));
            }
            peak=std::max(peak,error);
            float delta=a.hasTarget?std::hypot(a.target.x-r[11],a.target.y-r[12]):0;
            targetError=std::max(targetError,delta);
            // C3D uses its 16-bit sine approximation for wandering and zigzags.
            if (error>.00025f || a.act!=int(r[2]) || a.node!=int(r[3]) || int(a.hasTarget)!=r[10] || delta>.016f) {
                if (!failed[i]) std::fprintf(stderr,
                    "tick %d actor %d got act=%d/%d hp=%g v=%g fear=%g food=%g water=%g rest=%g target=%d %g,%g\n"
                    "                 ref %g/%g hp=%g v=%g fear=%g food=%g water=%g rest=%g target=%g %g,%g\n",
                    frames,i,a.act,a.node,a.hp,a.speed,a.fear,a.hunger,a.thirst,a.fatigue,a.hasTarget,a.target.x,a.target.y,
                    r[2],r[3],r[4],r[5],r[6],r[7],r[8],r[9],r[10],r[11],r[12]);
                failed[i]=true;
                ++errors;
            }
        }
    }
    std::fclose(trace);
    std::printf("Fauna: %d observations, %d errors, %d reactions, %d moving, %d killed, max error %g, target %g m, %zu bytes/agent\n",
                frames*count,errors,reactions,moving,kills,peak,targetError,sizeof(wild::Animal));
    assert(frames==900 && count==12 && gaits==7 && reactions && moving && kills);
    return errors?1:0;
}

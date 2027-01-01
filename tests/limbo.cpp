#include <cassert>
#include <fstream>
#define C3D_PREVIEW
#include "../platforms/godot/core.cpp"

int main(int argc, char** argv) {
    Host host(1024,600);
    void* mem=host.memory.data();
    auto& s=state(mem);
    assert(argc==3 && host.file(argv[1],kFileAt));
    assert(host.set(SetPack,kFileAt));
    assert(core_step(mem,0,0));
    auto& v=s.scripts.level0;
    auto initial=v;
    assert(s.object[HERO].clip==0);
    assert(core_step(mem,34,32767));
    assert(s.object[HERO].clip==1 && s.object[HERO].time>0);
    const float cursor=s.object[HERO].time;
    assert(core_step(mem,2,0) && s.object[HERO].time==cursor);
    assert(core_step(mem,(2<<21)+33,0) && s.object[HERO].clip==5);
    // Exercise both history buffers through all S31 render scales. A second
    // full paint must reconstruct every HUD pixel, including moving warnings.
    CelerScreen screen{nullptr,host.w,host.w,host.h,2,CELER_SCREEN_SWAP|CELER_SCREEN_RETAINED,nullptr,nullptr};
    std::vector<unsigned char> backup(kArena);
    std::vector<uint16_t> pixels(host.w*host.h);
    int frame=0;
    auto paint=[&](int tick) {
        const int scales[]={2,4,6,2};
        screen.arg=scales[(tick/7)%4];
        screen.px=host.buffer[frame++&1].data();
        assert(core_frame(mem,33,&screen));
        assert(!s.dropped);
        std::memcpy(backup.data(),mem,kArena);
        auto full=screen;
        full.px=pixels.data();
        full.flags=2;
        assert(core_frame(mem,0,&full));
        std::memcpy(mem,backup.data(),kArena);
        for (unsigned at=0;at<pixels.size();++at) {
            if (pixels[at]==screen.px[at]) continue;
            fprintf(stderr,"frame %d tick %d scale %d x %u y %u expected %04x actual %04x\n",
                    frame,tick,screen.arg,at%host.w,at/host.w,pixels[at],screen.px[at]);
            abort();
        }
    };
    std::ifstream ref(argv[2]);
    std::string kind;
    int i, trial, tick, stateId, move, count, errors=0, rows=0;
    bool failed=false;
    while(ref>>kind>>i>>trial>>tick>>stateId>>move>>count) {
        ++rows;
        auto& a=v.foe[i];
        if (!tick) {
            failed=false;
            v=initial;
            for (auto& other:v.foe) if (&other!=&a) other.state=vael::Dead;
            a.count=trial==0?2:0;
            a.wait=a.specialWait=0;
            a.riteWait=trial==3?0:4;
            a.home={0,0,trial==1?7.f:1.f};
            a.heading=32768;
            s.object[HERO].pos={};
        }
        a.at=a.home;
        v.hero.hp=100;
        v.hero.gone=false;
        int action=trial==2 && tick==3?65536:0;
        assert(core_step(mem,(tick%3?33:34)+action,0));
        assert(v.tick30==unsigned(tick+1));
        if (!failed && (a.state!=stateId || a.move.id!=move || a.count!=count)) {
            fprintf(stderr,"%s case %d tick %d C3D %d %d %d Godot %d %d %d clock %d wait %d\n",
                    kind.c_str(),trial,tick,a.state,a.move.id,a.count,stateId,move,count,a.clock,a.wait);
            failed=true;
            ++errors;
        }
    }
    assert(rows==int(sizeof(v.foe)/sizeof(v.foe[0]))*4*90);
    // A turn is reserved by a single attacker even if both are in reach.
    // A lethal interruption releases it for the second enemy on this tick.
    if (sizeof(v.foe)/sizeof(v.foe[0])>=2) {
        v=initial;
        s.object[HERO].pos={};
        for (auto& f:v.foe) f.state=vael::Dead;
        for(int index=0;index<2;++index) {
            auto& f=v.foe[index];
            f.state=vael::Chase;
            f.at=f.home={0,0,index?1.f:.6f};
        }
        assert(core_step(mem,34,0));
        paint(0);
        assert(v.hero.turn==0 && v.foe[0].state==vael::Windup && v.foe[1].state==vael::Chase);
        v.foe[0].hp=1;
        assert(core_step(mem,33+65536,0));
        paint(1);
        assert(v.foe[0].state==vael::Dead && v.hero.turn==1 && v.foe[1].state==vael::Windup);
        const auto tick=v.tick30;
        assert(core_step(mem,1<<21,0));
        assert(v.tick30==tick && !v.hero.guard);
        assert(core_step(mem,100,0));
        assert(v.tick30==tick+3 && v.hero.guard>0);
        assert(core_step(mem,(16<<21)+34,0));
        assert(v.hero.heavy);
        assert(core_step(mem,(16<<21)+33,0));
        assert(!v.hero.heavy);
    }
#ifdef WITCH
    // A late guard must interrupt the first spell, apply backlash and
    // release the turn. Without a guard the same cast hurts the player.
    for (int parry : {0,1}) {
        // Start a fresh fight via the actual scene loader. Copying the
        // counters alone would leave damage from the last run in the HUD.
        assert(host.set(SetReset,0));
        assert(host.set(SetPack,kFileAt));
        assert(core_step(mem,0,0));
        for (auto& other:v.foe) other.state=vael::Dead;
        auto& boss=v.foe[WITCH];
        boss.state=vael::Chase;
        boss.at=boss.home={-3.1f,0,-1.4f};
        boss.riteWait=0;
        s.object[HERO].pos={};
        const auto hp=boss.hp;
        assert(core_step(mem,34,0));
        assert(boss.state==vael::Ritual && boss.danger[0].contains(v.hero.at));
        assert(s.object[CASTER].clip==4);
        for(int j=0;j<90 && boss.state==vael::Ritual;++j) {
            const int guard=parry && boss.duration==3?1<<21:0;
            assert(core_step(mem,(j%3==2?34:33)+guard,0));
            if (guard) assert(s.object[HERO].clip==4);
            paint(j);
        }
        assert(v.hero.turn==-1);
        assert(core_step(mem,34,0));
        if (parry) {
            assert(!v.HERO_BODY.life && !v.HERO_BODY.queued);
            assert(boss.state==vael::Stagger && boss.hp<hp && v.hero.hp==100);
        } else {
            assert(v.HERO_BODY.life && s.object[HERO].clip==3);
            assert(boss.state==vael::Recover && boss.hp==hp && v.hero.hp<100);
        }
    }
#endif
    printf("%d decisions, %d divergent traces\n",rows,errors);
    return errors!=0;
}

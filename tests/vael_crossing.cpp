#include <cassert>
#include <cstdio>
#define C3D_APP_HARNESS
#include "../platforms/godot/addon_host.cpp"

int main() {
    HostApp host;
    assert(host.step(0)==0);
    assert(host.api.requestInput==CELER_APP_INPUT_V1);
    auto& s=state(addon::arena);
    auto& v=s.scripts.level0;
    auto& hero=s.object[HERO];
    auto& foe=v.foe[0];
    const auto start=hero.pos, anchor=v.tracking;
    const float hp=foe.hp;
    int frame=0,pressed=0;
    while (true) {
        unsigned elapsed=((frame+1)*1000u+29)/30;
        int rc=host.row(elapsed);
        if (rc<0) break;
        assert(rc==0 && host.video.videoFlags&CELER_APP_VIDEO_SWAP);
        assert(s.dropped==0);
        assert(v.tick30==elapsed*30/1000);
        for (const auto& cell:v.MARKS) pressed+=cell.z>0;
        assert(v.tick30==unsigned(frame+1));
        // Replay APP1 through touch and INP1. Releasing guard must
        // neither collect the potion nor start a conversation.
        if (frame==11) assert(v.hero.guard>0 && !v.page && !v.BAG);
        if (frame==13) assert(v.BAG==1 && !v.page);
        if (frame==15) assert(v.page==1 && v.speaker==0);
        if (frame==36) assert(v.page==1 && v.focus==1 && foe.hp==hp);
        if (frame==38) assert(v.page==2);
        if (frame==39) assert(!v.page && v.hero.guard<.1f && !v.hero.held);
        if (frame==46) assert(hero.pos.y>start.y+.5f && v.tracking.y==anchor.y);
        if (frame==60) assert(v.tracking.y>anchor.y+1.f);
        const auto diff=hero.pos+v.offset-v.tracking;
        assert(size(diff.x)<=1.201f && size(diff.y)<=1.201f);
        if (frame==60) assert(foe.hp<hp && hero.pos.y>start.y+2 && !v.focus);
        ++frame;
    }
    assert(frame>200 && pressed>0 && foe.hp<=0 && v.hero.hp>0 && v.BAG==1);
    std::fprintf(stderr,"Travessia: %d frames, %u ticks, %d samples under pressure\n",
                 frame,v.tick30,pressed);
}

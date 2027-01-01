// APP1 entry for compiled C3D scene programs. Only owned data survives a tick.
#define C3D_APP1
#include "celer_app.h"
#include "core.cpp"
#include "../celeros/app_frame.h"
#include "../../core/lz4.inc"
#ifdef C3D_VAEL
#include "vael/runtime.h"
#endif

namespace addon {
struct Level {
    float x,y,z,yaw,pitch,distance,far;
    bool control,tap,combat,dialogue;
    unsigned sound;
    bool pad,icons;
    uint8_t keys[256];
};
struct Sound { const int16_t* pcm; int count; };
#include "addon_config.inc"
#ifndef C3D_FLORA_RAM
#define C3D_FLORA_RAM 0u
#endif
alignas(State) static uint8_t arena[kArena + modelBytes + C3D_FLORA_RAM];

struct Controller {
    int x,y,previousX,previousY;
    unsigned since,button,actions,axes;
    bool down,dragged,orbitChanged;
    float yaw,pitch,distance,span;
    unsigned firstId, secondId, count;

    void reset(const Level& l) {
        *this={};
        yaw=l.yaw; pitch=l.pitch; distance=l.distance;
    }
    void accept(const Level& l, unsigned choice=0) {
        if (l.tap) actions |= 65536u | choice<<18;
    }
#if defined(APP_INPUT) && defined(CELER_APP_INPUT_V1)
    unsigned held[8], padHeld;
    bool usingPad;

    void bus(CelerAppFrame& f, const Level& l) {
        auto* api=reinterpret_cast<CelerAppFrameInput*>(&f);
        if (f.bytes<sizeof(*api) || api->inputAbi!=CELER_APP_INPUT_V1) return;
        api->requestInput=CELER_APP_INPUT_V1;
        for (unsigned i=0;i<api->keyCount && i<16;++i) {
            unsigned key=api->keys[i].usage, bit=1u<<(key&31);
            auto& word=held[key>>5];
            if (api->keys[i].down) {
                usingPad=false;
                if (!(word&bit)) {
                    if (l.keys[key]&16) accept(l);
                    if (l.dialogue && key==41) accept(l,7);
                }
                word|=bit;
            } else word&=~bit;
        }
        int x=0,y=0;
        unsigned combat=0;
        for (unsigned i=0;i<8;++i) {
            for (unsigned mask=held[i];mask;mask&=mask-1) {
                unsigned k=32*i+__builtin_ctz(mask), action=l.keys[k];
                x+=int((action>>1)&1)-int(action&1);
                y+=int((action>>3)&1)-int((action>>2)&1);
                combat|=k==9?1:k==20?2:k==21?4:k==6?8:k==10?16:0;
            }
        }
        const auto& p=api->pad;
        if (l.pad && p.seq) {
            int dx=((p.dpad&2) || p.lx>32)-((p.dpad&8) || p.lx<-32);
            int dy=((p.dpad&4) || p.ly>32)-((p.dpad&1) || p.ly<-32);
            if (dx || dy || p.buttons) usingPad=true;
            x+=dx; y+=dy;
            if (p.buttons & ~padHeld & 1) accept(l);
            if (l.dialogue && (p.buttons & ~padHeld & 2)) accept(l,7);
            padHeld=p.buttons;
            combat|=(p.buttons>>1)&31;
        }
        if (l.combat) actions|=combat<<21;
        if (l.icons && usingPad) actions|=1u<<17;
        if (x || y) {
            float scale=32767.f/root(float(x*x+y*y));
            axes=uint16_t(floorInt(x*scale+.5f)) | uint32_t(floorInt(y*scale+.5f))<<16;
        }
    }
#endif
    bool sample(CelerAppFrame& f, const Level& l) {
        int px=f.touchX, py=f.touchY;
        auto* contacts=reinterpret_cast<CelerAppFrameTouches*>(&f);
        unsigned n=px>=0 && py>=0, id=0;
        axes=0;
        if (!l.control && f.bytes>=sizeof(*contacts) && contacts->touchAbi==CELER_APP_TOUCH_V1) {
            contacts->requestTouches=CELER_APP_TOUCH_V1;
            if (contacts->touchCount) {
                n=contacts->touchCount;
                auto a=contacts->touches[0];
                px=a.x; py=a.y; id=a.id;
                if (n>1) {
                    auto b=contacts->touches[1];
                    float dx=px-int(b.x), dy=py-int(b.y), d=root(dx*dx+dy*dy);
                    if (count==n && id==firstId && b.id==secondId && span>=8 && d>=8 && d!=span) {
                        distance=clamp(distance*span/d,.5f,l.far);
                        orbitChanged=true;
                    }
                    span=d;
                    secondId=b.id;
                }
            }
        }
        if (!n) {
            count=0;
            if (!down) return false;
            down=false;
            if (dragged || f.nowMs-since>300 || (button && !l.dialogue)) return false;
            if (!l.control || !l.tap) return true;
            unsigned choice=0;
            if (l.dialogue) {
                if (button) actions|=1u<<26;
                if (x>=840 && y>=258 && y<302) choice=7;
                else if (x>=60 && x<964 && y>=385 && y<570) choice=1+(y-385)/37;
            }
            accept(l,choice);
            return false;
        }
        bool same=down && count==n && firstId==id;
        if (!down) {
            x=px; y=py; since=f.nowMs; dragged=false; down=true;
            button=l.combat && x>=174 && x<854 && y>=528 && y<584 ? 1u<<((x-174)/136) : 0;
        } else if (!same) dragged=true;
        int dx=px-x,dy=py-y,dd=dx*dx+dy*dy;
        if (dd>64 || n>1) dragged=true;
        if (button) actions|=button<<21;
        else if (l.control && dd>64) {
            float scale=32767.f/max(72.f,root(float(dd)));
            axes=uint16_t(floorInt(dx*scale+.5f)) | uint32_t(floorInt(dy*scale+.5f))<<16;
        } else if (!l.control && dragged && same && n==1) {
            orbitChanged |= px!=previousX || py!=previousY;
            yaw-=(px-previousX)*(180.f/1024);
            pitch=clamp(pitch+(py-previousY)*.2f,-85.f,85.f);
        }
        count=n; firstId=id; previousX=px; previousY=py;
        return false;
    }
    void orbit(const Level& l) {
        if (l.control || !orbitChanged) return;
        orbitChanged=false;
        int a=int(yaw*(65536.f/360)), b=int(pitch*(65536.f/360));
        float r=distance*cosine(b);
        core_set(arena,SetEyeX,floorInt((l.x+r*cosine(a))*1000+.5f));
        core_set(arena,SetEyeY,floorInt((l.y+r*sine(a))*1000+.5f));
        core_set(arena,SetEyeZ,floorInt((l.z+distance*sine(b))*1000+.5f));
    }
};

static Controller input;
static unsigned level, last, deadline, fraction;
static int scale, slow, fast, warmup;
static bool ready;

static void adapt(int us) {
    if (warmup) { --warmup; return; }
    if (!us || maxScale==2) return;
#ifdef C3D_RETAIN_SIX
    const bool kept=scale==6;
#else
    const bool kept=false;
#endif
    slow=us>budgetUs && scale<maxScale ? slow+1 : max(0,slow-2);
    fast=us<(kept ? recoverUs/2 : recoverUs) && scale>2 ? fast+1 : max(0,fast-2);
    if (slow>=4 || fast>=(kept ? 90 : 20)) {
        scale+=slow>=4 ? 2 : -2;
        slow=fast=0;
        warmup=2;
    }
}

static unsigned draw(CelerAppFrame& f, int dt) {
    return drawAppFrame(f, arena, scale, dt, adapt);
}

#ifdef APP_PROFILE
static unsigned tickCount() {
#ifdef C3D_PROFILE_TICKS
    return core_step(arena,-3,0);
#else
    return 0;
#endif
}
static void profile(CelerAppFrame& f, unsigned flags, unsigned dt) {
    static unsigned start,frames,ticks,drops,peak,slowFrames;
    if (!f.log) return;
    if (!frames) {
        start=f.nowMs; ticks=tickCount();
        drops=peak=slowFrames=0;
    } else {
        drops+=state(arena).dropped; peak=max(peak,dt); slowFrames+=dt>34;
    }
    if (++frames<=90) return;
    char msg[160], *out=msg;
    auto field=[&](const char* name, unsigned value) {
        while (*name) *out++=*name++;
        char* p=out;
        do { *out++=char('0'+value%10); value/=10; } while (value);
        for (char* q=out-1;p<q;++p,--q) { char c=*p; *p=*q; *q=c; }
    };
    field("C3D APP1 frames=",frames-1); field(" ms=",f.nowMs-start);
    field(" ticks=",tickCount()-ticks); field(" drops=",drops);
    field(" peak=",peak); field(" slow=",slowFrames); field(" scale=",scale); field(" flags=",flags);
    *out=0; f.log(msg);
    frames=1; start=f.nowMs; ticks=tickCount(); drops=peak=slowFrames=0;
}
#endif

extern "C" uint32_t core_app(CelerAppFrame* frame) {
    if (!frame || frame->abi!=CELER_APP_V1 || frame->bytes<sizeof(*frame) ||
        frame->width!=1024 || frame->height!=600) return 2;
    auto& f=*frame;
    const bool first=!ready;
    if (first) {
        core_set(arena,SetReset,0);
        if constexpr (sizeof(model)==modelBytes) __builtin_memcpy(arena+kArena,model,modelBytes);
        else if (!unpackBlock(model,sizeof(model),arena+kArena,modelBytes)) return 3;
        if (!core_set(arena,SetPack,kArena)) return 4;
        scale=f.micros ? startScale : 2; warmup=2;
#ifdef APP_PRIME
        if (!core_step(arena,-1,scale)) return 5;
#endif
        input.reset(levels[0]);
        deadline=last=f.nowMs; fraction=2;
        ready=true;
    }
    const Level& scene=levels[level];
#ifdef C3D_VAEL
    campaign::sample(f);
#else
    if (input.sample(f,scene)) return 1;
#if defined(APP_INPUT) && defined(CELER_APP_INPUT_V1)
    input.bus(f,scene);
#endif
#endif
    // Empty ticks yield to CelerOS. Keep input edges until a frame is due.
    if (int32_t(f.nowMs-deadline)<0 || (!first && f.nowMs-last<25)) return 0;
    unsigned dt=f.nowMs-last;
    last=f.nowMs;
    // A single stall beyond the three-step simulation horizon restarts
    // pacing. A series of longer frames can recover up to 200 ms, limited
    // to one present per 25 ms so recovery never floods the panel.
    if (dt>100) deadline=f.nowMs;
    else if (f.nowMs-deadline>200) deadline=f.nowMs-200;
    deadline+=33;
    if (++fraction==3) { ++deadline; fraction=0; }
    input.orbit(scene);
#ifdef C3D_VAEL
    if (campaign::prepare(f, input.axes, input.actions, first)) return 1;
#endif
#ifdef C3D_INPUT_TRACE
    C3D_INPUT_TRACE(min(dt,200u)|input.actions,int32_t(input.axes));
#endif
    unsigned result=core_step(arena,min(dt,200u)|input.actions,int32_t(input.axes));
#ifdef C3D_VAEL
    campaign::update(f,state(arena));
#endif
    input.actions=0;
    unsigned next=(result>>1)&127;
    if (!(result&1) || next>=sizeof(levels)/sizeof(*levels)) return 6;
#ifdef APP_SOUNDS
    auto* audio=reinterpret_cast<CelerAppFrameAudio*>(&f);
    if (result>>8 && f.bytes>=sizeof(*audio) && audio->audioAbi==CELER_APP_AUDIO_V1 && audio->pcm) {
        const auto& sound=sounds[scene.sound+(result>>8)-1];
        audio->pcm(audio->audioCtx,sound.pcm,sound.count);
    }
#endif
    if (next!=level) { level=next; input.reset(levels[level]); }
    auto flags=draw(f,min(dt,200u));
    if (!flags) return 7;
#ifdef APP_PROFILE
#ifdef APP_PROFILE_WARMUP
    static unsigned draws;
    if (draws++>=APP_PROFILE_WARMUP)
#endif
    profile(f,flags,dt);
#endif
    return 0;
}
}

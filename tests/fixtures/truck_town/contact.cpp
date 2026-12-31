// Replay the same 95 frames as original.cpp on S31. Stop the camera during
// the landing so the display readback cannot combine different poses.
#define core_app drive
#include "app.cpp"
#undef core_app

extern "C" float rasterMeshClearance(int, const float*, const float*, float*);
extern "C" __attribute__((aligned(4), no_reorder)) uint32_t core_app(CelerAppFrame *frame) {
    using namespace app;
    static int index, elapsed, contacts, air, missing, deep, peak;
    static unsigned hold;
    const unsigned now = frame->nowMs;
    if (hold && now-hold < 24000) {
        frame->left = frame->top = frame->right = frame->bottom = 0;
        return 0;
    }
    hold = 0;
    int k = index++;
    frame->touchX = k==2 ? 208 : -1;
    frame->touchY = k==2 ? 309 : -1;
    frame->deltaMs = !k ? 0 : k<4 ? 17 : 140;
    elapsed += frame->deltaMs;
    frame->nowMs = 1000+elapsed;
    auto status = drive(frame);
    frame->nowMs = now;
    if (status || k<4) return status;
    int i = k-4, before = contacts;
    int body = find(nodes[root].next,"InstancePos/car/Body");
    if (!body || !worldActive || error) return 101;
    for (const auto &w : wheels) {
        if (!w.live() || states[w.slot].id!=body || !world((w.slot<<8)+152,w.index)) continue;
        unsigned mask = wheelDefs[&w-wheels].meshes;
        if (!mask) return 102;
        float point[]={w.read(157),w.read(158),w.read(159)};
        float normal[]={w.read(160),w.read(161),w.read(162)};
        float road=1.e6f;
        rasterMeshClearance(__builtin_ctz(mask),point,normal,&road);
        ++contacts;
        missing += road==1.e6f;
        deep += road<-.005f;
        int um=road<0 ? roundToInt(-road*1000000.f) : 0;
        if (um>peak) peak=um;
    }
    air += contacts==before;
    auto p=nodes[body].v[P_position];
    if (i==56) {
        const float view[]={-p.z-2.6f,-p.x,p.y+.60f, .9968f,0,-.08f, 0,-1,0};
        rasterCamera(view);
        int rect[]={0,0,1024,600};
        uint32_t ticks[6]{};
        if (!rasterDraw(frame,rect,ticks)) return 103;
        frame->left=frame->top=0;
        frame->right=1024;
        frame->bottom=600;
        hold=now;
    }
    if (i%10==6 || i==94) {
        Buffer line{};
        line.put("TIRES frame="); line.digits(i);
        line.put(" contacts="); line.digits(contacts);
        line.put(" air="); line.digits(air);
        line.put(" missing="); line.digits(missing);
        line.put(" deep="); line.digits(deep);
        line.put(" peak_um="); line.digits(peak);
        line.put(" x_mm="); line.digits(roundToInt(p.x*1000));
        frame->log(line.b);
    }
    return i==94 ? 1 : 0;
}

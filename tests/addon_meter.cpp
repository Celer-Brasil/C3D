// Private replay inside the diagnostic app. Do not publish inputs to the OS.
#define APP_PROFILE_WARMUP 30
#define core_app game_tick
#include "addon_app.cpp"
#undef core_app
#include "meter.inc"

extern "C" uint32_t core_app(CelerAppFrame* frame) {
    static unsigned frames;
    if (!frame || frame->touchX>=0 || frames>sampleFrames+APP_PROFILE_WARMUP) return 1;
    auto* input=reinterpret_cast<CelerAppFrameInput*>(frame);
    bool extended=frame->bytes>=sizeof(*input);
    if (!frames && frame->log) {
        frame->log(sampleName);
        frame->log(!extended ? "INP1 absent" : input->inputAbi ? "INP1 enabled" : "INP1 permission gated");
    }
    if (frames>APP_PROFILE_WARMUP) {
        const auto& r=route[(frames-1-APP_PROFILE_WARMUP)%(sizeof(route)/sizeof(*route))];
        frame->touchX=r[0]; frame->touchY=r[1];
        if (extended) {
            input->inputAbi=CELER_APP_INPUT_V1;
            input->keys[0]={uint8_t(r[2]),0,uint8_t(r[3]),0};
            input->keyCount=r[2]!=0;
            input->pad={1,unsigned(r[4]),uint8_t(r[5]),int8_t(r[6]),int8_t(r[7]),0,0,{}};
        }
    }
    const auto last=addon::last;
    const auto start=!frames && frame->micros ? frame->micros() : 0;
    auto rc=addon::game_tick(frame);
    if (!frames && frame->micros && frame->log) {
        unsigned elapsed=frame->micros()-start;
        char msg[40]="C3D APP1 first_us=";
        char* p=msg+sizeof("C3D APP1 first_us=")-1;
        unsigned place=1;
        while (place<=elapsed/10) place*=10;
        do { *p++=char('0'+elapsed/place); elapsed%=place; place/=10; } while (place);
        frame->log(msg);
    }
    if (!frames || last!=addon::last) ++frames;
    if (extended) {
        input->requestInput=0;
        input->inputAbi=0;
    }
    return rc;
}

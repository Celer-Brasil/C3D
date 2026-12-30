#pragma once
// A chamada nativeScreen troca o buffer. Compor o CanvasItem no proprio
// alvo depois do join dos dois pintores, antes de entregar o quadro ao LCD.
struct CanvasBatch {
#ifdef C3D_WIDE_BODIES
    static constexpr unsigned slots=64;
#else
    static constexpr unsigned slots=24;
#endif
    struct Command { unsigned xy, wh, src; };
    Command commands[512];
    unsigned count;
    const uint16_t* atlas;

    template<class Set> bool apply(void* scratch, unsigned bytes, Set setPose) {
        if(bytes>2560 || (bytes&15)) return false;
        constexpr unsigned offset=C3D_CANVAS_OFFSET+((2*C3D_CANVAS_W*C3D_CANVAS_H+1023u)&~1023u);
        auto* words=reinterpret_cast<const uint32_t*>(static_cast<uint8_t*>(scratch)+offset);
        for(unsigned i=0;i<bytes;i+=16,words+=4) {
            unsigned slot=words[3]>>16;
            if(slot==65535) {
                if(count>=512) return false;
                commands[count++]={words[0],words[1],words[2]};
            } else {
                if(slot>=slots) return false;
                int key=int(slot<<8);
                setPose(key+33,int32_t(words[0]));
                setPose(key+34,int32_t(words[1]));
                setPose(key+35,int16_t(words[2]));
                setPose(key+36,int16_t(words[2]>>16));
                setPose(key+37,int16_t(words[3]));
            }
        }
        return true;
    }
    bool set(void* scratch, int op, unsigned value) {
        if (op == -2) {
            atlas = reinterpret_cast<uint16_t*>(static_cast<uint8_t*>(scratch)+C3D_CANVAS_OFFSET);
            count = 0;
            return true;
        }
        if (count >= 512) return false;
        auto& c = commands[count];
        if (op == -3) c.xy = value;
        else if (op == -4) c.wh = value;
        else if (op == -5 || op == -6) {
            c.src = op == -5 ? (value & 65535) | 0x80000000u : value;
            ++count;
        } else return false;
        return true;
    }
    template<class State> void paint(GDOverlay<State>& hud) const {
        for (unsigned i=0; i<count; ++i) {
            const auto& c=commands[i];
            const int x=int16_t(c.xy), y=int16_t(c.xy>>16);
            const int w=c.wh&65535, h=c.wh>>16;
            const int l=c3d::max(0,x), t=c3d::max(0,y);
            const int r=c3d::min(1024,x+w), b=c3d::min(600,y+h);
            if (l>=r || t>=b) continue;
            if (c.src>>31) {
                const uint16_t v=c.src;
                gdBox(hud.screen,l,t,r,b,uint16_t(v<<8 | v>>8));
            } else {
                const int sx=c.src&65535, sy=c.src>>16;
                if (sx+w>C3D_CANVAS_W || sy+h>C3D_CANVAS_H) continue;
                constexpr unsigned key=C3D_CANVAS_KEY;
                for (int row=t;row<b;row++) {
                    const auto* src=atlas+(sy+row-y)*C3D_CANVAS_W+sx+(l-x);
                    auto* dst=hud.screen.px+row*hud.screen.stride+l;
                    for (int j=0;j<r-l;j++)
                        if (src[j]!=uint16_t(key<<8 | key>>8)) dst[j]=src[j];
                }
            }
            hud.mark(l,t,r,b);
        }
    }
};
static CanvasBatch gdCanvas;

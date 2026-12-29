#pragma once
/** @file postcard.h
 *  @brief Camada opaca por trechos de linha para a tela RGB565 do CelerOS.
 *  Coordenadas em little-endian, pixels na ordem do painel. O dono conserva
 *  os dados validados em memoria ate o ultimo quadro.
 */
#include <stdint.h>
#include "../celeros/celer_screen.h"

namespace c3d {
struct Postcard {
    const uint16_t* begin = nullptr;
    const uint16_t* end = nullptr;
    int left = 0, top = 0, right = 0, bottom = 0;

    bool open(const uint16_t* data, unsigned bytes, int w, int h) {
        if (!data || !bytes || bytes%2) return false;
        auto* p = data;
        auto* stop = data + bytes/2;
        left=w; top=h; right=bottom=0;
        while (p<stop) {
            if (stop-p<3) return false;
            int x=p[0], y=p[1], n=p[2];
            if (n==0 || x+n>w || y>=h || stop-p<n+3) return false;
            if (x<left) left=x;
            if (y<top) top=y;
            if (x+n>right) right=x+n;
            if (y+1>bottom) bottom=y+1;
            p+=3+n;
        }
        begin=data; end=stop;
        return true;
    }

    void paint(CelerScreen& screen) const {
        if (right>screen.w || bottom>screen.h || right>screen.stride) return;
        for (auto* p=begin; p!=end;) {
            auto* dst = screen.px + p[1]*screen.stride+p[0];
            unsigned n=p[2];
            p+=3;
            for (unsigned j=0;j<n;++j) dst[j]=p[j];
            p+=n;
        }
    }
};
} // namespace c3d

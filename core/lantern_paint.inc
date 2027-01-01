/** Restaura os blocos pedidos com a luz da grade. Direto no alvo quando !Depth. */
template<bool Depth>
static void paintLantern(State& s, Work& work, uint64_t mask, int top, int bottom) {
    const int pitch = int(s.room->w), offX = (pitch-s.w)/2;
    // A grade vale em coordenadas do fundo. O recorte vertical anda em faixas inteiras.
    for (uint64_t left = mask; left; left &= left-1) {
        const int tile = tileWidth(s), x0 = __builtin_ctzll(left)*tile;
        for (int y = top; y < bottom; ++y) {
            const int sy = y+s.cropY, at = sy*pitch+offX+x0;
            uint16_t* out = s.screen->px + s.screen->stride*y + x0;
            for (int k = 0; k < tile; k += 8)
                lanternCell<Depth>(s,(offX+x0+k)>>3,sy>>3,sy,s.index+at+k,s.depth+at+k,
                                   work.px[y-top]+x0+k,out+k);
        }
    }
}

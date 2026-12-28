#ifdef C3D_SCALE_OFFSET
/** Ampliar somente o retangulo alterado. A origem precisa de 64 bytes de
 *  alinhamento. Deixar borda para o filtro e manter a fase dos blocos SRM. */
static bool scaleDirty(State& s, const CelerScreen& small, CelerVideoExt& video) {
    int top = s.h, bottom = 0;
    uint64_t columns = 0;
    for (int i = 0; i*kStrip < s.h; ++i) if (s.dirty[i]) {
        columns |= s.dirty[i];
        top = min(top, i*kStrip);
        bottom = (i+1)*kStrip;
    }
    if (!columns) return true;
    int left = max(0, (__builtin_ctzll(columns)*kTile - 1) & ~31);
    int right = min(s.w, ((64-__builtin_clzll(columns))*kTile + 32) & ~31);
    top = max(0, (top-1) & ~15);
    bottom = min(s.h, (bottom+16) & ~15);
    // O driver valida ate o padding da ultima linha. Nao avancar o inicio
    // da origem se o bloco inclui essa linha. Incluir o minimo de 8192 px.
    if (bottom == s.h) left = 0;
    if ((right-left)*(bottom-top) < 2048) { left = 0; right = s.w; }
    if ((right-left)*(bottom-top) < 2048) { top = 0; bottom = s.h; }
    const uint32_t offset = C3D_SCALE_OFFSET + 2*(top*small.stride+left);
    CelerVideoOp op{CELER_VIDEO_SCALE2, uint16_t(left*2), uint16_t(top*2),
                    uint16_t((right-left)*2), uint16_t((bottom-top)*2), offset,
                    uint16_t(small.stride), uint16_t(right-left), uint16_t(bottom-top), 0};
    return video.base.submit(video.base.ctx,&op) != 0;
}
#endif

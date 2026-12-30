// Bloco LZ4 sem cabecalho. As duas dimensoes sao constantes do pacote CLRN.
// Recusar uma corrida truncada, um deslocamento externo ou sobras.
static bool unpackBlock(const uint8_t* src, unsigned bytes, uint8_t* dest, unsigned limit) {
    unsigned in = 0, out = 0;
    const auto length = [&](unsigned& n) {
        if (n != 15) return true;
        for (;;) {
            if (in == bytes) return false;
            const unsigned k = src[in++];
            n += k;
            if (k < 255) return true;
        }
    };
    while (in < bytes) {
        const uint8_t token = src[in++];
        unsigned n = token >> 4;
        if (!length(n) || n > bytes-in || n > limit-out) return false;
        while (n--) dest[out++] = src[in++];
        if (in == bytes) return out == limit;
        if (bytes-in < 2) return false;
        const unsigned back = src[in] | (unsigned(src[in+1]) << 8);
        in += 2;
        if (!back || back > out) return false;
        n = token & 15;
        if (!length(n) || n+4 > limit-out) return false;
        for (unsigned k = 0; k < n+4; ++k, ++out) dest[out] = dest[out-back];
    }
    return false;
}

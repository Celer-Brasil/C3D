// No S31 somente o hart 1 possui XespV. O outro nucleo, alvos sem
// alinhamento e builds portateis conservam a conversao escalar.
#if defined(__riscv_xespv) && !defined(C3D_NO_SIMD)
static inline void pack16(const uint32_t* src, uint16_t* dst, int blocks) {
    register const uint32_t* in asm("a1") = src;
    register uint16_t* out asm("a0") = dst;
    // Separa os 16 bits de profundidade. Deintercalar bytes e intercalar
    // na ordem inversa produz o RGB565 em ordem de exibicao.
    asm volatile(
        "1: esp.vld.128.ip q0, %0, 16\n"
        "esp.vld.128.ip q1, %0, 16\n"
        "esp.vld.128.ip q2, %0, 16\n"
        "esp.vld.128.ip q3, %0, 16\n"
        "esp.vunzip.16 q0, q1\n"
        "esp.vunzip.16 q2, q3\n"
        "esp.vunzip.8 q0, q2\n"
        "esp.vzip.8 q2, q0\n"
        "esp.vst.128.ip q2, %1, 16\n"
        "esp.vst.128.ip q0, %1, 16\n"
        "addi %2, %2, -1\n"
        "bnez %2, 1b\n"
        : "+&r"(in), "+&r"(out), "+&r"(blocks) : : "memory");
}

#ifdef C3D_PIXEL_SCALE
// Copia uma linha pronta em SRAM rapida para a PSRAM da tela em rajadas
// lineares de 64 bytes (com cauda de 32 bytes), evitando saltos entre linhas.
static inline void copy32(const uint16_t* src, uint16_t* dst, int blocks32) {
    register const uint16_t* in asm("a1") = src;
    register uint16_t* out asm("a0") = dst;
    int pairs = blocks32 >> 1;
    if (pairs) {
        asm volatile(
            "1: esp.vld.128.ip q0, %0, 16\n"
            "esp.vld.128.ip q1, %0, 16\n"
            "esp.vld.128.ip q2, %0, 16\n"
            "esp.vld.128.ip q3, %0, 16\n"
            "esp.vst.128.ip q0, %1, 16\n"
            "esp.vst.128.ip q1, %1, 16\n"
            "esp.vst.128.ip q2, %1, 16\n"
            "esp.vst.128.ip q3, %1, 16\n"
            "addi %2, %2, -1\n"
            "bnez %2, 1b\n"
            : "+&r"(in), "+&r"(out), "+&r"(pairs) : : "memory");
    }
    if (blocks32 & 1) {
        asm volatile(
            "esp.vld.128.ip q0, %0, 16\n"
            "esp.vld.128.ip q1, %0, 16\n"
            "esp.vst.128.ip q0, %1, 16\n"
            "esp.vst.128.ip q1, %1, 16\n"
            : "+&r"(in), "+&r"(out) : : "memory");
    }
}

// Oito pixels com profundidade viram dezesseis RGB565 escritos direto na linha 0
// e espelhados na linha de trabalho em SRAM rapida, depois copiados para a linha 1.
static inline void expandEight(const uint32_t* src, uint16_t* dst, int stride, int blocks, uint16_t* scratch) {
    register const uint32_t* in asm("a1") = src;
    register uint16_t* out0 asm("a0") = dst;
    register uint16_t* tmp asm("a2") = scratch;
    int count = blocks;
    asm volatile(
        "1: esp.vld.128.ip q0, %0, 0\n"
        "esp.vld.128.ip q2, %0, 16\n"
        "esp.vld.128.ip q1, %0, 0\n"
        "esp.vld.128.ip q3, %0, 16\n"
        "esp.vunzip.16 q0, q1\n"
        "esp.vunzip.16 q2, q3\n"
        "esp.vunzip.8 q0, q2\n"
        "esp.vzip.8 q2, q0\n"
        "esp.vzip.16 q2, q0\n"
        "esp.vst.128.ip q2, %1, 16\n"
        "esp.vst.128.ip q0, %1, 16\n"
        "esp.vst.128.ip q2, %2, 16\n"
        "esp.vst.128.ip q0, %2, 16\n"
        "addi %3, %3, -1\n"
        "bnez %3, 1b\n"
        : "+&r"(in), "+&r"(out0), "+&r"(tmp), "+&r"(count) : : "memory");
    copy32(scratch, dst + stride, blocks);
}

// Oito pixels com profundidade viram trinta e dois RGB565 escritos direto na linha 0
// e espelhados na linha de trabalho em SRAM rapida, depois despejados nas linhas 1..3.
static inline void expandFour(const uint32_t* src, uint16_t* dst, int stride, int blocks, uint16_t* scratch) {
    register const uint32_t* in asm("a1") = src;
    register uint16_t* out0 asm("a0") = dst;
    register uint16_t* tmp asm("a2") = scratch;
    register const uint32_t* again asm("a5") = src;
    int count = blocks;
    asm volatile(
        "1: esp.vld.128.ip q0, %0, 0\n"
        "esp.vld.128.ip q2, %0, 16\n"
        "esp.vld.128.ip q1, %0, 0\n"
        "esp.vld.128.ip q3, %0, 16\n"
        "esp.vunzip.16 q0, q1\n"
        "esp.vunzip.16 q2, q3\n"
        "esp.vunzip.8 q0, q2\n"
        "esp.vzip.8 q2, q0\n"
        "esp.vld.128.ip q4, %3, 0\n"
        "esp.vld.128.ip q6, %3, 16\n"
        "esp.vld.128.ip q5, %3, 0\n"
        "esp.vld.128.ip q7, %3, 16\n"
        "esp.vunzip.16 q4, q5\n"
        "esp.vunzip.16 q6, q7\n"
        "esp.vunzip.8 q4, q6\n"
        "esp.vzip.8 q6, q4\n"
        "esp.vzip.16 q2, q0\n"
        "esp.vzip.16 q6, q4\n"
        "esp.vzip.16 q2, q6\n"
        "esp.vzip.16 q0, q4\n"
        "esp.vst.128.ip q2, %1, 16\n"
        "esp.vst.128.ip q6, %1, 16\n"
        "esp.vst.128.ip q0, %1, 16\n"
        "esp.vst.128.ip q4, %1, 16\n"
        "esp.vst.128.ip q2, %2, 16\n"
        "esp.vst.128.ip q6, %2, 16\n"
        "esp.vst.128.ip q0, %2, 16\n"
        "esp.vst.128.ip q4, %2, 16\n"
        "addi %4, %4, -1\n"
        "bnez %4, 1b\n"
        : "+&r"(in), "+&r"(out0), "+&r"(tmp), "+&r"(again), "+&r"(count) : : "memory");
    const int blocks32 = blocks << 1;
    copy32(scratch, dst + stride, blocks32);
    copy32(scratch, dst + 2 * stride, blocks32);
    copy32(scratch, dst + 3 * stride, blocks32);
}
#endif

#ifdef C3D_STATIC_LAYER
// Copia cor e profundidade juntas. Apenas blocos inteiros de 16 pixels,
// com ambas as pontas alinhadas. A camada fica na PSRAM do modulo.
static inline void restore16(const uint32_t* src, uint32_t* dst, int blocks) {
    register const uint32_t* in asm("a1") = src;
    register uint32_t* out asm("a0") = dst;
    asm volatile(
        "1: esp.vld.128.ip q0, %0, 16\n"
        "esp.vld.128.ip q1, %0, 16\n"
        "esp.vld.128.ip q2, %0, 16\n"
        "esp.vld.128.ip q3, %0, 16\n"
        "esp.vst.128.ip q0, %1, 16\n"
        "esp.vst.128.ip q1, %1, 16\n"
        "esp.vst.128.ip q2, %1, 16\n"
        "esp.vst.128.ip q3, %1, 16\n"
        "addi %2, %2, -1\n"
        "bnez %2, 1b\n"
        : "+&r"(in), "+&r"(out), "+&r"(blocks) : : "memory");
}
#endif

static inline void fillPattern16(uint32_t* dst, uint32_t v0, uint32_t v1, uint32_t v2, uint32_t v3, int blocks) {
    dst[0] = v0; dst[1] = v1; dst[2] = v2; dst[3] = v3;
    register uint32_t* out asm("a0") = dst;
    asm volatile(
        "esp.vld.128.ip q0, %0, 0\n"
        "1: esp.vst.128.ip q0, %0, 16\n"
        "esp.vst.128.ip q0, %0, 16\n"
        "esp.vst.128.ip q0, %0, 16\n"
        "esp.vst.128.ip q0, %0, 16\n"
        "addi %1, %1, -1\n"
        "bnez %1, 1b\n"
        : "+&r"(out), "+&r"(blocks) : : "memory");
}

static inline void fill16(uint32_t* dst, uint32_t value, int blocks) {
    fillPattern16(dst, value, value, value, value, blocks);
}

#if defined(__riscv) && defined(__GNUC__) && !defined(__clang__)
__attribute__((noinline))
#endif
static bool vectorReady(const CelerScreen& screen, Work& work, int scale) {
    if (scale!=1 && scale!=2
#ifdef C3D_PIXEL_SCALE
        && scale!=4 && scale!=6
#endif
        ) return false;
    unsigned hart;
    asm volatile("csrr %0, mhartid" : "=r"(hart));
    // A pilha de clrn-video pode cair na LP RAM da S31. XespV nao
    // acessa essa regiao. Usar as faixas privadas antes de inicializa-las
    // e testar o endereco dos pixels, que podem vir depois de outros campos.
    auto* sample=work.px[0];
    using Pixel=uint16_t __attribute__((may_alias));
    auto* result=reinterpret_cast<Pixel*>(work.px[1]);
    static_assert(sizeof(work.px[1]) >= 256*sizeof(Pixel));
    auto lowPower=[](uintptr_t p) { return p>=0x2e000000u && p<0x2e008000u; };
    if (hart != 1 || lowPower(uintptr_t(sample)) || lowPower(uintptr_t(screen.px)) ||
        ((uintptr_t(sample) | uintptr_t(screen.px) | (screen.stride*2)) & 15)) return false;
    // Somente o hart 1 chega aqui. A elegibilidade da memoria continua
    // sendo conferida em cada chamada. O teste de instrucoes vale por modulo.
    static unsigned checked;
    const unsigned bit = 1u << scale;
    if (checked & bit) return true;
    for (unsigned i = 0; i < 16; ++i) sample[i] = 0xff008030u + 0x102u*i;
    fill16(work.px[1], 0x12345678u, 1);
    for (unsigned i = 0; i < 16; ++i) if (work.px[1][i] != 0x12345678u) return false;
    fillPattern16(work.px[1], 0x11110001u, 0x22220002u, 0x33330003u, 0x44440004u, 1);
    for (unsigned i = 0; i < 16; ++i) {
        const uint32_t expect = (0x11110001u) * ((i & 3u) + 1u);
        if (work.px[1][i] != expect) return false;
    }
#ifdef C3D_STATIC_LAYER
    restore16(sample,work.px[1],1);
    for (unsigned i=0;i<16;++i) if (work.px[1][i]!=sample[i]) return false;
#endif
#ifdef C3D_PIXEL_SCALE
    auto* scratch = reinterpret_cast<Pixel*>(work.px[0] + (kMaxW / 2));
    if (scale==2) {
        expandEight(sample,result,32,2,scratch);
        for (unsigned i=0;i<64;++i)
            if (result[i]!=swap(uint16_t(sample[(i%32)/2]))) return false;
        checked |= bit;
        return true;
    }
    if (scale==4) {
        // Duas linhas de oito pixels viram quatro linhas de trinta e dois.
        expandFour(sample,result,64,2,scratch);
        for (unsigned row=0;row<4;++row)
            for (unsigned i=0;i<64;++i)
                if (result[row*64+i]!=swap(uint16_t(sample[i/4]))) return false;
        checked |= bit;
        return true;
    }
    if (scale==6) {
        copy32(reinterpret_cast<const Pixel*>(sample),result,2);
        for (unsigned i=0;i<16;++i)
            if (work.px[1][i]!=sample[i]) return false;
        checked |= bit;
        return true;
    }
#endif
    pack16(sample,result,1);
    for (unsigned i = 0; i < 16; ++i) if (result[i] != swap(uint16_t(sample[i]))) return false;
    checked |= bit;
    return true;
}
#endif

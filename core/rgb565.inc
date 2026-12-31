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
// Oito pixels com profundidade viram duas linhas de dezesseis RGB565.
// A carga duplicada deixa ambas as metades prontas para o zip final.
static inline void expandEight(const uint32_t* src, uint16_t* dst, int stride, int blocks) {
    register const uint32_t* in asm("a1") = src;
    register uint16_t* first asm("a0") = dst;
    register uint16_t* second asm("a2") = dst+stride;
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
        : "+&r"(in), "+&r"(first), "+&r"(second), "+&r"(blocks) : : "memory");
}

// Oito pixels com profundidade viram quatro linhas de trinta e dois RGB565.
// So as instrucoes ja validadas na placa: a mesma conversao do expandEight
// duas vezes da as copias que os dois zips finais precisam para quadruplicar.
static inline void expandFour(const uint32_t* src, uint16_t* dst, int stride, int blocks) {
    register const uint32_t* in asm("a1") = src;
    register uint16_t* first asm("a0") = dst;
    register uint16_t* second asm("a2") = dst+stride;
    register uint16_t* third asm("a3") = dst+2*stride;
    register uint16_t* fourth asm("a4") = dst+3*stride;
    register const uint32_t* again asm("a5") = src;
    asm volatile(
        "1: esp.vld.128.ip q0, %0, 0\n"
        "esp.vld.128.ip q2, %0, 16\n"
        "esp.vld.128.ip q1, %0, 0\n"
        "esp.vld.128.ip q3, %0, 16\n"
        "esp.vunzip.16 q0, q1\n"
        "esp.vunzip.16 q2, q3\n"
        "esp.vunzip.8 q0, q2\n"
        "esp.vzip.8 q2, q0\n"
        "esp.vld.128.ip q4, %5, 0\n"
        "esp.vld.128.ip q6, %5, 16\n"
        "esp.vld.128.ip q5, %5, 0\n"
        "esp.vld.128.ip q7, %5, 16\n"
        "esp.vunzip.16 q4, q5\n"
        "esp.vunzip.16 q6, q7\n"
        "esp.vunzip.8 q4, q6\n"
        "esp.vzip.8 q6, q4\n"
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
        "esp.vst.128.ip q2, %3, 16\n"
        "esp.vst.128.ip q6, %3, 16\n"
        "esp.vst.128.ip q0, %3, 16\n"
        "esp.vst.128.ip q4, %3, 16\n"
        "esp.vst.128.ip q2, %4, 16\n"
        "esp.vst.128.ip q6, %4, 16\n"
        "esp.vst.128.ip q0, %4, 16\n"
        "esp.vst.128.ip q4, %4, 16\n"
        "addi %6, %6, -1\n"
        "bnez %6, 1b\n"
        : "+&r"(in), "+&r"(first), "+&r"(second), "+&r"(third), "+&r"(fourth), "+&r"(again), "+&r"(blocks) : : "memory");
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

static inline void fill16(uint32_t* dst, uint32_t value, int blocks) {
    dst[0] = value; dst[1] = value; dst[2] = value; dst[3] = value;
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

static bool vectorReady(const CelerScreen& screen, Work& work, int scale) {
    if (scale!=1 && scale!=2
#ifdef C3D_PIXEL_SCALE
        && scale!=4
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
    if (checked & unsigned(scale)) return true;
    for (unsigned i = 0; i < 16; ++i) sample[i] = 0xff008030u + 0x102u*i;
    fill16(work.px[1], 0x12345678u, 1);
    for (unsigned i = 0; i < 16; ++i) if (work.px[1][i] != 0x12345678u) return false;
#ifdef C3D_STATIC_LAYER
    restore16(sample,work.px[1],1);
    for (unsigned i=0;i<16;++i) if (work.px[1][i]!=sample[i]) return false;
#endif
#ifdef C3D_PIXEL_SCALE
    if (scale==2) {
        expandEight(sample,result,32,2);
        for (unsigned i=0;i<64;++i)
            if (result[i]!=swap(uint16_t(sample[(i%32)/2]))) return false;
        checked |= unsigned(scale);
        return true;
    }
    if (scale==4) {
        // Duas linhas de oito pixels viram quatro linhas de trinta e dois.
        expandFour(sample,result,64,2);
        for (unsigned row=0;row<4;++row)
            for (unsigned i=0;i<64;++i)
                if (result[row*64+i]!=swap(uint16_t(sample[i/4]))) return false;
        checked |= unsigned(scale);
        return true;
    }
#endif
    pack16(sample,result,1);
    for (unsigned i = 0; i < 16; ++i) if (result[i] != swap(uint16_t(sample[i]))) return false;
    checked |= unsigned(scale);
    return true;
}
#endif

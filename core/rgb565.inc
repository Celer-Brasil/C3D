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

static bool vectorReady(const CelerScreen& screen, const Work& work) {
    unsigned hart;
    asm volatile("csrr %0, mhartid" : "=r"(hart));
    if (hart != 1 || ((uintptr_t(&work) | uintptr_t(screen.px) | (screen.stride*2)) & 15)) return false;
    alignas(16) uint32_t sample[16];
    alignas(16) uint16_t result[16];
    for (unsigned i = 0; i < 16; ++i) sample[i] = 0xff008030u + 0x102u*i;
    pack16(sample,result,1);
    for (unsigned i = 0; i < 16; ++i) if (result[i] != swap(uint16_t(sample[i]))) return false;
    return true;
}
#endif

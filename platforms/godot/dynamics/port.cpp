// CLRN does not run C++ constructors or provide a process heap.
#include <stdint.h>
#include <stdlib.h>
#include <stdarg.h>
#include <new>

extern "C" void nes_arena_use(void*, uint32_t);
#ifdef C3D_APP_ARENA
// The packer appends this arena AFTER the linked BSS. No instruction can
// refer to its contents via PC-relative addressing. Even under LTO, the
// only address is a data relocation read through the volatile slot.
extern "C" {
struct AppArena { uint32_t magic, bytes; uint8_t* base; };
static_assert(sizeof(AppArena) == 12);
__attribute__((used, externally_visible))
volatile AppArena c3d_app_arena = {0x314d4152, C3D_BULLET_KIB * 1024u, nullptr};
}
#endif
using Init = void (*)();
extern "C" Init __init_begin[], __init_end[];
static intptr_t unwind[5];
static bool failed;
static bool initialized;
static size_t used, peak;

extern "C" void* __real_malloc(size_t);
extern "C" void __real_free(void*);
extern "C" void* __wrap_malloc(size_t n) {
    void* p = n < 0x1000000 ? __real_malloc(n+32) : nullptr;
    if (!p) __builtin_longjmp(unwind, 1);
    auto aligned = ((uintptr_t)p+32) & ~uintptr_t(15);
    reinterpret_cast<void**>(aligned)[-1] = p;
    reinterpret_cast<size_t*>(aligned)[-2] = n;
    used += n;
    if (used > peak) peak = used;
    return (void*)aligned;
}
extern "C" void __wrap_free(void* p) {
    if (p) {
        used -= static_cast<size_t*>(p)[-2];
        __real_free(static_cast<void**>(p)[-1]);
    }
}
void* operator new(size_t n) { return malloc(n); }
void* operator new[](size_t n) { return malloc(n); }
void operator delete(void* p) noexcept { free(p); }
void operator delete[](void* p) noexcept { free(p); }
void operator delete(void* p, size_t) noexcept { free(p); }
void operator delete[](void* p, size_t) noexcept { free(p); }
extern "C" int __cxa_atexit(void (*)(void*), void*, void*) { return 0; }
extern "C" int atexit(void (*)()) { return 0; }
extern "C" void __cxa_pure_virtual() { __builtin_longjmp(unwind, 1); }
extern "C" int* __errno() { static int value; return &value; }
#ifdef C3D_JOBS
#include "celer_io.h"
extern "C" void* box_malloc(size_t);
extern "C" void box_free(void*);
extern bool mixedWorld();
extern void stepBox(float);
extern void stepBullet(float,CelerIO*);
static intptr_t boxUnwind[5];
static size_t boxUsed, boxPeak;
static bool workerActive, workerFailed, serial;
static uint32_t forks;
static float interval;
static void solve2D(void*) {
    workerActive=true;
    if (__builtin_setjmp(boxUnwind)) workerFailed=true;
    else stepBox(interval);
    workerActive=false;
}
void* b2Alloc_Default(int n) {
    void* p = n>=0 && n<0x1000000 ? box_malloc(size_t(n)+32) : nullptr;
    if(!p) {
        if(workerActive) __builtin_longjmp(boxUnwind,1);
        __builtin_longjmp(unwind,1);
    }
    auto aligned = ((uintptr_t)p+32) & ~uintptr_t(15);
    reinterpret_cast<void**>(aligned)[-1] = p;
    reinterpret_cast<size_t*>(aligned)[-2] = n;
    boxUsed+=n;
    if(boxUsed>boxPeak) boxPeak=boxUsed;
    return (void*)aligned;
}
void b2Free_Default(void* p) {
    if(p) {
        boxUsed-=static_cast<size_t*>(p)[-2];
        box_free(static_cast<void**>(p)[-1]);
    }
}
#elif defined(C3D_BOX)
void* b2Alloc_Default(int n) { return malloc(n); }
void b2Free_Default(void* p) { free(p); }
#endif
#ifdef C3D_BOX
void b2Log_Default(const char*, va_list) {}
void b2Dump(const char*, ...) {}
void b2OpenDump(const char*) {}
void b2CloseDump() {}
#endif
extern uint32_t dispatch(int32_t op, int32_t value, void*);
extern "C" __attribute__((aligned(4))) uint32_t core_world(void* scratch, int32_t op, int32_t value) {
    if (failed) return op == 255 ? peak : 0;
    if (__builtin_setjmp(unwind)) {
        failed = true; // fail closed until the module is unloaded
        return 0;
    }
    if (!initialized) {
#ifdef C3D_APP_ARENA
        if (!c3d_app_arena.base) { failed = true; return 0; }
        nes_arena_use(c3d_app_arena.base, C3D_BULLET_KIB * 1024u);
#else
#ifdef C3D_BULLET
#ifndef C3D_BULLET_KIB
#define C3D_BULLET_KIB 1536
#endif
        alignas(16) static uint8_t arena[C3D_BULLET_KIB*1024];
#else
        alignas(16) static uint8_t arena[768*1024];
#endif
        nes_arena_use(arena, sizeof(arena));
#endif
        for (Init* fn = __init_begin; fn != __init_end; ++fn) (*fn)();
        initialized = true;
    }
#ifdef C3D_JOBS
    // The old loader refuses forkFrame outside nativeScreen. Fall back
    // synchronously if it declines or there is no memory for a worker.
    if (op==253) { serial=value!=0; return 1; }
    if (op==254) return forks;
    if (op==255) return peak+boxPeak;
    if (op==1 && value>0 && mixedWorld()) {
        auto* io=static_cast<CelerIO*>(scratch);
        interval=1.f/value;
        if(!serial && io && io->magic==CELER_IO_V1 && io->size>=sizeof(CelerIO) &&
           io->forkFrame && io->joinFrame && io->forkFrame(io->ctx,solve2D,nullptr)) {
            stepBullet(interval,io);
            io->joinFrame(io->ctx);
            if(workerFailed) { failed=true; return 0; }
            ++forks;
            return 1;
        }
        serial=true;
        stepBox(interval);
        stepBullet(interval,nullptr);
        return 1;
    }
#endif
    return op == 255 ? peak : dispatch(op,value,scratch);
}

// RV32F, no libc. Finite angles of bodies are reduced before evaluation.
extern "C" float sqrtf(float v) { float r; asm("fsqrt.s %0,%1":"=f"(r):"f"(v)); return r; }
extern "C" float fabsf(float v) { return __builtin_fabsf(v); }
extern "C" float floorf(float v) {
    if(fabsf(v)>=8388608) return v;
    float n=int(v); return n-(n>v);
}
extern "C" float fmodf(float a,float b) {
    float r=fabsf(a), divisor=fabsf(b);
    if(!divisor || !__builtin_isfinite(r)) return __builtin_nanf("");
    while(r>=divisor) {
        float step=divisor;
        while(step<=r*0.5f) step*=2;
        r-=step;
    }
    return a<0?-r:r;
}
constexpr float pi=3.14159265358979323846f;
extern "C" float sinf(float x) {
    if(fabsf(x)>pi) x=fmodf(x,2*pi);
    if(x>pi) x-=2*pi;
    if(x< -pi) x+=2*pi;
    if(x>pi/2) x=pi-x;
    if(x< -pi/2) x= -pi-x;
    float u=x*x;
    // Keep the cubic correction until the last addition. Rounding sin(x)/x
    // near one can reverse the order of two almost level Box2D witnesses.
    if(fabsf(x)<.2f) return x+x*u*(-1.f/6+u*(1.f/120-u/5040));
    return x*(1+u*(-1.f/6+u*(1.f/120+u*(-1.f/5040+u*(1.f/362880-u/39916800)))));
}
extern "C" float cosf(float x) {
    // Near zero, adding pi/2 loses enough precision to change the first
    // supported corner of a box sliding down a slope.
    if(fabsf(x)>pi/4) return sinf(x+pi/2);
    float u=x*x;
    return 1+u*(-.5f+u*(1.f/24+u*(-1.f/720+u*(1.f/40320-u/3628800))));
}
extern "C" float atan2f(float y,float x) {
    float a=fabsf(x),b=fabsf(y);
    if (a==0 && b==0) return 0;
    float z=a<b?a/b:b/a;
    // Preserve the rounding residual of y/x with one RV32F fused
    // operation. For small rotations, adding it with the cubic correction
    // avoids rounding the angle twice before the next contact solve.
    if(x>0 && z<.4f && a>=b) {
        float u=z*z;
        float series=1.f/3-u*(1.f/5-u*(1.f/7-u*(1.f/9-u*(1.f/11-u*(1.f/13-u*(1.f/15-u/17))))));
        float residual=__builtin_fmaf(-z,a,b)/a;
        float angle=z+(residual-z*u*series);
        return y<0?-angle:angle;
    }
    bool shift=z>0.414213562f;
    if(shift) z=(z-1)/(z+1);
    float u=z*z;
    float t=z*(1-u*(1.f/3-u*(1.f/5-u*(1.f/7-u*(1.f/9-u/11)))));
    if(shift) t+=pi/4;
    if(a<b) t=pi/2-t;
    if(x<0) t=pi-t;
    return y<0?-t:t;
}
extern "C" float acosf(float x) { return atan2f(sqrtf(1-x*x),x); }
// Bullet damping uses pow(1 - damping, dt) with both arguments in [0,1].
extern "C" float powf(float x,float y) {
    if(!y) return 1;
    if(!x) return 0;
    if(x==1) return 1;
    // Most bodies share their damping and timestep. A two-entry cache
    // handles different linear and angular values without repeating 24 roots.
    struct Power { float base, exponent, result; };
    static Power cache[2];
    static unsigned next;
    for(const auto& item: cache)
        if(item.base==x && item.exponent==y) return item.result;
    auto& entry=cache[next++ & 1];
    entry.base=x; entry.exponent=y;
    float out=1;
    for(int i=0;i<24 && y>0;i++) {
        if(y>=1) { out*=x; y-=1; }
        y*=2; x=sqrtf(x);
    }
    return entry.result=out;
}
// Avoid absolute lookup table references in the toolchain's medlow libgcc.
extern "C" int __clzsi2(uint32_t v) {
    int n=0;
    while(n<32 && !(v & 0x80000000u)) { n++; v<<=1; }
    return n;
}
extern "C" float __floatundisf(uint64_t v) {
    uint32_t hi=v>>32, lo=v;
    if(!hi) return float(lo);
    // Fold sticky bits into the low end before the final hardware rounding.
    if(hi>=0x80000000u) return float(hi | (lo!=0))*4294967296.f;
    int n=__clzsi2(hi);
    return float((hi<<n)|(lo>>(32-n))|((lo<<n)!=0))*float(1u<<(32-n));
}
extern "C" float asinf(float x) { return atan2f(x,sqrtf(1-x*x)); }

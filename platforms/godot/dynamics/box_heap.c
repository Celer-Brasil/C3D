// Use a separate instance of the SDK allocator for Box2D. The two workers
// must never touch the same free list, even on the first contact of a pair.
#define CORE_ARENA_BYTES (512u * 1024u)
#define nes_arena_use box_arena_use
#define nes_arena_reset box_arena_reset
#define nes_arena_bytes box_arena_bytes
#define malloc box_malloc
#define calloc box_calloc
#define free box_free
#define memcpy box_memcpy
#define memmove box_memmove
#define memcmp box_memcmp
#define memset box_memset
#include "runtime.c"

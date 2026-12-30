#pragma once
#define C3D_SD_ASSETS 1

// Offsets in the concatenated compressed files, never PSRAM pointers.
struct C3DAsset {
    uint32_t offset, bytes, crc;
};
extern "C" const uint8_t *c3dReadAsset(const C3DAsset &);

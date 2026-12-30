#pragma once
#include "celer_asset_reader.h"
#include <vector>
static const char *modulePath = "inspect/main.clrn";
static std::vector<uint8_t> assetBlock;
static unsigned assetReads;
static const uint8_t *readAsset(void *, uint32_t offset, uint32_t size, uint32_t expected) {
    if (!celer_asset::valid(offset, size)) return nullptr;
    ++assetReads;
    assetBlock.resize(size);
    if (!celer_asset::read(modulePath, offset, size, assetBlock.data(), [](const char *) { return true; }))
        return nullptr;
    uint32_t crc = ~0u;
    for (uint8_t v : assetBlock) {
        crc ^= v;
        for (int i = 0; i < 8; ++i)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
    }
    return ~crc == expected ? assetBlock.data() : nullptr;
}

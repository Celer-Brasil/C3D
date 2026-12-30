// Overload the current codec for external blocks. The descriptor replaces
// the embedded byte array, so sizeof(descriptor) is not the payload size.
static bool unpackBlock(const C3DAsset &a, unsigned, uint8_t *out, unsigned capacity) {
    const uint8_t *input = c3dReadAsset(a);
    return input && unpackBlock(input, a.bytes, out, capacity);
}

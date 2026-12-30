"""Round-trip raw zlib blocks through the exact freestanding APP1 decoder."""

from pathlib import Path
import random
import subprocess
import tempfile
import unittest
import zlib


class DeflateTest(unittest.TestCase):
    def test_streams(self):
        root = Path(__file__).resolve().parents[1]
        rng = random.Random(123)
        sample = rng.randbytes(30000)
        cases = [
            (b"", 9, 0),
            (sample * 3, 0, 0),
            (b"abc" * 1024, 9, zlib.Z_FIXED),
            (sample * 4 + b"abcd" * 65536, 9, 0),
            (bytes(range(256)) * 256, 9, zlib.Z_HUFFMAN_ONLY),
            (b"a" * 2048, 9, zlib.Z_RLE),
        ]
        with tempfile.TemporaryDirectory() as d:
            work = Path(d)
            binary = work / "verify"
            subprocess.run([
                "g++", "-std=c++17", "-O1", "-no-pie", "-fsanitize=address,undefined",
                "-fno-sanitize-recover=all", "-I", root / "platforms/godot/aot",
                "-x", "c++", "-", "-o", binary,
            ], input=r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>
#include "deflate.h"
int main() {
    unsigned n, size;
    assert(scanf("%u %u", &n, &size) == 2 && getchar() == '\n');
    std::vector<uint8_t> in(n+1), out(size+1);
    assert(fread(in.data(), 1, n, stdin) == n);
    auto load = [&](unsigned m, unsigned capacity) {
        return unpackBlock(in.data(), m, out.data(), capacity);
    };
    assert(!load(n-1, size));
    assert(!load(n+1, size));
    assert(!load(n, size+1));
    if (size)
        assert(!load(n, size-1));
    assert(load(n, size));
    fwrite(out.data(), 1, size, stdout);
    in[0] |= 6;
    assert(!load(n, size));
}
""", text=True, check=True)
            for data, level, strategy in cases:
                encoder = zlib.compressobj(level, wbits=-15, strategy=strategy)
                packed = encoder.compress(data) + encoder.flush()
                sizes = f"{len(packed)} {len(data)}\n".encode()
                self.assertEqual(subprocess.check_output([binary], input=sizes + packed), data)

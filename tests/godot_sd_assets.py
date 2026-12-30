"""Check the APP1 sidecar format with both real decoders and the SDK file reader."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platforms.godot.aot import spatial

SDK = Path(os.environ.get("CELEROS_ROOT", ROOT.parent / "CelerOS")) / "tools/native/common"


class AssetTest(unittest.TestCase):
    def test_overflow_leaves_previous_payload_intact(self):
        store = bytearray(2 * spatial.ASSET_PART - 1)
        with self.assertRaisesRegex(ValueError, "128 KiB"):
            spatial.packed("block", b"abcd", True, store)
        self.assertEqual(store, bytes(2 * spatial.ASSET_PART - 1))

    @unittest.skipUnless((SDK / "celer_asset_reader.h").exists(), "CelerOS APP1 asset extension")
    def test_cross_file_blocks(self):
        for dense in (False, True):
            with self.subTest(dense=dense), tempfile.TemporaryDirectory() as folder:
                work = Path(folder)
                store = bytearray(spatial.ASSET_PART - 5)
                block = spatial.packed("payload", bytes(range(256)) * 256, dense, store)
                first, second = store[:spatial.ASSET_PART], store[spatial.ASSET_PART:]
                self.assertTrue(second)
                decoder = "deflate.h" if dense else "../../../core/lz4.inc"
                src = work / "read.cpp"
                src.write_text(f"""
#include <cassert>
#include <cstdint>
#include "sd_asset.h"
#include "host_asset.h"
#include "{decoder}"
{block}
extern "C" const uint8_t *c3dReadAsset(const C3DAsset &a) {{
    return readAsset(nullptr, a.offset, a.bytes, a.crc);
}}
#include "sd_unpack.h"
int main(int argc, char **) {{
    modulePath = "game/main.clrn";
    uint8_t out[payloadBytes] = {{}};
    assert(!celer_asset::valid(0, 0));
    assert(!celer_asset::valid(0xffffffff, 5));
    assert(!celer_asset::valid(2, 0xffffffff));
    assert(!celer_asset::valid(2 * celer_asset::partSize - 1, 2));
    assert(!celer_asset::read(modulePath, 0, 1, out, [](const char *){{return false;}}));
    bool ok = unpackBlock(payload, sizeof payload, out, sizeof out);
    assert(ok == (argc == 1));
    if (ok) for (unsigned i = 0; i < sizeof out; ++i) assert(out[i] == uint8_t(i));
}}
""")
                exe = work / "read"
                subprocess.run(["g++", "-std=c++17", "-I", SDK, "-I", spatial.HERE,
                                src, "-o", exe], check=True)
                game = work / "game"
                game.mkdir()
                (game / "assets.bin").write_bytes(first)
                part = game / "assets1.bin"
                for bad in (None, second[:-1], second[:-1] + bytes([second[-1] ^ 1])):
                    if bad is not None:
                        part.write_bytes(bad)
                    subprocess.run([exe, "expect-failure"], cwd=work, check=True)
                part.write_bytes(second)
                subprocess.run([exe], cwd=work, check=True)


if __name__ == "__main__":
    unittest.main()

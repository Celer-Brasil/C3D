"""Check the AUD1 sample format, file boundaries and the firmware bank reader."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import numpy as np
import soundfile

from platforms.godot.aot import audio


class SoundTest(unittest.TestCase):
    def test_resample_and_downmix(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "impulse.wav"
            data = np.zeros(44100)
            data[2000:12000] = .35
            data[12000:22000] = -.25
            data[25000:40000:2] = .7
            data[25001:40000:2] = -.7
            soundfile.write(path, np.column_stack([data, np.zeros_like(data)]), 44100)
            codes = np.frombuffer(audio.encode(path), dtype=np.uint8)
            self.assertEqual(len(codes), audio.RATE)
            pcm = audio.DECODE[codes] / 32767
            self.assertAlmostEqual(pcm[1500], .175, delta=.005)
            self.assertAlmostEqual(pcm[3500], -.125, delta=.005)
            self.assertLess(abs(pcm[7000:9000]).max(), .002)

    def test_loop_and_bank(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            soundfile.write(path / "clip.wav", np.zeros(160000), audio.RATE)
            entry = dict(loop=True, begin=1, end=13)
            parts, (size, _) = audio.pack(path, {"res://clip.wav": entry}, path)
            self.assertEqual(entry["repeat"], audio.RATE)
            self.assertEqual(size, 13*audio.RATE + 4)
            self.assertEqual(len(parts), 2)
            self.assertEqual(parts[0].stat().st_size, 128*1024)
            sdk = Path(os.environ.get("CELEROS_ROOT", Path(__file__).resolve().parents[2] / "CelerOS"))
            src = path / "reader.cpp"
            src.write_text(r"""
#include "celer_audio_bank.h"
#include <cassert>
#include <cstdlib>
static bool allowed(const char *path) { return !strncmp(path,"./sound",7); }
int main(int argc, char **argv) {
    static uint8_t out[celer_audio::limit];
    unsigned n = atoi(argv[1]);
    auto read = [&](unsigned len){return celer_audio::read("./main.clrn",len,out,allowed);};
    assert(!read(0) && !read(celer_audio::limit+1));
    assert(!read(n+1) && !read(n-1));
    assert(read(n)==(argc==2));
}""")
            subprocess.run(["g++", "-std=c++17", "-I", sdk / "tools/native/common",
                            src, "-o", path / "reader"], check=True)
            cmd = [path / "reader", str(size)]
            subprocess.run(cmd, cwd=path, check=True)
            parts[1].unlink()
            subprocess.run(cmd + ["missing"], cwd=path, check=True)
            entry.update(begin=14)
            with self.assertRaisesRegex(ValueError, "repetição"):
                audio.pack(path, {"res://clip.wav": entry}, path)


if __name__ == "__main__":
    unittest.main()

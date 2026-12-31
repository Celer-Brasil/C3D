"""Encode authored effects as seekable mono samples for the APP1 audio suffix."""

import math
from pathlib import Path
import zlib

import numpy as np

from .ir import quote

RATE = 11025
PART = 128 * 1024
LIMIT = 6 * PART
# Logarithmic quantization, signed lookup table shared by all players.
DECODE = np.rint(32767 * np.expm1(np.arange(128) * math.log(256) / 127) / 255).astype(int)
DECODE = np.concatenate((DECODE, -DECODE))


def encode(path):
    import soundfile

    with soundfile.SoundFile(path) as f:
        rate = f.samplerate
        count = round(f.frames * RATE / rate)
        if not 0 < count <= LIMIT - 4 or not 1 <= f.channels <= 8 or rate > 192000:
            raise ValueError(f"APP1: áudio vazio ou maior que o banco AUD1 em {path.name}")
        mono = f.read(dtype="float32", always_2d=True).mean(axis=1)
    if len(mono) != f.frames or not np.isfinite(mono).all():
        raise ValueError(f"APP1: amostras inválidas em {path.name}")
    if rate != RATE:
        # Low-pass before decimation so high frequency impact sounds don't alias.
        ratio = min(1.0, RATE / rate)
        half = math.ceil(12 / ratio)
        kernel = np.sinc(np.arange(-half, half+1) * ratio) * np.hanning(2*half+1)
        mono = np.convolve(mono, kernel / kernel.sum(), "full")[half:half+len(mono)]
        mono = np.interp(np.arange(count) * rate / RATE, np.arange(len(mono)), mono)
    codes = np.rint(127 * np.log1p(255 * np.minimum(abs(mono), 1)) / math.log(256))
    return (codes.astype(np.uint8) | ((mono < 0).astype(np.uint8) << 7)).tobytes()


def pack(root, sounds, app):
    root = Path(root).resolve()
    bank = bytearray(b"AUD1")
    for path, entry in sounds.items():
        if "choices" in entry:
            continue
        file = (root / path.removeprefix("res://")).resolve()
        if not path.startswith("res://") or not file.is_relative_to(root) or not file.is_file():
            raise ValueError(f"APP1: áudio requer arquivo externo do projeto em {path}")
        samples = encode(file)
        end = round(entry.get("end", 0) * RATE)
        if entry["loop"] and end > 0:
            samples = samples[:end]
        begin = round(entry["begin"] * RATE) if entry["loop"] else -1
        if entry["loop"] and not 0 <= begin < len(samples):
            raise ValueError(f"APP1: intervalo de repetição inválido em {path}")
        entry.update(offset=len(bank), count=len(samples), repeat=begin)
        bank.extend(samples)
        if len(bank) > LIMIT:
            raise ValueError(f"APP1: banco de áudio acima de 768 KiB em {path}")
    parts = []
    for offset in range(0, len(bank), PART):
        dest = app / f"sound{len(parts)}.bin"
        dest.write_bytes(bank[offset:offset+PART])
        parts.append(dest)
    print(f"APP1 AUD1 · {len(bank)} bytes no SD em {len(parts)} arquivo(s)")
    return parts, (len(bank), zlib.crc32(bank))


def record(*values):
    def literal(value):
        if isinstance(value, bool):
            return str(int(value))
        if isinstance(value, int):
            return str(value)
        if not math.isfinite(value):
            raise ValueError("APP1: parâmetro de som inválido")
        return f"{value:.8e}f"
    return "{" + ",".join(map(literal, values)) + "}"


def compile_audio(project):
    sounds = sorted(project.data["sounds"].values(), key=lambda a: a["id"])
    clips, choices, players = ["{}"], [], ["{}"]
    voices = 0
    for entry in sounds:
        if "choices" in entry:
            weights = entry["choices"]
            if not weights or len(weights) > 64 or not sum(w for _, w in weights):
                raise ValueError("APP1: AudioStreamRandomizer sem amostras ponderadas ou com mais de 64 sons")
            clips.append(record(len(choices), len(weights), -1, entry["mode"]+1,
                                entry["pitch"], entry["volume"]))
            choices.extend(record(i, w) for i, w in weights)
        else:
            clips.append(record(entry["offset"], entry["count"], entry["repeat"], 0, 1, 0))
    for index, node in enumerate(project.defs, 1):
        if "sound" not in node:
            continue
        a = node["sound"]
        voices += a["polyphony"]
        players.append(record(index, a["id"], a["autoplay"], a["polyphony"], a["bus"], a["volume"],
                              a["pitch"], a.get("unit", 0), a.get("max_distance", 0),
                              a.get("attenuation", 3), a.get("max_db", 0)))
    size, crc = project.data["sound_bank"]
    listeners = [str(i) for i, n in enumerate(project.defs, 1) if n.get("listener")]
    buses = project.data.get("buses") or [dict(name="Master", send=-1, gain=1, mute=False)]
    return "\n".join([
        "struct SoundBus { const char *name; int send; float gain; bool muted; };",
        "SoundBus buses[]={" + ",".join(
            "{" + quote(b["name"]) + "," + record(b["send"], b["gain"], b["mute"])[1:] for b in buses
        ) + "};",
        f"constexpr int busCount={len(buses)};",
        f"constexpr unsigned bankSize={size}, bankCRC={crc}u;",
        "constexpr int16_t soundPCM[]={" + ",".join(map(str, DECODE)) + "};",
        "struct SoundClip { int offset,count,repeat,mode; float pitch,db; };",
        "constexpr SoundClip soundClips[]={" + ",".join(clips) + "};",
        "struct SoundChoice { int clip; float weight; };",
        "constexpr SoundChoice soundChoices[]={" + (",".join(choices) or "{}") + "};",
        "struct SoundPlayer { int def,stream,autoplay,limit,bus; float db,pitch,unit,distance; int model; float maxDb; };",
        "constexpr SoundPlayer soundPlayers[]={" + ",".join(players) + "};",
        "constexpr int soundListeners[]={" + ",".join(listeners or ["-1"]) + "};",
        f"constexpr int voiceCount={max(8,min(voices*2,64))};",
    ])

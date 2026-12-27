<h1 align="center">
  <a href="docs/brand/"><img src="docs/brand/c3d-logo.svg" alt="C3D · Celer 3D Engine" width="500"></a>
</h1>

**English** · [Português (Brasil)](README.pt-BR.md) · [Engine guide](docs/guide.md) · [Roadmap](ROADMAP.md)

C3D is a small C++17 software renderer for embedded 3D games. It runs on the **ESP32-S31** through [CelerOS](https://github.com/Celer-Brasil/CelerOS) and renders to an in-memory framebuffer on Linux. An ES5 API lets games control cameras, lights, animated meshes and collisions.

| Salmoura · fixed camera | Visor 3D · GLB model |
| --- | --- |
| ![Dalva walking behind the generator in the engine room](docs/images/s31-salmoura.png) | ![Eagle with the frame and triangle counters visible](docs/images/s31-aguia.png) |

Both screenshots come from the Guition S31. Salmoura draws characters over a baked color image and depth map. Visor 3D uses a free camera and its own GLB loader. [See the full-screen ship](docs/images/s31-caravela.png).

## Render your first scene

On Linux, install a C++17 compiler, CMake 3.20+, Python 3.10+ with venv, Node.js 18+ and the LZ4 runtime (`liblz4-1` on Ubuntu). Run these commands from the repository root.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cmake -S . -B build/desktop -DPython3_EXECUTABLE="$(command -v python)" -DCMAKE_BUILD_TYPE=Release
cmake --build build/desktop --parallel
ctest --test-dir build/desktop --output-on-failure
```

Open **`build/desktop/livre.ppm`** to see the first frame. The Orbit test generates two articulated meshes locally and compares incremental rendering with a full redraw for 400 frames. You can run it again with `build/desktop/c3d_orbit build/desktop/orbit`. No board or game files are needed.

<img src="docs/images/orbit.png" width="480" alt="Orbit preview with four amber and cyan beacons rendered on Linux">

## What runs today

- **Rasterization** with a depth buffer, near-plane clipping, RGB565 color, 16 × 8 dirty tiles and optional dual-core rendering.
- **Lighting** with ambient light, six point lights per scene, fog and ground shadows.
- **Animation** with rigid bone hierarchies, interpolated clips, crossfades and attached props.
- **Tools** for importing a subset of glTF 2.0, generating meshes, baking rooms in Blender and packing color and depth with LZ4.

In an early S31 test, a free camera with about 1,900 visible triangles reached **43.7 FPS at 640 × 480** and **23.1 FPS at 800 × 600**. These are single runs with a 320 MHz CPU and a 46.4 Hz panel configuration. [Measurements and limits](docs/guide.md#measurements).

## Build for CelerOS

With the ESP-IDF RISC-V toolchain installed and a CelerOS checkout, run
`bash platforms/celeros/build.sh /path/to/CelerOS`. This creates and checks **`build/Orbit/`**. The board needs the [experimental CLRN profile](https://github.com/Celer-Brasil/CelerOS/blob/main/boards/guition-s31/README.md#experimental-clrn-loader-from-microsd-or-littlefs). Only use trusted code, packs and storage on a bench board. Native code runs with privileges. Standard firmware disables the loader.

See the [Orbit app](examples/orbit/main.js), [C++ entry point](engine.cpp), [JavaScript binding](c3d.js) and [contribution guide](CONTRIBUTING.md).

## License

C3D originated in CelerOS. The engine and the bundled CelerOS ABI headers are distributed under the [GNU GPL v3](LICENSE).

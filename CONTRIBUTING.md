# Contributing to C3D

Start with the [desktop build](README.md#render-your-first-scene). Run the suite before opening a pull request. A hardware report should include the board, clock settings, scene, viewport and duration. Label desktop results separately.

## Source map

- [engine.cpp](engine.cpp) is the single translation unit for CelerOS native modules. It owns the command interface and frame scheduling. The order of exported CLRN entries is part of the JavaScript contract.
- [core](core) contains the math, state and binary layouts, room decoder, projection, animation, geometry and rasterization stages. Keep the hot path allocation-free.
- [platforms/celeros](platforms/celeros) includes the CIO1 and VID1 ABI definitions with optional SWP1 flags. These headers came from CelerOS. Check both presentation paths when updating them.
- [platforms/desktop](platforms/desktop) implements a two-buffer target. Include [host.h](host.h) in one translation unit for desktop tests. CMake consumers can use `add_subdirectory` and link to `C3D::c3d`.
- [c3d.js](c3d.js) targets Duktape ES5. The Python packers and the root include paths are also consumed by CelerOS projects.

## Tests

Use a fresh build directory for sanitizer runs. In the activated Python environment, run the following commands.

```sh
cmake -S . -B build/san -DPython3_EXECUTABLE="$(command -v python)" \
  -DCMAKE_CXX_FLAGS="-O1 -g -Wall -Wextra -fsanitize=address,undefined -fno-sanitize-recover=all"
cmake --build build/san --parallel
ctest --test-dir build/san --output-on-failure
```

Only submit assets you have permission to redistribute under the project license. Keep build outputs and local game assets outside Git. For a version change, update CMake, the JS module and the Orbit manifest together.

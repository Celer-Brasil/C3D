# C3D roadmap

These are proposals for future work. See the [current feature set](README.md#what-runs-today) and [bench measurements](docs/guide.md#measurements) for the baseline.

| Area | First experiment | What to verify |
| --- | --- | --- |
| Lighting | Directional light and a spotlight with a soft edge | Compare a static scene with and without lights, including cycles per vertex |
| Animation | Import translation and rotation tracks from glTF | Check looping, joint order, clip transitions and the size of a baked clip |
| Inverse kinematics | Two-bone leg solver with a bend target, then FABRIK for longer chains | Foot placement, unreachable targets, joint limits and solver time per character |
| Materials | Optional texture coordinates and nearest-neighbor RGB565 sampling | Track PSRAM traffic, visual seams and the cost of an untextured scene |
| Visibility | Per-object LOD and frustum bounds | Avoid visible jumps and count triangles saved per camera |
| Tools | Frame profiler and interactive desktop viewer | Replay the same inputs on desktop and board |
| Platforms | Separate plain ESP-IDF backend | Validate one scene without the CLRN loader and document the memory budget |

Keep new costs optional. Record the viewport, timing, memory and asset sizes for each experiment. Keep a reference image and verify incremental rendering against full redraws.

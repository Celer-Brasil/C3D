# C3D roadmap

These are proposals for future work. See the [current feature set](README.md#what-runs-today) and [bench measurements](docs/guide.md#measurements) for the baseline.

| Area | First experiment | What to verify |
| --- | --- | --- |
| Lighting | Profile directional and spot lights on the S31 | Compare a static scene with and without lights, including cycles per vertex |
| Animation | Suggest a sample rate from measured error on imported curves | Compare exported clip size, angular error and root drift |
| Inverse kinematics | Two-bone leg solver with a bend target, then FABRIK for longer chains | Foot placement, unreachable targets, joint limits and solver time per character |
| Materials | Compare per-triangle mipmaps with level selection per eight-pixel span | Measure S31 render time and transitions on long surfaces |
| Visibility | Extend per-object LOD to multiple distance bands | Check transitions during zoom and measure the extra model memory |
| Tools | Frame profiler and interactive desktop viewer | Replay the same inputs on desktop and board |
| Platforms | Separate plain ESP-IDF backend | Validate one scene without the CLRN loader and document the memory budget |

Keep new costs optional. Record the viewport, timing, memory and asset sizes for each experiment. Keep a reference image and verify incremental rendering against full redraws.

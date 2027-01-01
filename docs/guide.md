# C3D engine guide

For current S31 games use the [APP1 exporter](godot-native-app.md) or the [native Orbit example](../examples/orbit/main.cpp). This guide includes the original JavaScript bindings for legacy integrations and host tests. They are excluded from S31 exports.

[Português (Brasil)](guide.pt-BR.md)

## A free camera on CelerOS

The [Orbit example](../examples/orbit/main.js) runs this kind of scene. Call `System.setNativeCanvas(true)` first. Package the binding, native module, model index and model data in the same app directory. Close the scene when you leave.

```js
var C3D = require("c3d");
System.setNativeCanvas(true);
var scene = C3D.open({dir: System.appDir(), pack: "models", x: 112, y: 0, w: 800, h: 600});
try {
    scene.sky(0x10213e, 0x78c8da);
    scene.ambient(0x808ca8);
    scene.light(0, {at: [2, -3, 4], color: 0xffe0b0, power: 9});
    scene.spawn("amber", {clip: "spin", shadow: 0.35});
    scene.camera([3, -2, 2], [0, 0, 0.9], 0.9);
    scene.frame(16);
} finally {
    scene.close();
}
```

Use meters, degrees, milliseconds and `0xRRGGBB` colors. Z points up. A zero yaw faces +X and positive yaw turns toward +Y. For animation, call `frame(dt)` once per frame with the elapsed milliseconds. Update `c3d.bin` and `c3d.js` together.

| Method | Purpose |
| --- | --- |
| `room(name)`, `view(i)`, `viewAt(x, y)` | Load a baked room and select a camera using floor zones |
| `sky(top, bottom)`, `camera(eye, target, focal)`, `fog(rgb, far)` | Switch to a free camera, aim it and set distance fog |
| `ambient(rgb)`, `light(i, options)`, `fade(k)` | Ambient illumination, six slots for point lights, directional lights or spotlights and a global fade |
| `spawn(name, options)`, `clear()`, `only(object)` | Manage up to 24 objects |
| `slide(x, y, radius)`, `clearLine(x0,y0,x1,y1)`, `solids(rectangles)` | Circle and segment queries against up to 96 floor rectangles within ±32 m |
| `stats()` | Visible triangle count, dirty tiles, dropped triangles and cycle counters |

Objects support movement, rotation, scale, clip playback and attachments. Spawn a parent before attaching a child to one of its bones. The parent must occupy a lower slot. Replaying the same clip continues playback unless you request a restart.

## Lights, clips and gestures

```js
scene.light(0, {type: "directional", direction: [-1, 2, -2], color: 0xffe0b0, power: 1.2});
scene.light(1, {type: "spot", at: [3, 2, 3], direction: [-1.5, -2, -2],
                inner: 10, outer: 24, color: 0xff9955, power: 14});
var beacon = scene.spawn("ice");
beacon.play("spin", {mode: "pingpong", speed: 0.5}).seek(500);
var camera = require("orbit")(scene, {target: [0, 0, 0.45], distance: 5.1, pitch: 19, focal: 0.9});
// Inside the loop, read touch once per frame
var tapped = camera.update(System.getTouches(), dt);
scene.frame(dt);
```

- Use slots 0 through 5. Omit `type` for a point light or pass `null` to clear a slot. The direction is the path of light rays in world space. Directional lights have constant intensity over distance. Spotlights fade smoothly between `inner` and `outer`, measured from the axis in degrees. The outer angle ranges from 1 to 90 and the inner angle from zero to the outer angle. Defaults are 21 and 30 degrees. Per-vertex lighting can miss narrow beams on large faces.
- `play` accepts `once`, `repeat`, `pingpong` and `default` (packed mode). Pause with `speed: 0` and resume with `speed: 1`. `elapsed()` reports accumulated clip time accounting for speed and the 200 ms frame cap. Use `seek(ms)` to scrub or `finish()` to select the last pose in once mode.
- Include [orbit.js](../orbit.js) for one-finger orbit and pinch zoom. `update` returns true on release after a short tap. Orbit uses it to exit. Configure `minDistance`, `maxDistance`, `minPitch` in degrees and `autoRotate` in degrees per second. The example requests 512 KiB of PSRAM with a [free-camera build](../examples/orbit/core.cpp). For baked backgrounds, compile `engine.cpp` with the room dimensions.

## Visibility and level of detail

The main and reflection cameras each test object bounding spheres before splitting geometry between cores. Objects with shaders skip this test because their vertices can move. Rebuild packs with the current `modelkit.py` to include the reach of bone chains.

Define `C3D_LOD` when compiling the module and include a simpler mesh in the pack. In Orbit, `tower.lod("amberFar", 28, 3)` switches below 28 internal pixels per model meter and restores full detail at 31. The margin prevents flicker near the threshold. Scale includes parent transforms. The threshold takes integers from 1 to 4095 and the margin from 0 to 127 (default 2). Call `tower.lod(null)` to disable it.

The alternate mesh must have fewer faces and retain the names and indices of the bones it uses. Animation stays on the original rig. An explicit `reflectionMesh` takes precedence in reflections. For the main view, `g.stats()` reports objects using the simpler mesh (`lodObjects`), input faces avoided (`savedFaces`) and objects outside the frustum (`culled`).

`C3D_MAX_VERTICES` defaults to 2048 per mesh. Orbit reserves 256 vertices per mesh and uses `C3D_MAX_TRIANGLES=2048`. The module rejects packs that exceed the vertex limit when opening them.

## Fixed-camera lantern

`C3D_LANTERN` lights the background in real time from a bone, with shadows cast by the room solids. It needs a background with a palette and depth. Light uses an 8 × 8 pixel grid and 32 palette levels.

```js
g.torch(hero, { bone: "head", power: 1, inner: 13, outer: 31, reach: 11,
                ahead: 0.16, up: 0.14, pitch: -15, glow: 0.27, radius: 1.3 });
g.torchFlash(0.8);     // short flash, 0 turns it off
g.night(0.85, 0.625);  // darkness and lamp energy; null uses the raw palette
```

- `g.torch(null)` turns the lantern off. Angles are in degrees and distances in metres.
- Only blocks whose light changed are redrawn. Changing `g.night` redraws the whole screen. Repeating a value is free.
- Half of the grid is evaluated per frame while only the pose changes. `C3D_LANTERN_WAIT` (12) and `C3D_LANTERN_STEP` (36) set the queue length and the smallest step applied at once. The queue stops when `ms` is zero.
- During a sudden turn the beam moves every `C3D_LANTERN_SWEEP` (3) frames instead of repainting the whole sweep each frame. It catches up as soon as the turn slows down.
- `C3D_PIPELINE` returns to the app while SWP1 buffers are swapped. It needs firmware built with `CONFIG_CELEROS_NATIVE_JOBS`. Elsewhere the wait stays inside `nativeScreen`.
- Halo height is relative to the root bone, not to the floor.

## Native shaders

Define `C3D_SHADERS` before including `engine.cpp` or `host.h`. CelerOS runs both stages on the CPU. JavaScript selects a program and sends uniforms. The native module contains the compiled C++ code. [Orbit](../examples/orbit/core.cpp) also enables `C3D_SKY_HORIZON` to end the sky gradient at the free camera's horizon.

### Water

Start with a [subdivided XY grid](../examples/orbit/models.py) with Z up. Concentrate vertices where waves meet other objects. Orbit’s grid extends 63 m in each direction on desktop and 8 m in the compact S31 pack. Wave height stays in world meters.

```js
var sea = g.spawn("sea", {z: 0.075, scale: 4}).shader("water", {
    color: 0x041d49, accent: 0x039db2, speed: 1,
    height: 0.055, frequency: 1, foam: 1, detail: 1
});
sea.uniform("height", 0.08);
sea.uniform("detail", 0);
```

The example shows the defaults. `color` and `accent` are 24-bit RGB for deep water and crests. `height` ranges from 0 to 1 m, `frequency` from 0.05 to 8 and `foam` from 0 to 2. Foam uses the `shadow` radius of nearby objects to estimate contact. The first active directional light above the plane supplies specular highlights. Water is opaque and approximates sky reflections.

Set `detail: 0` to skip two samples per pixel while retaining geometric waves. Set it to 1 to restore fine ripples. `uniform` preserves program time. `speed` ranges from 0 to 16 with zero pausing the effect. Calling `shader` again resets time and uniforms. `shader(null)` restores the original material. `g.stats().shaded` counts triangles with shaders after clipping. Selecting a program absent from the native module throws a JS exception.

### Reflections and touch ripples

In [Orbit](../examples/orbit/main.js), hold one finger still for 350 ms to create a wave. Drag to orbit, pinch to zoom and tap briefly to exit. The controller calls `onHold(x, y)` once per press. A second finger or movement beyond eight pixels cancels the hold.

```js
sea.reflection(0.65);
function touch(x, y) {
    var point = g.plane(x, y, sea.z);
    if (point) sea.ripple(point.x, point.y, 0.11);
}
```

- After the first frame, `g.plane(x,y,z)` projects a screen pixel onto a horizontal plane at height `z` in meters. It accounts for the last viewport origin, cropping and 2× scaling. Call it before moving the camera. It returns `{x,y}` at 1/512 m resolution or `null` outside the viewport, behind the near plane, for parallel rays or outside the ±32 m range. It tests an infinite plane and ignores occlusion and mesh boundaries.
- `ripple(x,y,height)` takes world positions from −32 to just under 32 m in 1/64 m steps. Height ranges from 0.001 to 0.255 m and defaults to 0.08 m. The scene shares four pulses. When full, the next pulse replaces the one with the greatest age. Waves modify height and normal for two seconds of shader time. A denser grid resolves the effect better.
- For object reflections, compile with `C3D_SHADERS` and `C3D_REFLECTIONS`. `reflection(k)` accepts 0 to 1 in 32 intervals. Zero disables reflection for this object. The last surface enabled receives the scene's single mirror at the horizontal mesh root height. Changing the shader or removing the object clears its mirror and ripples.
- The free camera reflects ordinary materials above water with lighting and textures. Clipping removes submerged geometry. The mirror excludes floor shadows, objects with shaders, baked backgrounds and objects hidden by `g.only`. Use `g.only([model, water])` for an isolated reflective preview and `g.only(null)` to restore all objects. The auxiliary view uses a quarter of each dimension and reuses the pose, batches and strip depth buffer. `g.stats()` reports its triangles (`reflected`), drops (`reflectionDrops`) and cycles (`reflectionCycles`) separately. Geometry and total cycles already include this work.

### App programs

```cpp
#define C3D_SHADERS
#define C3D_SHADER_FILE "examples/shaders/bands.inc"
#include "engine.cpp"
```

Build the module with the [animated bands example](../examples/shaders/bands.inc) and call `tower.shader(16, {u0: 0.03, u1: 4, color: 0x203954, accent: 0xffbb42})`. The include path is relative to `engine.cpp`. The file runs inside the `c3d` namespace.

- `appShader(id)` accepts supported IDs from 16 to 255. Each object has `color`, `accent`, `speed` and four scalars `u0` through `u3` in the range ±8192, available as `p.u[0..3]`. Scalars use 0.001 increments. `p.time` runs in seconds and wraps every 32 seconds. Frame steps are capped at 200 ms before applying speed.
- `appVertex(s,p,world,normal)` receives the posed world position and unit world normal. It can displace `world` before projection. Return three values in a `Vec`, clamped to ±8192. Clipping preserves their sign and interpolation is linear in screen space.
- `appFragment(s,p,x,y,attr)` receives interpolated values after the depth test. Return RGB565 in native byte order. Programs replace the material, including texture, lighting and fog. Apply `s.fade` when computing color. Both cores may run these functions concurrently. Avoid allocations and shared mutable state.

With `C3D_WATER_PERSPECTIVE`, detailed water projects wave coordinates onto the mean horizontal water plane and caches perspective terms per scanline. Depth and lighting follow the displaced surface. When projection fails or the camera rolls, the shader uses interpolated triangle coordinates.

Shaders reserve 4 KiB for ripples, 12 KiB for palettes and about 1 KiB for uniforms and counters. Reflections add a 75 KiB RGB565 buffer plus counters and coverage masks. Orbit on S31 uses a 406,144-byte arena and 29,968 bytes of models within 512 KiB. Omitting `C3D_SHADERS` removes the extra storage.

## Assets

- [modelkit.py](../modelkit.py) writes little-endian C3M1 or C3M2 packs. Each mesh supports 24 bones and 2,048 vertices. Each vertex belongs to one bone. [Orbit](../examples/orbit/models.py) shows how to add a looping clip and export the JS index.
- [gltf.py](../gltf.py) imports triangulated GLB or glTF 2.0 files offline. Apply transforms before exporting. Use one mesh per file, named joints and one rigid joint per face. The importer converts Y-up to Z-up. Animated scale, mixed weights and morph targets are unsupported.
- Call `load_mesh("actor.glb", animation_fps=15)` to sample `LINEAR` and `CUBICSPLINE` joint rotation and root translation at 1–120 Hz. Animate the mesh node itself for an unskinned model. The importer evaluates [glTF cubic splines](https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html#interpolation-cubic) offline. It scales the tangents by the interval in seconds and normalizes sampled rotations. A clip can mix linear and cubic tracks. `STEP` is unsupported. The device interpolates quantized angles and offsets. Imported clips play once by default. Each clip takes 16 bytes plus `6 × (bones + 1)` bytes per sample, padded to a four-byte boundary. A mesh holds up to 256 clips. Omit `animation_fps` to ignore animation tracks and author clips with `Mesh.clip`.
- [bake.py](../bake.py) runs inside Blender with Cycles. It produces color and depth per camera. [packroom.py](../packroom.py) quantizes the colors, encodes depth differences and compresses both with LZ4 into C3R1. See the [synthetic room test](../tests/room.py) for the input format.

### RGB565 textures

Define `C3D_TEXTURE_TRIS` before including `engine.cpp` or `host.h`, as in [Orbit](../examples/orbit/core.cpp). An even budget of 256 reserves 128 mappings per core at 40 bytes each on the S31, or 10 KiB total. The limit applies after clipping and cannot exceed `C3D_MAX_TRIANGLES`. Builds without this option reserve no mapping storage and display base colors.

```python
from pathlib import Path
from gltf import load_mesh
from modelkit import write_pack

beacon = load_mesh("beacon.glb", texture_size=128, mipmaps=3)
meshes = write_pack(Path("models.bin"), {"beacon": beacon})
```

- The offline importer reads opaque `baseColorTexture` images from GLB buffer views, local files or base64 data URIs. It accepts PNG and JPEG. Set the maximum side to 1–512 pixels. The converter preserves aspect ratio and skips textures if you omit `texture_size`. Use `REPEAT` or `CLAMP_TO_EDGE` per axis. Mirrored wrapping, texture transforms and transparency are unsupported.
- For procedural meshes pass `uv=coords, texture=texture565(image)` to `Mesh.add`. Supply one UV pair per input vertex, with the origin at the top left. Split vertices at seams. Signed UVs have a step of 1/2048 and range from −16 to 15.9995. Textures modulate the lit face color before fog. The renderer samples the nearest texel with perspective correction every eight pixels, switching to per-pixel correction for steep depth gradients.
- Set `mipmaps` on `load_mesh` or `texture565` to request 0–9 extra levels (default 0). The packer halves each dimension down to 1, averaging colors before RGB565 conversion. Each additional level costs 8 bytes plus two bytes per texel and four-byte alignment. The base image stays first, so builds without mipmaps can still sample it.
- Define `C3D_MIPMAPS` alongside `C3D_TEXTURE_TRIS` to enable filtering. Each clipped triangle selects one level from the perspective-correct UV gradients at its center. The renderer steps down while at least two texels span an internal pixel. This reduces shimmer when zoomed out, but fine patterns can look softer. `scene.mipmaps(false)` restores base-level sampling. Pass `true` to re-enable. The call returns false if unsupported. `scene.stats().mipmapped` counts main-view triangles assigned a smaller level.
- Packs without textures stay C3M1. C3M2 adds four bytes per vertex of a textured mesh. Up to 31 distinct textures share one table per pack. Allow 12 bytes per image plus two bytes per texel and padding to a four-byte boundary. Orbit shares one 64 × 64 image across four towers. Its compact pack is 29,968 bytes and the app requests 512 KiB of scratch memory.
- `scene.textures(false)` displays base colors. Pass `true` to restore textures. The method returns false if the build lacks texture support. Check `scene.stats().textured` and `textureFallback` for mappings used and faces drawn in base color because the budget ran out. These faces remain visible and do not count as dropped triangles.

Run `build/desktop/c3d_orbit build/desktop/orbit --bench` after a Release build. On an i7-12650H at 800 × 600, medians across three runs were 0.431 ms/frame without textures and 0.644 ms/frame with textures. Adding the sea to the textured towers took the frame to 1.649 ms with `detail: 0`, 2.146 ms with `detail: 1` and 2.575 ms with detail and reflections. Each pass used 30 warm-up frames and 600 timed frames. This test excludes panel presentation.

## Memory and presentation

`open({kb: 3328, ...})` requests a contiguous PSRAM block for the engine, model data and the largest room. Pick the smallest block that holds all three. Only load trusted packs generated for this engine. The native reader relies on offsets supplied by the asset pipeline.

The viewport must fit within 1024 × 600 and the width must be a multiple of 16. Fixed backgrounds default to 800 × 600. Define both `C3D_BG_WIDTH` and `C3D_BG_HEIGHT` before including `engine.cpp` or `host.h` to shrink these buffers. A 704 × 528 background saves 324,864 bytes. Use the same resolution for baking, packing and the app.

The CelerOS build script requests synchronized swapping when the SDK provides `--swap`. A retained buffer contains the image from two frames ago. When the target changes or retention is lost the engine repaints the entire viewport. The JS binding calls `System.present()` on the older path.

## Measurements

### Orbit 0.9.0 with mipmaps

In the installed app at the default 6° pitch and 5.1 m distance, the S31 panel reported **2,994 frames in 64.662 seconds (46.30 FPS)** over 3,000 refreshes with no timeouts or underruns. The app reported 4× scaling throughout.

The four towers share a 64 × 64 wall texture and three smaller levels (32 × 32, 16 × 16 and 8 × 8). These add 2,712 bytes to the model pack. The S31 module grew by 792 bytes. The arena still occupies 406,144 bytes. The image is softer at a distance. In the desktop checkerboard test, shifting the panel by half a pixel changed all 576 pixels in the sample without filtering and none with filtering.

On the 320 MHz Guition S31, two passes through each view reversed the filter order. Each case ran 12 warm-up frames and measured a full revolution in 108 frames at a fixed scale, with 25 ms of simulated animation per frame. FPS includes presentation. Core time excludes it.

| View at 1024 × 600 | Scale | Core time without mipmaps | Core time with mipmaps | FPS with mipmaps |
| --- | --- | --- | --- | --- |
| 6°, 5.1 m | 4× | 15.63–16.36 ms | 15.51–15.53 ms | 46.39 |
| 45°, 5.1 m | 8× | 17.06–17.07 ms | 16.94–17.00 ms | 46.39 |
| 6°, 3 m | 6× | 16.37–16.39 ms | 16.28–16.32 ms | 46.39 |
| 6°, 9 m | 4× | 14.06 ms | 13.97–14.08 ms | 45.55–46.39 |

### Full-screen Orbit 0.8.0

The installed Orbit app presented **2,994 frames in 64.661 seconds (46.30 FPS)** at the default 6° pitch and 5.1 m distance. The RGB panel recorded 3,000 refreshes with no timeouts or underruns. The app reported 4× scaling throughout the run.

On a 320 MHz Guition S31, the same 1024 × 600 scene ran twice with automatic rotation at 28°/s. One run used adaptive resolution and the other kept 4× scaling. Each stop allowed 24 warm-up frames and timed the next 120 frames including presentation. The test queried statistics once per stop. Both visits to 45° gave the same result.

| Pitch | Distance | Fixed 4× | Adaptive | Scale used |
| --- | --- | --- | --- | --- |
| 6° | 5.1 m | 46.39 FPS | 46.01 FPS | 4× |
| 19° | 5.1 m | 46.40 FPS | 46.39 FPS | 4× |
| 45° | 5.1 m | 23.20 FPS | 46.01 FPS | 8× |
| 85° | 5.1 m | 23.20 FPS | 23.20 FPS | 8× |
| 6° | 3 m | 45.63 FPS | 46.39 FPS | 6× |

The adaptive run returned to 4× at the initial view. At 8× the engine draws 128 × 75 pixels, making edges visibly coarser. At 85° this loss of detail yielded no frame rate gain. Set `maxScale` to 6 for a sharper image or disable adaptation to keep the original resolution.

### Full-screen Orbit 0.7.0

On a 320 MHz Guition S31, the SD app presented **2,995 frames in 64.661 s (46.32 FPS)** over 3,000 panel refreshes with no timeouts or underruns. Automatic rotation runs at 28°/s with 6° pitch and 5.1 m distance. The 256 × 150 target scales 4× to 1024 × 600. The reservation fell from 1,024 to 512 KiB. Water uses 200 triangles instead of 288 and each distant tower uses 99 faces instead of 154.

The short tests described below with LOD and no impulses measured 45.63 FPS at 6°, 44.88 at 19° and 23.19 at 45°. At 6° and 9 m, LOD saved 220 faces per frame and reduced mean core time from 14.59 to 13.87 ms. At 19° and 5.1 m, core time fell from 17.53 to 17.19 ms while frame rate went from 46.37 to 44.88 FPS. Synchronized presentation and frame time variation affect these short runs. All 12 runs stayed within geometry, reflection and texture budgets.

### Full-screen Orbit 0.6.0

On a 320 MHz Guition S31, the SD app presented **2,995 frames in 64.662 s (46.32 FPS)** during automatic rotation at 28°/s, 6° pitch and 5.1 m distance. The RGB panel counted 3,000 refreshes with no timeouts or underruns. The app keeps the display awake while running. To reproduce, run `bash platforms/celeros/build.sh /path/to/CelerOS`, install `build/Orbit` and divide the change in `trocas` by the elapsed seconds between two `RGB vsync` log entries. The app also reports FPS every four seconds.

The 1024 × 600 output uses a 256 × 150 render target. The compact pack reduces the water grid and uses 32 triangles per reflected tower. Separate tests with eight warm-up frames and 60 views spaced 6° apart measured 46.37 FPS with four water impulses at 6° pitch, 41.55 FPS at 19° without impulses and 23.19 FPS at 45° without impulses. These tests query stats every frame. More visible water or a close zoom can cost a refresh. The previous version with different framing, full meshes and reflections at 800 × 600 reached 7.82 FPS in this test without impulses.

### Earlier measurements

Early Guition S31 measurements before Salmoura 0.2, one run per scene, 320 MHz CPU and `rgb_hz=46`. A frame over roughly 21.55 ms can miss the next refresh. The desktop harness checks pixel equivalence and does not measure board throughput.

| Scene | Visible triangles | FPS |
| --- | ---: | ---: |
| Salmoura, one character | ~760 | 46.4 |
| Salmoura, two attacking creatures | ~1,300 | 43.7–46.2 |
| Salmoura, three creatures close together | ~1,700 | 23 |
| Free camera, 640 × 480 | ~1,900 | 43.7 |
| Free camera, 800 × 600 | ~1,900 | 23.1 |

### S31 rendering options

Define these in the translation unit that includes `engine.cpp`. The stock configuration keeps the 8-row strips and reserves no extra lighting or scaling storage.

- `C3D_LIGHT_CACHE_VERTS` reserves 12 bytes per vertex. Call `g.cacheLighting()` after setting lights and placing objects. It returns the number of cached objects. A single rigid bone, uniform face material, no active clip, no parent and no distance fog are required. Vertex RGB is supported. Camera motion preserves the cache. Object, fade and light changes invalidate affected entries. Rebuild after changes or continue with dynamic shading. Native importers may pass their own persistent, four-byte aligned storage to `c3d::cacheLighting(state, slot, data, bytes)` instead. A zero byte count means dynamic shading.
- `C3D_PIXEL_SCALE` enables `pixelScale` in `open` or the `frame` area for free cameras. Use 1, 2, 4, 6 or 8. The height must divide evenly. For 1×, 2×, 4× and 8× the internal width must be a multiple of 16. At 6× the output width must be a multiple of 16. A 1024 × 600 output uses 176 × 100 internally and trims 16 output pixels on each side to preserve the field of view. `plane` and `screen` use physical coordinates in the last successful viewport. Use separately from `scale2`.
- Call `g.adaptiveScale({maxScale: 8, budgetMs: 18, recoverMs: 15.5, mhz: 320})` after setting `g.pixelScale = 4`. The controller uses compatible factors from the initial value through `maxScale`. It measures native cycles before presentation at the specified CPU clock (default 320 MHz). Each frame above budget adds one point toward lower resolution. Each frame below the recovery threshold adds one toward higher resolution. Other samples subtract two from the respective score, down to zero. The thresholds are 4 and 20 points. It skips two frames at startup and after each switch. Explicit frame areas bypass adaptation. Read `g.renderScale` or `g.stats().renderScale` for the last successful frame. Call `g.adaptiveScale(null)` to resume fixed scaling.
- With `C3D_REFLECTIONS`, `obj.reflectionMesh("amberLow")` replaces geometry only during mirror capture. Use the same bone indices as the main mesh or only the root. Pass `null` to restore the original mesh.
- With `C3D_SHADERS`, `C3D_WATER_RANGE` limits horizontal free-camera water to the depth of the mesh origin plus the specified distance in meters. The first eight internal rows fade into fog. Orbit uses 2.15 m. `C3D_NO_FLOOR_SHADOWS` skips floor ellipses while keeping radii for foam.
- `C3D_STRIP_HEIGHT=4` allows the two raster buffers to use 33,280 bytes of internal SRAM (33,440 with `C3D_WATER_PERSPECTIVE`) when the VID1 extension grants it. Otherwise they stay in PSRAM. Shorter strips increase the triangle references needed. Check `stats().dropped` on tall geometry.
- XespV packs 16 pixels at a time on hart 1 after a lane-order check, and widens rows in the 2× and 4× pixel scales. Unaligned targets and other CPUs use scalar conversion. Define `C3D_NO_SIMD` for comparisons.
- `C3D_SCALE_OFFSET` enables an optional 2× bilinear PPA pass for free cameras. Set the byte offset to a dedicated 64-byte aligned region after the engine, packs and rooms. Include the region in `kb`. A 1024 × 600 target requires 307,200 bytes for 512 × 300. Round the reduced stride up to 32 pixels. Pass `scale2: true` on the area supplied to `g.frame(dt, area)`. The output width must be divisible by 32 and the height must be even. Old firmware or insufficient scratch selects native resolution. A rejected transfer uses CPU doubling for that frame.
- `g.stats()` exposes `sram`, `simd` and `scale2` from the last frame. Native return bits 16, 32 and 64 carry these flags. The paint counter includes scaling and output conversion.

### GLB viewer benchmark

Guition S31 at 320 MHz, dual core, synchronized swap, 736 × 600. Each run used four warm-up frames and 36 evenly spaced camera angles, with the same Studio material. Baseline values average two runs of Visor 3D 0.2.1. Other columns show one run per variant. Times are milliseconds per frame excluding presentation, loading and lighting precomputation. FPS includes presentation and the benchmark loop. The SRAM column also switches to four-row strips.

| Model | Baseline | Cached | Compact projection | SRAM | SIMD | FPS before → after |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Caravela | 44.36 | 39.86 | 37.74 | 34.43 | 34.45 | 16.3 → 23.2 |
| Águia | 42.83 | 37.31 | 32.84 | 32.03 | 31.53 | 17.0 → 23.2 |
| Balão | 59.01 | 54.29 | 51.88 | 51.05 | 50.35 | 15.4 → 15.5 |
| Crânio | 22.58 | 22.23 | 21.15 | 18.99 | 18.65 | 23.2 → 39.8 |

In a separate 1024 × 600 run the same four models took 34.17, 31.82, 50.38 and 18.76 ms at full detail. Rendering at 512 × 300 and scaling just the dirty rectangle took 34.62, 32.36, 53.86 and 28.57 ms. RGB565 output still needs byte conversion after the PPA. Keep native resolution as the default. Small differences between single runs may be noise. No batch overflow was observed.

## Ordered rendering for flight scenes

[Venturi](https://github.com/Celer-Brasil/CelerOS-OpenApps/tree/main/projects/Venturi) uses the native [ordered renderer](../ordered.h). Use this path for opaque scenes where the application knows the depth order. It shares C3D vectors, matrices and the CelerOS video interface. Scenes with intersecting objects can use the depth buffer in `engine.cpp`.

Keep one zero-initialized `c3d::ordered::Renderer<Width, Height>` per target. Reserve at least `Renderer<Width, Height>::bytes` bytes of persistent, aligned scratch, including CIO1 at the start. Width must be a multiple of 32. Maximum dimensions are 1024 × 600. Call `renderer.render(scratch, screen, scene, profile, clearY, clearColor)` once per frame. The returned stats report submitted triangles, cycle counts, acceleration and overflow.

Implement `void paint(Geometry& g, bool front) const` and a writable `bool ppa` on the scene. The two calls can run concurrently. Call `g.begin(w,h)`, submit distant geometry before near geometry in each list, then call `g.finish()`. Cover the whole background with nonzero RGB565 colors. Zero is reserved for untouched pixels. When `ppa` is true the device already cleared the area starting at `clearY`. Keep vertices in front of the camera and projected coordinates within ±16,000 pixels. The camera faces +Y with +Z up. `mesh` projects indexed faces and `ribbon` shares edges between adjacent pairs of triangles.

Use `g.ribbon(y0,y1,row)` for temporary arrays and `g.ribbonRef(y0,y1,row,dx)` for rigid strips such as Venturi’s clouds. The latter translates the geometry horizontally without copying it. Keep the array alive and unchanged until both rendering tasks finish and `render()` returns. Each `Geometry::Column` contains the upper and lower X coordinates and two RGB565 face colors. Sort both edges in increasing X order. Include a final column to close the strip. Its colors are ignored.

If the same row is submitted repeatedly, store it in `Geometry::PreparedRibbon<N>` with the final column included in `N`. Fill `strip.row`, call `strip.prepare()` after each geometry edit, then use `g.ribbonRef(y0,y1,strip,dx)`. The renderer reuses the nondegenerate face count for an on-screen strip. Horizontal clipping triggers a recount. Rasterization and coverage still run for each frame.

For ordered scenes, [core/water.h](../core/water.h) exposes the same wave, Fresnel and Blinn calculations used by the Water shader. `water::displace` modifies the position in place and returns a normal and a normalized wave height. Pass unit vectors to `water::reflected` and `water::specular`. The view vector points toward the eye and the light direction follows the rays. Venturi shades distant panels when the resolution changes and samples moving crests at flight time.

The [ordered test](../tests/ordered.cpp) exercises two retained buffers, clipping, SRAM, capacity limits and a scalar reference. Venturi also runs a longer route test in its own repository.

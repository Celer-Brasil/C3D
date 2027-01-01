<h1 align="center">
  <a href="docs/brand/"><img src="docs/brand/c3d-logo.svg" alt="C3D · Celer 3D Engine" width="500"></a>
</h1>

**English** · [Português (Brasil)](README.pt-BR.md) · [Engine guide](docs/guide.md) · [Roadmap](ROADMAP.md)

**Build 3D scenes in Godot 4 and run them on the ESP32-S31.** The [C3D plugin](examples/godot/README.md#english-quick-start) lets you preview a frame inside the editor and export a [CelerOS](https://github.com/Celer-Brasil/CelerOS) app for the Store or microSD. It compiles a subset of GDScript to native RISC-V code. On the board, C3D runs under the [experimental CLRN profile](#build-for-celeros) without the Godot runtime.

![Godot 4.8 showing the C3D preview of Docas, with a lighthouse, a gull and cargo on the pier](docs/images/godot-docas.png)

*C3D preview of [Docas](examples/godot/docas.tscn) on Linux. On the Guition S31, the scene averaged [46.40 FPS](examples/godot/README.md#custo-na-guition-s31) with the background cached, the player stationary and the gull and sea spray in motion.*

**[Try the Godot project](examples/godot/README.md#english-quick-start)** · [Export for the S31](#edit-a-scene-in-godot) · [Build the desktop renderer](#render-your-first-scene)

## More examples on the ESP32-S31

C3D is a C++17 software renderer. Every game exported for the S31 uses a native APP1 entry point. The compiled game logic and scene tree run without Duktape. On Linux, C3D renders to an in-memory framebuffer.

| Salmoura · fixed camera | Visor 3D · GLB model |
| --- | --- |
| ![Dalva walking behind the generator in the engine room](docs/images/s31-salmoura.png) | ![Eagle with the frame and triangle counters visible](docs/images/s31-aguia.png) |

Both screenshots come from the Guition S31. Salmoura draws characters over a baked color image and depth map. Visor 3D uses a free camera and its own GLB loader. [See the full-screen ship](docs/images/s31-caravela.png).

In [Venturi](https://github.com/Celer-Brasil/CelerOS-OpenApps/tree/main/projects/Venturi), the flight route fixes the order of the scenery. The [ordered renderer](ordered.h) takes advantage of that order to draw the valley without a depth buffer. Compare it with [Orbit](examples/orbit), where you can move the camera freely and touch the water to send ripples across the reflections.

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

Open **`build/desktop/livre.ppm`** to see the first frame. The Orbit test generates two articulated meshes and a water surface locally and compares incremental rendering with a full redraw for 400 frames. You can run it again with `build/desktop/c3d_orbit build/desktop/orbit`. No board or game files are needed.

<img src="docs/images/orbit.png" width="480" alt="Orbit preview with four amber and cyan beacons rendered on Linux">

## What runs today

- **Rasterization** with a depth buffer, near-plane clipping, RGB565 color, 16 × 8 dirty tiles and optional dual-core rendering.
- **Visibility** with frustum culling and [per-object level of detail](docs/guide.md#visibility-and-level-of-detail).
- **[Native shaders](docs/guide.md#native-shaders)** for vertices and fragments, with per-object uniforms, animated water, planar reflections, touch ripples and contact foam.
- **[RGB565 textures](docs/guide.md#rgb565-textures)** with offline PNG/JPEG conversion, optional mipmaps, perspective correction and a configurable triangle budget on the S31.
- **Lighting** with ambient light, six slots for point lights, directional lights or spotlights, fog and ground shadows.
- **Animation** with rigid bones, glTF `LINEAR` and `CUBICSPLINE` clips, crossfades, ping-pong playback and attached props.
- **Touch** with one-finger orbit, pinch zoom and a long press to create ripples in [native Orbit](examples/orbit/main.cpp).
- **Tools** for importing a subset of glTF 2.0, generating meshes, baking rooms in Blender and packing color and depth with LZ4.

Orbit 0.9.0 sustained **46.30 FPS** on the Guition S31 with mipmaps and adaptive resolution. The default view renders at 256 × 150 and fills the 1024 × 600 panel. The engine and models share 512 KiB of PSRAM. [Measurements and limits](docs/guide.md#measurements).

## Edit a scene in Godot

Run `.venv/bin/python platforms/godot/export.py /path/to/game --all build/game` for Linux, Windows, Android debug and CelerOS. [Compatibility and hardware tests](docs/godot-projects.md) cover two open-source 2D games. PC and Android use Godot templates. For the [APP1 target](docs/godot-native-app.md), GDNC and C3D compile the supported GDScript subset and scene tree to C++ for 2D and Bullet 3D games. See [PinPal Bowling](docs/godot-bowling.md) and [Cubio on the S31](docs/godot-cubio.md).

See [native themes and controls](docs/godot-ui.md) and [RigidBody Character 3D with dynamic instances](docs/godot-rigidbody.md) (guides in Portuguese).

The S31 joins that flow like any other target, with optimizations the export picks on its own. The [twenty compatibility improvements](docs/godot-compat.md) (in Portuguese) cover `--doctor`, `--devices` and `--report`, adaptive resolution, the InputMap as the S31 input bus, Panel, ProgressBar and Sprite2D frames in the 2D profile, short sound effects and XespV at the 4× scale too.

The native scene tree supports 2D projects and uses Bullet for 3D scenes. The exporter reports an incompatibility if a scene requires Box2D. See [API coverage](docs/godot-native-app.md).

[Simplify a Quaternius rig and convert animations for C3D](docs/rigging.md) in the Godot editor or on the command line (guide in Portuguese).

Try [Atol](examples/atol/README.md), an open-world Godot game with sailing, on-foot exploration, crafting, A* patrols, naval combat, a day/night cycle, dynamic shadows, water reflections, lightning and a 10,000-triangle frame budget. Run `.venv/bin/python platforms/godot/export.py examples/atol --preview` to convert a temporary copy of the project. Use `--check` to check compatibility or `--zip build/godot/Atol.zip` to build for the S31. Only import trusted projects.

The six games that tested the engine are now [complete games for the S31](docs/godot-examples.md) (guide in Portuguese), with touch controls, 1024 × 600 and on-board measurements: [Maré Alta](examples/games/mare-alta/README.md), [Pong](examples/games/pong/README.md), [Snake Godot](examples/games/snake/README.md), [Campo Minado Godot](examples/games/campo-minado/README.md), [Archipel](examples/games/archipel/README.md) and [PinPal Bowling](examples/games/pinpal/README.md) — all six are in the CelerOS Store as native APP1 packages (`main.clrn`, GDScript compiled by GDNC) and also install from the microSD.

In Godot 4.8, use **Project → Export → CelerOS S31** to export a complete
microSD ZIP. The [examples](examples/godot/README.md) include three presets
with separate entry scenes. [Docas](examples/godot/docas.tscn) combines a
GridMap, MultiMesh instances, an emissive lighthouse and two particle emitters.
The gull uses Skeleton3D, Skin and vertex colors. Eligible fixed views cache
static color and depth in 600 KiB of PSRAM. [See the S31 measurements](examples/godot/README.md#custo-na-guition-s31). The fixed camera plugin supports projects that
enable c3d_fixed/s31_export and provide a compiler accepting --s31-zip and
--store-zip. The [postcard exporter](platforms/godot/postcard.py) turns a
transparent SubViewport into opaque RGB565 spans for native panoramas.
The [cue resource](platforms/godot/addons/c3d_fixed/cue_track.gd) provides
editable sequences of numbered pulses and pauses.

Open the [Godot examples](examples/godot) in Godot 4.8. In **Project → Tools**, preview the C3D frame, compile for the Guition S31 or deploy to microSD. The Patio scene demonstrates textured GLB instances, AnimationPlayer, collisions and a small GDScript subset compiled to native code. Move the ball to the target to see how [signals and a Timer](examples/godot/README.md#programar-os-objetos) create a temporary ring and control the rotor. Stay on the marker for three seconds to enter [Cais](examples/godot/cais.tscn). Try the follow camera, a second character on patrol, a HUD and short sound effects in the same package.

### Legacy fixed-camera integrations

The ES5 adapters below remain available for projects with their own packagers and for host tests. The C3D exporter only produces APP1 for the S31.

For fixed-camera projects, the [C3D Fixed plugin](platforms/godot/addons/c3d_fixed)
draws two floor rings when you select a [target](platforms/godot/addons/c3d_fixed/target.gd)
or an exit. Adjust **Reach** for the outer limit and **Free Radius** for the
distance at which facing stops mattering. **Offset** moves the interaction
center in room coordinates (X, −Z). Overlapping targets use **Priority**
first and distance second. [Targeting](platforms/godot/addons/c3d_fixed/targeting.gd)
runs in Godot and can be compiled to ES5 with [compile_resource](platforms/godot/rules.py).

For touch boards, attach [C3DGrade](platforms/godot/addons/c3d_fixed/grid.gd)
to a Control. Set **Cells** and **Inset**, then pass the rectangle from
`Author.controls` to `areas(rect, errors)`. Each entry holds center X and Y,
width and height in pixels. The [canvas](platforms/godot/addons/c3d_fixed/canvas.gd)
provides `cursor_grade(index, dx, dy, columns, total)` to wrap within each
row and column. The ES5 compiler supports `posmod` for both directions.

Use [C3DCycle](platforms/godot/addons/c3d_fixed/cycle.gd) for repeating
zero-based channels with optional integer weights. Preview the cycle or
click its timeline in the Inspector. Pass `describe(limit, errors)` to
[cycle_at](platforms/godot/addons/c3d_fixed/cycles.gd) with elapsed milliseconds.
The [focus graph](platforms/godot/addons/c3d_fixed/focus_graph.gd) builds and
checks four-way navigation from Control rectangles. For two-way room maps,
[shortest_path](platforms/godot/addons/c3d_fixed/routes.gd) resolves ties
consistently in both directions and can exclude locked shortcuts.
The canvas provides `barra` for bounded meters. ES5 rules support `clampi`
and one-argument Array.count.

To test a saved scene on a device, set `c3d_fixed/device_preview` to a JSON
file with `name`, `packageName` and `scenes` (an array of scene paths or
directories under `res://`). The [device panel](platforms/godot/addons/c3d_fixed/device.gd)
shows the selected scene and the separate app folder. The project compiler
must handle `--scene res://path.tscn`, validate the scene and keep test saves
separate. Set **C3D → Preview Scene** on a duplicate preset to export a
debug ZIP without a connected board. Leave it empty for the full game.

For fixed-camera games, instance rigged props under `Objetos` and attach
[state_prop.gd](platforms/godot/addons/c3d_fixed/state_prop.gd) to each
instance. Select a saved flag and a non-looping clip. Call `sync(flags)` on
room entry and when flags change. The first call restores the pose.
`Author.room()` exports the scene paths and transforms in `props`. Map each
scene to its packed model name in `model` and include
[state_props.js](platforms/godot/state_props.js) in the S31 adapter.
Call `c3dStateProps(g)` once per room and pass the same flags to the
returned function. Only present keys count as active.

Set `c3d_fixed/actors` to a `PackedStringArray` of saved rig scene paths
to enable **Projeto → Ferramentas → C3D - Ensaio de animações**. Use the
[preview](platforms/godot/addons/c3d_fixed/rehearsal.gd) to orbit the actor,
step through a clip or jump to an AnimationPlayer marker. The fixed-camera
[exporter](platforms/godot/addons/c3d_fixed/author.gd) includes a timeline
for marked clips. It reports times in milliseconds and samples the local
floor position (X, −Z) of markers named after bones. Marked clips must
span a whole number of frames at the selected sample rate.

For a rehearsal prop, map the actor scene path in `c3d_fixed/props` to a
dictionary with `bone`, `scene` and an optional list of `clips`. The preview
attaches a temporary instance to the selected bone. Game code controls
attachments during play.

The [lighting adapter](platforms/godot/addons/c3d_fixed/lighting.gd) converts
spot, omni and directional lights and local attachment transforms to C3D
coordinates. The [water resource](platforms/godot/addons/c3d_fixed/water.gd)
provides a Godot preview shader and validates parameters for C3D water.
The game assigns dynamic lights to slots and applies the water uniforms.
Baked backgrounds keep their original lighting.

Edit a [short effect](platforms/godot/addons/c3d_fixed/sfx.gd) in the
Inspector to change frequency and duration, insert or remove segments and
audition the Godot and S31 versions. Call `describe(errors, label)` to
validate the 24-segment, 3-second budget and export the frequency and
duration pairs for `System.sfx`. The S31 preview uses the 16 kHz codec
profile. The game handles priority and playback.

The [shared canvas](platforms/godot/addons/c3d_fixed/canvas.gd) records
drawing commands for a Godot Control and the [S31 renderer](platforms/godot/canvas.js).
Use `anel` for circle outlines and `linhas` to wrap text by word. Set
`altura_fonte` in the preview to match the target font size in pixels.

## Build for CelerOS

With the ESP-IDF RISC-V toolchain installed and a CelerOS checkout, run
`bash platforms/celeros/build.sh /path/to/CelerOS`. This creates and checks **`build/Orbit-APP1/`**. The board needs the [experimental CLRN profile](https://github.com/Celer-Brasil/CelerOS/blob/main/boards/guition-s31/README.md#experimental-clrn-loader-from-microsd-or-littlefs). Only use trusted code, packs and storage on a bench board. Native code runs with privileges. Standard firmware disables the loader.

See the [Orbit app](examples/orbit/main.cpp), [C++ entry point](engine.cpp) and [contribution guide](CONTRIBUTING.md).

## License

C3D originated in CelerOS. The engine and the bundled CelerOS ABI headers are distributed under the [GNU GPL v3](LICENSE).

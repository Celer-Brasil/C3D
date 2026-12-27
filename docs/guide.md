# C3D engine guide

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

Use meters, degrees, milliseconds and `0xRRGGBB` colors. Z points up. A zero yaw faces +X and positive yaw turns toward +Y. For animation, call `frame(dt)` once per frame with the elapsed milliseconds. The example exits on touch.

| Method | Purpose |
| --- | --- |
| `room(name)`, `view(i)`, `viewAt(x, y)` | Load a baked room and select a camera using floor zones |
| `sky(top, bottom)`, `camera(eye, target, focal)`, `fog(rgb, far)` | Switch to a free camera, aim it and set distance fog |
| `ambient(rgb)`, `light(i, options)`, `fade(k)` | Ambient illumination, up to six point lights and a global fade |
| `spawn(name, options)`, `clear()`, `only(object)` | Manage up to 24 objects |
| `slide(x, y, radius)`, `clearLine(x0,y0,x1,y1)`, `solids(rectangles)` | Circle and segment queries against up to 96 floor rectangles within ±32 m |
| `stats()` | Visible triangle count, dirty tiles, dropped triangles and cycle counters |

Objects support movement, rotation, scale, clip playback and attachments. Spawn a parent before attaching a child to one of its bones. The parent must occupy a lower slot. Replaying the same clip continues playback unless you request a restart.

## Assets

- [modelkit.py](../modelkit.py) writes little-endian C3M1 packs. The standard format supports 24 bones and 2,048 vertices per mesh. Each vertex belongs to one bone. [Orbit](../examples/orbit/models.py) shows how to add a looping clip and export the JS index.
- [gltf.py](../gltf.py) imports triangulated GLB or glTF 2.0 files offline. Apply transforms before exporting. Use one mesh per file, named joints and one rigid joint per face. The importer converts Y-up to Z-up. Author clips with `Mesh.clip`. Textures, imported animation tracks, mixed weights and morph targets are unsupported.
- [bake.py](../bake.py) runs inside Blender with Cycles. It produces color and depth per camera. [packroom.py](../packroom.py) quantizes the colors, encodes depth differences and compresses both with LZ4 into C3R1. See the [synthetic room test](../tests/room.py) for the input format.

## Memory and presentation

`open({kb: 3328, ...})` requests a contiguous PSRAM block for the engine, model data and the largest room. Pick the smallest block that holds all three. Only load trusted packs generated for this engine. The native reader relies on offsets supplied by the asset pipeline.

The viewport must fit within 1024 × 600 and the width must be a multiple of 16. Fixed backgrounds default to 800 × 600. Define both `C3D_BG_WIDTH` and `C3D_BG_HEIGHT` before including `engine.cpp` or `host.h` to shrink these buffers. A 704 × 528 background saves 324,864 bytes. Use the same resolution for baking, packing and the app.

The CelerOS build script requests synchronized swapping when the SDK provides `--swap`. A retained buffer contains the image from two frames ago. When the target changes or retention is lost the engine repaints the entire viewport. The JS binding calls `System.present()` on the older path.

## Measurements

Early Guition S31 measurements before Salmoura 0.2, one run per scene, 320 MHz CPU and `rgb_hz=46`. A frame over roughly 21.55 ms can miss the next refresh. The desktop harness checks pixel equivalence and does not measure board throughput.

| Scene | Visible triangles | FPS |
| --- | ---: | ---: |
| Salmoura, one character | ~760 | 46.4 |
| Salmoura, two attacking creatures | ~1,300 | 43.7–46.2 |
| Salmoura, three creatures close together | ~1,700 | 23 |
| Free camera, 640 × 480 | ~1,900 | 43.7 |
| Free camera, 800 × 600 | ~1,900 | 23.1 |

// Rodar o app real. Uma trilha opcional simula o arraste no modo personagem.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const app = process.argv[2];
const trace = process.env.C3D_TOUCH_TRACE ? JSON.parse(fs.readFileSync(process.env.C3D_TOUCH_TRACE, "utf8")) : [];
assert.ok(Array.isArray(trace) && trace.length <= 3000);
if (trace.length) assert.ok(require("models").levels[0].actor >= 0, "A trilha requer CharacterBody3D");
let frames = 0, freed = false, exited = false;
global.System = {
    appDir: () => app,
    getInfo: () => ({board: "guition-s31", hasNative: true}),
    delay() {}, setNativeCanvas() {}, keepAwake() {}, fillScreen() {},
    millis: () => frames * 20,
    getTouches() {
        const point = frames === trace.length + 1 ? [0, 0] : trace[frames];
        return point ? [{id: 1, x: point[0], y: point[1]}] : [];
    },
    nativeLoad(file, kb) {
        assert.equal(kb, require("models").levels[0].kb || 1024);
        return 1;
    },
    nativeLoadFile() { return fs.statSync(path.join(app, "models.bin")).size; },
    nativeCall(h, fn, key, value) {
        if (fn === 5) {
            if (frames === 0 || frames < trace.length) console.log(-1, key, value | 0);
            return 1;
        }
        assert.equal(fn, 0);
        if (key === 0) return 896 * 1024;
        if (!frames) console.log(key, value | 0);
        return 1;
    },
    nativeScreen(h, fn, dt, scale, x, y, w, height) {
        assert.deepEqual([fn, scale, x, y, w, height], [2, 2, 0, 0, 1024, 600]);
        assert.ok(++frames <= trace.length + 2);
        return 5;
    },
    nativeFree() { freed = true; },
    exitApp() { exited = true; },
    print(message) { throw Error(message); }
};
require(path.join(app, "main.js"));
assert.ok(frames === trace.length + 2 && freed && exited);

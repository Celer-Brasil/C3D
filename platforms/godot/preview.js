// Rodar o app real. Uma trilha opcional simula o arraste no modo personagem.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const app = process.argv[2];
const trace = process.env.C3D_TOUCH_TRACE ? JSON.parse(fs.readFileSync(process.env.C3D_TOUCH_TRACE, "utf8")) : [];
assert.ok(Array.isArray(trace) && trace.length <= 10000);
if (trace.length) assert.ok(require("models").levels[0].control, "A trilha requer CharacterBody3D ou acoes de movimento");
let frames = 0, freed = false, exited = false;
let started = false;
global.System = {
    appDir: () => app,
    getInfo: () => ({board: "guition-s31", hasNative: true}),
    delay() {}, setNativeCanvas() {}, keepAwake() {}, fillScreen() {},
    millis() {
        // No replay, o primeiro gesto ocupa um passo de 20 ms como no Godot.
        if (!started) { started = true; return 0; }
        return (frames + (trace.length ? 1 : 0)) * 20;
    },
    getTouches() {
        if (frames === trace.length + 2 && require("models").levels[0].control)
            return [{id: 1}, {id: 2}];
        const point = frames === trace.length + 1 ? [0, 0] : trace[frames];
        return point ? [{id: 1, x: point[0], y: point[1]}] : [];
    },
    nativeLoad(file, kb) {
        assert.equal(kb, require("models").levels[0].kb || 1024);
        return 1;
    },
    nativeLoadFile(h, offset, file) { return fs.statSync(file).size; },
    nativeCall(h, fn, key, value) {
        if (fn === 5) {
            if (frames === 0 || frames < trace.length) console.log(-1, key, value | 0);
            return 1;
        }
        // A escala adaptativa mede os ciclos do quadro (core_get 6). O replay do
        // PC nao tem ciclos da S31: devolver 0 mantem a escala fina.
        if (fn === 1) return 0;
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
require(process.argv[3] || path.join(app, "main.js"));
assert.ok(frames === trace.length + 2 && freed && exited);

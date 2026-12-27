// Exercise the actual ES5 demo and generated pack through a recording System.
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const vm = require("node:vm");
const pack = require(path.join(process.argv[2], "models.js"));
let frames = 0, presents = 0, freed = 0, exited = 0;
const meshes = [], clips = [];
const System = global.System = {
    appDir: () => "/demo",
    getInfo: () => ({board: "guition-s31", hasNative: true}),
    setNativeCanvas: enabled => assert.equal(enabled, true),
    fillScreen() {},
    getTouch: () => ({touched: frames === 2}),
    millis: () => frames * 20,
    nativeLoad(file, kb) {
        assert.equal(file, "/demo/c3d.bin");
        assert.equal(kb, 3328);
        return 17;
    },
    nativeLoadFile(h, offset, file) {
        assert.equal(offset, 4096);
        assert.equal(file, "/demo/models.bin");
        return 1024;
    },
    nativeCall(h, fn, key, value) {
        assert.equal(h, 17);
        assert.equal(fn, 0);
        switch (key & 255) {
        case 0: return 4096;
        case 1: assert.equal(value, 4096); return 2;
        case 32: meshes.push(value); break;
        case 38: clips.push(value); break;
        }
        return 1;
    },
    nativeScreen(h, fn, dt, arg, x, y, w, height) {
        assert.deepEqual([h, fn, x, y, w, height], [17, 2, 112, 0, 800, 600]);
        return ++frames === 1 ? 5 : 1;
    },
    present: () => ++presents,
    nativeFree(h) { assert.equal(h, 17); ++freed; },
    exitApp: () => ++exited,
    print(message) { throw Error(message); }
};
const module3d = {exports: {}};
const run = file => vm.runInNewContext(fs.readFileSync(path.join(__dirname, "..", file), "utf8"),
    {System, module: module3d, require(name) {
        if (name === "c3d") return module3d.exports;
        assert.equal(name, "models");
        return pack;
    }}, {filename: file, timeout: 2000});
run("c3d.js");
assert.equal(module3d.exports.version, process.argv[3]);
assert.equal(require("../examples/orbit/app.json").version, process.argv[3]);
run("examples/orbit/main.js");
assert.deepEqual(meshes, [0, 1, 0, 1]);
assert.deepEqual(clips, [0, 0, 0, 0]);
assert.deepEqual([frames, presents, freed, exited], [2, 1, 1, 1]);

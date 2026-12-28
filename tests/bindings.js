// Exercise the actual ES5 demo and generated pack through a recording System.
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const vm = require("node:vm");
const pack = require(path.join(process.argv[2], "models.js"));
let frames = 0, presents = 0, freed = 0, exited = 0;
const meshes = [], clips = [], calls = [], awake = [];
const System = global.System = {
    appDir: () => "/demo",
    getInfo: () => ({board: "guition-s31", hasNative: true}),
    setNativeCanvas: enabled => assert.equal(enabled, true),
    keepAwake: enabled => awake.push(enabled),
    fillScreen() {},
    getTouches: () => frames === 1 ? [{id: 7, x: 512, y: 300}] : [],
    millis: () => frames * 20,
    nativeLoad(file, kb) {
        assert.equal(file, "/demo/c3d.bin");
        assert.equal(kb, frames === 0 ? 512 : 3328);
        return 17;
    },
    nativeLoadFile(h, offset, file) {
        assert.equal(offset, 4096);
        assert.equal(file, "/demo/models.bin");
        return 1024;
    },
    nativeCall(h, fn, key, value) {
        assert.equal(h, 17);
        calls.push([key, value]);
        if (fn === 1 && key === 9) return 2000;
        assert.equal(fn, 0);
        switch (key & 255) {
        case 0: return 4096;
        case 1: assert.equal(value, 4096); return Object.keys(pack.meshes).length;
        case 32: meshes.push(value); break;
        case 38: clips.push(value); break;
        }
        return 1;
    },
    nativeScreen(h, fn, dt, arg, x, y, w, height) {
        assert.deepEqual([h, fn, arg, x, y, w, height], [17, 2, 4, 0, 0, 1024, 600]);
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
        if (name === "orbit") return require("../orbit");
        assert.equal(name, "models");
        return pack;
    }}, {filename: file, timeout: 2000});
run("c3d.js");
assert.equal(module3d.exports.version, process.argv[3]);
assert.equal(require("../examples/orbit/app.json").version, process.argv[3]);
run("examples/orbit/main.js");
assert.deepEqual(awake, [true,false]);
assert.deepEqual(calls.filter(([k]) => (k & 255) === 59),
    [5,6,5,6].map((id,i) => [59 | (i<<8), id | (28<<12) | (3<<24)]));
assert.deepEqual(calls.filter(([k]) => (k & 255) === 58), [[58,3],[314,4],[570,3],[826,4]]);
assert.deepEqual(meshes, [0, 1, 0, 1, 2]);
assert.deepEqual(calls.filter(([k]) => (k & 255) === 56), [[1080,650]]);
assert.deepEqual(calls.filter(([k]) => (k & 255) >= 48 && (k & 255) <= 55),
    [[1072,1],[1076,55],[1077,1000],[1078,1000]]);
assert.deepEqual(clips, [0, 0, 0, 0]);
assert.deepEqual([frames, presents, freed, exited], [2, 1, 1, 1]);
assert.deepEqual(calls.filter(([k]) => (k & 255) === 26), [[26,1],[282,2]]);
assert.deepEqual(calls.filter(([k]) => (k & 255) === 46).map(c => c[1]), [2,3,2,3]);

// Changing finger IDs and lifting one finger after a pinch must not jump or exit.
let eye;
const orbit = require("../orbit")({w:800,h:600,camera: v => { eye = v.slice(); }},
    {distance: 4, minDistance: 2, maxDistance: 6});
const drag = (...points) => orbit.update(points.map(([id,x,y]) => ({id,x,y})), 20);
drag([0,0,0]);
assert.deepEqual(eye, [4,0,0]);
drag([0,400,600]);
assert.equal(orbit.yaw,-90);
assert.equal(orbit.pitch,85);
drag([0,0,0],[1,40,0]);
drag([0,0,0],[1,200,0]);
assert.equal(orbit.distance,2);
drag([0,0,0],[1,10,0]);
assert.equal(orbit.distance,6);
drag([1,80,0]);
drag([2,0,0]);
assert.equal(orbit.yaw,-90);
assert.equal(drag(),false);
const low = require("../orbit")({camera() {}}, {pitch:-25, minPitch:6});
low.update([], 0);
assert.equal(low.pitch,6);
assert.throws(() => require("../orbit")({}, {minPitch:90}));
const holds = [];
const held = require("../orbit")({w:800,h:600,camera() {}}, {onHold:(x,y) => holds.push([x,y])});
const finger = {id:3,x:411,y:125};
held.update([finger],0);
held.update([finger],349);
assert.equal(holds.length,0);
held.update([finger],1);
held.update([finger],500);
assert.equal(held.update([],1),false);
held.update([finger],0);
held.update([{...finger,x:440}],400);
held.update([finger,{...finger,id:2}],400);
assert.deepEqual(holds,[[411,125]]);

// Exercise the optional flags without requiring an accelerated host.
const engine = module3d.exports.open({dir: "/demo", pack: "models"});
assert.ok(engine.textures(false) && engine.textures(true));
assert.deepEqual(calls.slice(-2), [[47,0],[47,1]]);
assert.ok(engine.mipmaps(false) && engine.mipmaps(true));
assert.deepEqual(calls.slice(-2), [[68,0],[68,1]]);
const tower = engine.spawn("amber");
const companion = engine.spawn("sea", {slot:23});
engine.only([tower,companion]);
engine.only([]);
engine.only(tower);
engine.only(null);
assert.deepEqual(calls.slice(-4),[[69,1|(1<<23)],[69,0],[62,0],[62,-1]]);
companion.remove();
assert.throws(() => engine.only([tower,companion]));
assert.throws(() => tower.lod("missing",20));
assert.throws(() => tower.lod("sea",20));
assert.throws(() => tower.lod("amberFar",0));
assert.throws(() => tower.lod("amberFar",2.5));
assert.throws(() => tower.lod("amberFar",4096));
assert.throws(() => tower.lod("amberFar",20,128));
assert.equal(tower.lod("amberFar",24).lod(null),tower);
assert.deepEqual(calls.slice(-2),[[59,5|(24<<12)|(2<<24)],[59,-1]]);
assert.throws(() => tower.reflectionMesh("missing"));
assert.equal(tower.reflectionMesh("amberLow").reflectionMesh(null),tower);
assert.deepEqual(calls.slice(-2),[[58,3],[58,-1]]);
assert.equal(engine.frame(16,{pixelScale:3}),false);
assert.equal(engine.frame(16,{pixelScale:4,scale2:true}),false);
assert.equal(engine.plane(100,100),null);
assert.throws(() => tower.reflection(1));
assert.throws(() => tower.ripple(0,0));
assert.throws(() => tower.uniform("speed", 1));
assert.throws(() => tower.shader("unknown"));
assert.throws(() => tower.shader(15));
const before = calls.length;
assert.throws(() => tower.shader("water", {speed: 2, frequency: 0}));
assert.equal(calls.length, before);
tower.shader("water", {color: 0xff00aa, accent: 0, speed: 0}).uniform("height", 0.125);
assert.deepEqual(calls.slice(-5), [[48,1],[49,0xff00aa],[50,0],[51,0],[52,125]]);
tower.reflection(0.5).ripple(-1,0.5,0.128);
assert.deepEqual(calls.slice(-2), [[56,500],[57,0x80020fc0|0]]);
assert.throws(() => tower.reflection(1.1));
assert.throws(() => tower.ripple(32,0));
assert.throws(() => tower.ripple(0,NaN));
assert.throws(() => tower.ripple(0,0,0.256));
assert.throws(() => tower.uniform("foam", NaN));
assert.throws(() => tower.uniform("detail", 0.5));
assert.equal(tower.uniform("detail",0), tower);
assert.deepEqual(calls.slice(-1), [[55,0]]);
assert.throws(() => tower.uniform("height", -1));
assert.throws(() => tower.uniform("accent", 0x1000000));
assert.throws(() => tower.uniform("u0", 1));
tower.shader(16, {u0:-0.002}).uniform("u3", 1).shader(null);
assert.deepEqual(calls.slice(-4), [[48,16],[52,-2],[55,1000],[48,0]]);
assert.throws(() => tower.uniform("speed", 1));
assert.ok(tower.play("spin", {mode:"once"}).finish().done());
assert.ok(!tower.play("spin", {mode:"pingpong",speed:0}).done());
assert.throws(() => tower.seek(-1));
assert.throws(() => tower.play("spin", {speed:-1}));
assert.throws(() => tower.play("spin", {mode:"invalid"}));
assert.throws(() => engine.light(6, null));
assert.throws(() => engine.light(0, {at:[1,0,0],power:-1}));
assert.throws(() => engine.light(0, {at:[1,0,NaN]}));
assert.throws(() => engine.light(0, {type:"directional",direction:[0,0,0]}));
assert.throws(() => engine.light(0, {type:"spot",at:[1,0,0],direction:[1,0,0],inner:40,outer:20}));
engine.light(1, {at:[1,2,3],color:0xffffff,power:2});
assert.deepEqual(calls.slice(-6), [[282,0],[272,1000],[273,2000],[274,3000],[275,0xffffff],[276,2000]]);
System.nativeCall = (h, fn, key, value) => {
    if (fn === 1 && (key & 255) === 16) {
        assert.equal(key,16 | 10<<8 | 20<<18);
        assert.equal(value,75);
        return (16384-512) | (16384+256)<<15;
    }
    if (fn === 1) return key === 10 ? 40 : key === 11 ? 2 : key === 12 ? 20 : key === 20 ? 19 : 0;
    if (key === 48) return 0;
    assert.equal(key, 45);
    return 3;
};
assert.equal(engine.cacheLighting(), 3);
assert.throws(() => tower.shader("water"));
System.nativeScreen = (h, fn, dt, arg) => {
    assert.equal(arg, 1);
    return 1 | 4 | 16 | 32 | 64;
};
assert.ok(engine.frame(16, {x: 112, y: 60, w: 800, h: 480, scale2: true}));
assert.equal(engine.plane(111,80),null);
assert.deepEqual({...engine.plane(122,80,0.075)}, {x:-1,y:0.5});
const stats = engine.stats();
assert.equal(stats.renderScale,2);
assert.deepEqual({...tower.screen()}, {x:112,y:60});
assert.deepEqual([stats.textured, stats.textureFallback], [40,2]);
assert.equal(stats.shaded,20);
assert.equal(stats.mipmapped,19);
assert.ok(stats.sram && stats.simd && stats.scale2);

// Duas pinturas completas por troca, carga sustentada e recuperacao mais lenta.
engine.w = 1024; engine.h = 600; engine.pixelScale = 4;
const config = {maxScale:6,budgetMs:18,recoverMs:15};
for (const bad of [{maxScale:4},{maxScale:5},{budgetMs:14},{mhz:0},{recoverMs:NaN}])
    assert.throws(() => engine.adaptiveScale({...config,...bad}));
engine.h = 596;
assert.throws(() => engine.adaptiveScale(config));
engine.h = 600;
engine.adaptiveScale(config);
let ticks, queries = 0, factor;
System.nativeCall = (h,fn,key) => {
    assert.equal(fn,1); assert.equal(key,6); ++queries;
    return ticks;
};
System.nativeScreen = (h,fn,dt,arg) => { factor = arg; return 5; };
function timed(ms, expected, n) {
    ticks = ms*320000;
    for (let i = 0; i < n; ++i) {
        assert.ok(engine.frame(22));
        assert.equal(factor,expected);
        assert.equal(engine.renderScale,expected);
    }
}
timed(25,4,2);
assert.equal(queries,0);
timed(21,4,1);
timed(16,4,1);
timed(19,4,4);
timed(14,6,2);
assert.equal(engine.pixelScale,4);
const oldQueries = queries;
assert.ok(engine.frame(22,{x:0,y:0,w:256,h:150,pixelScale:2}));
assert.equal(factor,2);
System.nativeScreen = () => 4294967295;
assert.equal(engine.frame(22),false);
assert.equal(engine.renderScale,2);
assert.equal(queries,oldQueries);
System.nativeScreen = (h,fn,dt,arg) => { factor = arg; return 5; };
timed(16,6,30);
timed(14,6,20);
timed(21,4,6);
timed(17,6,1);
timed(24,6,20);
engine.adaptiveScale({...config,maxScale:8});
timed(21,4,6);
timed(21,6,6);
timed(19,8,10);
timed(14,8,20);
timed(14,6,22);
timed(18,4,10);
engine.adaptiveScale(null);
timed(24,4,12);
engine.close();

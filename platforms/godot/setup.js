// Gravar no build os mesmos comandos que a fachada C3D enviaria no aparelho.
const fs = require("node:fs");
const levels = JSON.parse(fs.readFileSync(0, "utf8"));
let commands;
global.System = {
    getInfo: () => ({board: "guition-s31", hasNative: true}),
    nativeLoad: () => 1, nativeLoadFile: () => 16, nativeFree() {},
    nativeCall(h, fn, key, value) {
        if (fn !== 0 || !Number.isFinite(value)) throw Error("Comando de cena invalido");
        if (key === 0) return 896 * 1024;
        if (key !== 1) commands.push(key, value | 0);
        return 1;
    }
};
const c3d = require("../../c3d");
const orbit = require("../../orbit");
const result = levels.map(scene => {
    commands = [];
    const g = c3d.open({dir: "", pack: "models", kb: 1024, w: 1024, h: 600, pixelScale: 2});
    const {background, ambient = 0x99aace} = scene.environment || {};
    if (background === undefined) g.sky(0x3477b4, 0xffdfbd);
    else g.sky(background, background);
    g.ambient(ambient);
    g.solids(scene.solids);
    scene.lights.forEach((light, i) => g.light(i, light));
    for (const pos of scene.objects) {
        const obj = g.spawn(pos.mesh, pos);
        if (pos.animation) obj.play("auto", pos.animation);
    }
    orbit(g, scene.camera).update([], 0);
    g.close();
    return commands;
});
process.stdout.write(JSON.stringify(result));

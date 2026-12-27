// c3d.js - Celer 3D: jogos 3D na Guition S31 a partir de JS (ES5).
//
//   var C3D = require("c3d");
//   var g = C3D.open({ dir: S.appDir(), pack: "models", x: 112, y: 0, w: 800, h: 600 });
//   g.room("galpao"); g.view(0);
//   var heroi = g.spawn("dalva", { x: 1, y: 2, yaw: 90, clip: "parada", shadow: 0.35 });
//   while (true) { heroi.play("anda"); heroi.move(x, y, yaw); g.frame(dt); }
//
// Metros, graus, milissegundos e cores 0xRRGGBB. Z para cima; yaw 0 olha para
// +X e cresce para a esquerda. Fundo assado (room + view) ou camera livre
// (sky + camera). O desenho roda no blob c3d.bin; aqui fica so o estado.
var S = System;
var RAD = Math.PI / 180;

var SET = { reset: 0, pack: 1, room: 2, view: 3, skyTop: 4, skyBottom: 5, fade: 6, ambient: 7, eye: 8, at: 11, focal: 14, fog: 15,
    light: 16, lightColor: 19, lightPower: 20, mesh: 32, xy: 33, z: 34, yaw: 35, pitch: 36, roll: 37, clip: 38, time: 39, speed: 40,
    shadow: 41, tint: 42, parent: 43, scale: 44, fogFar: 60, cropY: 61, only: 62, solids: 63, solid: 64 };
var OBJECTS = 24, LIGHTS = 6;

function spot(x, y) { return (Math.round(x * 1024) & 65535) | Math.round(y * 1024) << 16; }
function turn(deg) { return Math.round(deg * 65536 / 360) & 65535; }

function open(cfg) {
    var info = S.getInfo();
    if (info.board !== "guition-s31" || !info.hasNative) throw new Error("Requer a Guition S31 com CLRN");
    // kb = motor (~2 MB) + modelos + maior cenario, num bloco so de PSRAM.
    var kb = cfg.kb || 3328, h = S.nativeLoad(cfg.dir + "/" + (cfg.blob || "c3d.bin"), kb);
    if (h < 1) throw new Error("Sem memória para o motor 3D");
    function set(op, value, index) { return S.nativeCall(h, 0, op | (index || 0) << 8, Math.round(value)); }
    var arena = set(SET.reset, 0), used = [], g;
    var index = require(cfg.pack);
    var size = S.nativeLoadFile(h, arena, cfg.dir + "/" + cfg.pack + ".bin");
    if (size <= 0 || !set(SET.pack, arena)) { S.nativeFree(h); throw new Error("Modelos ausentes ou inválidos"); }
    var roomAt = (arena + size + 63) & ~63;

    function Thing(name, slot) {
        this.name = name; this.slot = slot; this.info = index.meshes[name];
        this.x = this.y = this.z = this.yaw = 0; this.clip = ""; this.clipAt = 0;
    }
    Thing.prototype = {
        // Vira para `yaw` e vai para (x, y). So envia o que mudou.
        move: function (x, y, yaw) {
            if (x !== this.x || y !== this.y) {
                this.x = x; this.y = y;
                S.nativeCall(h, 0, SET.xy | this.slot << 8, (Math.round(x * 256) & 65535) | Math.round(y * 256) << 16);
            }
            if (yaw !== undefined && yaw !== this.yaw) { this.yaw = yaw; set(SET.yaw, turn(yaw), this.slot); }
            return this;
        },
        lift: function (z) { this.z = z; set(SET.z, z * 1000, this.slot); return this; },
        tilt: function (pitch, roll) { set(SET.pitch, turn(pitch), this.slot); set(SET.roll, turn(roll || 0), this.slot); return this; },
        // Toca um clipe com transicao. Repetir o nome nao reinicia, salvo restart.
        play: function (name, opt) {
            opt = opt || {};
            var c = this.info.clips[name];
            if (!c) throw new Error("Clipe ausente: " + this.name + "." + name);
            if (this.clip !== name || opt.restart) {
                this.clip = name; this.clipAt = g.now;
                set(SET.clip, c.id | (opt.fade === undefined ? 140 : opt.fade) << 8, this.slot);
            }
            if (opt.speed !== undefined && opt.speed !== this.rate) { this.rate = opt.speed; set(SET.speed, opt.speed * 1000, this.slot); }
            return this;
        },
        // Tempo do clipe em ms, e se um clipe sem repeticao acabou.
        elapsed: function () { return g.now - this.clipAt; },
        done: function () { var c = this.info.clips[this.clip]; return !c || (!c.loop && this.elapsed() >= c.ms); },
        // Leva direto ao ultimo quadro (corpo ja caido ao reabrir a sala).
        finish: function () { set(SET.time, 60000, this.slot); this.clipAt = g.now - 60000; return this; },
        attach: function (parent, bone) { set(SET.parent, parent.slot | parent.info.bones[bone] << 8, this.slot); return this; },
        tint: function (rgb) { if (rgb !== this.glow) { this.glow = rgb; set(SET.tint, rgb, this.slot); } return this; },
        scale: function (k) { set(SET.scale, k * 1000, this.slot); return this; },
        shadow: function (r) { set(SET.shadow, r * 1000, this.slot); return this; },
        screen: function () { var v = S.nativeCall(h, 1, 7 | this.slot << 8, 0); return v === 4294967295 ? null : { x: g.x + (v & 65535), y: g.y + (v >>> 16) }; },
        remove: function () { if (used[this.slot] === this) { used[this.slot] = null; set(SET.mesh, -1, this.slot); } }
    };

    g = {
        // gain ajusta as luzes do comodo sobre os objetos.
        handle: h, now: 0, gain: cfg.gain || 1, x: cfg.x || 0, y: cfg.y || 0, w: cfg.w || 800, h: cfg.h || 600, data: null, current: -1, ms: 0,
        // ---- cena
        room: function (name) {
            var n = S.nativeLoadFile(h, roomAt, cfg.dir + "/" + name + ".bin");
            // nativeLoadFile corta no fim da memoria: encostar nele e erro.
            if (n >= kb * 1024 - roomAt) throw new Error("Cenário maior que a memória pedida: " + name);
            if (n <= 0 || !set(SET.room, roomAt)) throw new Error("Cenário ausente ou inválido: " + name);
            var d = g.data = index.rooms[name];
            d.name = name;
            g.ambient(d.ambient);
            for (var i = 0; i < LIGHTS; i++) g.light(i, d.lights[i]);
            g.solids(d.solids);
            g.current = -1;
            return d;
        },
        view: function (i) {
            if (i === g.current) return false;
            if (!set(SET.view, i)) throw new Error("Câmera inválida: " + i);
            g.current = i;
            return true;
        },
        // Camera cujas zonas contem o ponto. A atual tem preferencia.
        viewAt: function (x, y) {
            var v = g.data.views;
            function inside(i) {
                for (var k = 0; k < v[i].zone.length; k++) {
                    var q = v[i].zone[k];
                    if (x >= q[0] && y >= q[1] && x <= q[2] && y <= q[3]) return true;
                }
                return false;
            }
            if (g.current >= 0 && inside(g.current)) return g.current;
            for (var i = 0; i < v.length; i++) if (inside(i)) return i;
            return Math.max(0, g.current);
        },
        sky: function (top, bottom) { g.current = -2; set(SET.view, -1); set(SET.skyTop, top); set(SET.skyBottom, bottom); },
        camera: function (eye, at, focal) {
            for (var i = 0; i < 3; i++) { set(SET.eye + i, eye[i] * 1000); set(SET.at + i, at[i] * 1000); }
            if (focal) set(SET.focal, focal * 1000);
        },
        fog: function (rgb, far) { set(SET.fog, rgb); set(SET.fogFar, far * 1000); },
        ambient: function (rgb) { set(SET.ambient, rgb); },
        light: function (i, l) {
            for (var k = 0; k < 3; k++) set(SET.light + k, l ? l.at[k] * 1000 : 0, i);
            set(SET.lightColor, l ? l.color : 0, i);
            if (l) set(SET.lightPower, l.power * 1000 * (g.gain || 1), i);
        },
        fade: function (k) { set(SET.fade, k * 256); },
        // Mostrar so as primeiras `h` linhas do fundo, para abrir espaco a texto.
        crop: function (h) { g.h = h; },
        only: function (thing) { set(SET.only, thing ? thing.slot : -1); },
        // ---- objetos
        spawn: function (name, o) {
            o = o || {};
            if (!index.meshes[name]) throw new Error("Modelo ausente: " + name);
            var i = o.slot === undefined ? 0 : o.slot;
            while (used[i]) i++;
            if (i >= OBJECTS) throw new Error("Limite de " + OBJECTS + " objetos");
            var t = used[i] = new Thing(name, i);
            set(SET.mesh, t.info.id, i);
            t.move(o.x || 0, o.y || 0, o.yaw || 0);
            if (o.z) t.lift(o.z);
            if (o.shadow) t.shadow(o.shadow);
            if (o.scale) t.scale(o.scale);
            if (o.clip) t.play(o.clip, { fade: 0 });
            return t;
        },
        clear: function () { for (var i = 0; i < OBJECTS; i++) if (used[i]) used[i].remove(); },
        // ---- colisao com os retangulos do cenario, no motor. Mundo de +-32 m.
        // Empurra um circulo para fora do que ele invadiu.
        slide: function (x, y, r) {
            var v = S.nativeCall(h, 3, Math.round(r * 1000), spot(x, y)) | 0;
            return { x: (v << 16 >> 16) / 1024, y: (v >> 16) / 1024 };
        },
        // Linha livre entre dois pontos do piso?
        clearLine: function (x0, y0, x1, y1) { return S.nativeCall(h, 4, spot(x0, y0), spot(x1, y1)) === 1; },
        // Troca os retangulos [x0, y0, x1, y1] (room ja carrega os do comodo).
        solids: function (list) {
            for (var i = 0; i < list.length; i++) for (var k = 0; k < 4; k++) if (!set(SET.solid + k, list[i][k] * 1000, i)) throw new Error("Limite de obstáculos");
            set(SET.solids, list.length);
        },
        // ---- quadro. Devolve false se o painel recusou o alvo.
        frame: function (dt, area) {
            var a = area || g;
            g.now += dt;
            var t = S.millis(), r = S.nativeScreen(h, 2, Math.round(dt), 0, a.x, a.y, a.w, a.h);
            g.ms = S.millis() - t;
            // Sem troca sincronizada (firmware antigo), apresentar pelo canvas.
            if (r && r !== 4294967295 && !(r & 4)) S.present();
            return r > 0 && r !== 4294967295;
        },
        // { tris, tiles, dropped, cycles: [pose, geometria, pintura, total] }
        stats: function () {
            function get(k) { return S.nativeCall(h, 1, k, 0); }
            return { tris: get(0), tiles: get(1), dropped: get(2), cycles: [get(3), get(4), get(5), get(6)] };
        },
        close: function () { if (h > 0) S.nativeFree(h); h = 0; }
    };
    return g;
}

module.exports = {
    version: "0.1.0",
    open: open,
    // Menor giro de `from` ate `to`, em graus (-180 a 180).
    delta: function (from, to) { var d = (to - from) % 360; return d > 180 ? d - 360 : d < -180 ? d + 360 : d; },
    heading: function (x0, y0, x1, y1) { return Math.atan2(y1 - y0, x1 - x0) / RAD; },
    RAD: RAD
};

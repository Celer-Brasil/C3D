// Arraste para andar nas cenas com personagem ou orbitar nas demais.
(function (S) {
    "use strict";
    var levels = require("models").levels, scene = levels[0], level = 0;
    var g, camera, now, last, dt, points, result, next, audio;
    var origin, dragged, age, axes = 0;
    function control(touches, ms) {
        var p = touches[0], dx, dy, scale, exit;
        axes = 0;
        if (origin) age += ms;
        if (!p) {
            exit = origin && !dragged && age <= 300;
            origin = null;
            return exit;
        }
        if (!origin || p.id !== origin.id) {
            origin = {x: p.x, y: p.y, id: p.id};
            dragged = false;
            age = 0;
        }
        dx = p.x - origin.x; dy = p.y - origin.y;
        if (dx * dx + dy * dy > 64) {
            dragged = true;
            scale = 32767 / Math.max(72, Math.sqrt(dx * dx + dy * dy));
            axes = (Math.round(dx * scale) & 65535) | (Math.round(dy * scale) << 16);
        }
        return false;
    }
    S.keepAwake(true);
    S.setNativeCanvas(true);
    S.fillScreen(0);
    try {
        g = require("c3d").open({dir: S.appDir(), pack: "models", kb: levels[0].kb || 1024, w: 1024, h: 600, pixelScale: 2});
        camera = require("orbit")(g, scene.camera);
        last = S.millis();
        while (true) {
            now = S.millis();
            dt = now - last;
            last = now;
            points = S.getTouches();
            if (scene.actor >= 0 ? control(points, dt) : camera.update(points, dt)) break;
            result = S.nativeCall(g.handle, 5, dt, axes);
            next = (result >> 1) & 127;
            if (!(result & 1) || !levels[next]) throw new Error("Falha no controlador");
            if (level !== next) {
                level = next;
                scene = levels[level];
                camera = require("orbit")(g, scene.camera);
                origin = null;
                axes = 0;
            }
            audio = result >>> 8;
            if (audio && typeof S.playWav === "function") {
                S.print(S.playWav(S.appDir() + "/" + scene.audio[audio - 1]) ? "C3D: WAV OK" : "C3D: audio indisponivel");
            }
            if (!g.frame(dt)) throw new Error("Tela indisponível");
            System.delay(1);
        }
    } catch (e) {
        S.print("C3D: " + (e.stack || e));
    }
    if (g) g.close();
    S.keepAwake(false);
    S.exitApp();
})(System);

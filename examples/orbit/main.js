// C3D Orbit: arraste para girar, pinca para zoom, toque curto para sair.
(function (S) {
    "use strict";
    var C3D = require("c3d"), g, i, last, n = 0, since;
    S.keepAwake(true); S.setNativeCanvas(true); S.fillScreen(0);
    try {
        g = C3D.open({ dir: S.appDir(), pack: "models", kb: 512, w: 1024, h: 600, pixelScale: 4 });
        g.adaptiveScale({maxScale: 8, budgetMs: 18, recoverMs: 15.5});
        var sea;
        function disturb(x, y) {
            var point = g.plane(x, y, sea.z);
            if (point) sea.ripple(point.x, point.y, 0.11);
        }
        var camera = require("orbit")(g, {target: [0, 0, 0.94], distance: 5.1, pitch: 6, yaw: 14, onHold: disturb,
            focal: 0.575, minPitch: 6, minDistance: 2.6, maxDistance: 9, autoRotate: 28});
        g.sky(0x3261a7, 0xb7e6f2); g.ambient(0x667495); g.fog(0xb7e6f2, 14);
        g.light(0, { type: "directional", direction: [-1, 2, -2], color: 0xffe0b0, power: 1.2 });
        g.light(1, { type: "spot", at: [3, 2, 3], direction: [-1.5, -2, -2], inner: 10, outer: 24, color: 0xff9955, power: 14 });
        for (i = 0; i < 4; i++) {
            var t = i * Math.PI / 2;
            g.spawn(i % 2 ? "ice" : "amber", { x: Math.cos(t) * 1.5, y: Math.sin(t) * 1.5, yaw: i * 90 + 90, shadow: 0.45 })
                .reflectionMesh(i % 2 ? "iceLow" : "amberLow")
                .lod(i % 2 ? "iceFar" : "amberFar", 28, 3)
                .play("spin", { fade: 0, mode: i % 2 ? "pingpong" : "repeat" });
        }
        sea = g.spawn("sea", {z: 0.075, scale: 4}).shader("water", {height: 0.055, frequency: 1, foam: 1})
            .reflection(0.65);
        last = since = S.millis();
        var update = function () {
            var fingers = S.getTouches(), now = S.millis(), dt = now - last; last = now;
            if (camera.update(fingers, dt)) return false;
            if (!fingers.length && now - since >= 4000) {
                var q = g.stats();
                S.print("C3D livre " + g.w + "x" + g.h + " escala=" + g.renderScale +
                    " fps=" + (n * 1000 / (now - since)).toFixed(2) + " quadros=" + n + " intervalo=" + (now - since) +
                    " flags=" + g.flags +
                    " lod=" + q.lodObjects + " poupados=" + q.savedFaces +
                    " tris=" + q.tris + " textura=" + q.textured + " mip=" + q.mipmapped +
                    " shader=" + q.shaded + " descartes=" + q.dropped +
                    " reflexo=" + q.reflected + " descartesReflexo=" + q.reflectionDrops +
                    " reflexoMs=" + (q.reflectionCycles / 320000).toFixed(1) +
                    " ms=" + (q.cycles[3] / 320000).toFixed(1));
                n = 0; since = now;
            }
            if (!g.frame(dt)) throw new Error("Tela indisponível");
            return true;
        };
        while (update()) n++;
    } catch (e) { S.print("C3D " + (e.stack || e)); }
    if (g) g.close();
    S.keepAwake(false);
    S.exitApp();
})(System);

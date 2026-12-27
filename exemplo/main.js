// Exemplo minimo do Celer 3D com camera livre: um passeio em torno de uma
// roda de personagens. Usa o pacote de modelos do Salmoura.
(function (S) {
    "use strict";
    var C3D = require("c3d"), g, i, a = 0, last, n = 0, since, sizes = [[800, 600], [640, 480], [512, 384]], at = 0;
    S.setNativeCanvas(true); S.fillScreen(0);
    try {
        g = C3D.open({ dir: S.appDir(), pack: "models", x: 112, y: 0, w: 800, h: 600 });
        g.sky(0x203048, 0x54605c); g.ambient(0x60686c); g.fog(0x54605c, 14);
        g.light(0, { at: [2, -3, 4], color: 0xffe0b0, power: 9 });
        for (i = 0; i < 4; i++) {
            var t = i * Math.PI / 2;
            g.spawn(i % 2 ? "crosta" : "dalva", { x: Math.cos(t) * 1.5, y: Math.sin(t) * 1.5, yaw: i * 90 + 90, clip: "anda", shadow: 0.35 });
        }
        last = since = S.millis();
        while (!S.getTouch().touched) {
            var now = S.millis(), dt = now - last; last = now; a += dt * 0.0005;
            g.camera([Math.cos(a) * 4.6, Math.sin(a) * 4.6, 2], [0, 0, 0.9], 0.9);
            g.frame(dt); n++;
            if (now - since >= 4000) {
                var q = g.stats();
                S.print("C3D livre " + g.w + "x" + g.h + " fps=" + (n * 1000 / (now - since)).toFixed(1) + " tris=" + q.tris + " ms=" + (q.cycles[3] / 320000).toFixed(1));
                at = (at + 1) % 3; g.w = sizes[at][0]; g.h = sizes[at][1]; g.x = 512 - g.w / 2; g.y = 300 - g.h / 2;
                S.fillScreen(0); n = 0; since = S.millis();
            }
        }
    } catch (e) { S.print("C3D " + (e.stack || e)); }
    if (g) g.close();
    S.exitApp();
})(System);

// Arraste para andar nas cenas com personagem ou orbitar nas demais. Teclado,
// mouse e gamepad do InputMap do projeto entram pelo barramento Input do CelerOS.
(function (S) {
    "use strict";
    var models = require("models"), levels = models.levels, scene = levels[0], level = 0;
    var g, camera, now, last, dt, points, result, next, audio;
    var origin, dragged, age, tap, axes = 0;
    // Teclas do quadro atual e do anterior, para agir uma vez a cada pressionada.
    var held = {}, pressed = {}, padHeld = 0;
    function control(touches, ms) {
        var p = touches[0], dx, dy, scale, exit;
        axes = 0;
        tap = false;
        if (touches.length > 1) return true;
        if (origin) age += ms;
        if (!p) {
            exit = origin && !dragged && age <= 300;
            origin = null;
            if (exit && scene.tap) { tap = true; return false; }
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
    // As mesmas acoes do PC: o barramento entrega codigos HID e o estado atual do
    // gamepad. O exporter grava em bus quais teclas e botoes servem a cada direcao.
    function busInput() {
        var bus = scene.bus, ev, pad, x = 0, y = 0, accept = false, k, down = {}, len;
        if (!bus || typeof Input === "undefined") return;
        while ((ev = Input.poll()) !== null) held[ev.key] = ev.down;
        for (k in held) if (held[k]) down[k] = true;
        if (bus.pad && Input.padState) {
            pad = Input.padState();
            if (pad.seq) {
                // Dpad e analogico com zona morta de um quarto do curso.
                if (pad.dpad & 1 || pad.ly < -32) y -= 1;
                if (pad.dpad & 4 || pad.ly > 32) y += 1;
                if (pad.dpad & 8 || pad.lx < -32) x -= 1;
                if (pad.dpad & 2 || pad.lx > 32) x += 1;
                if (pad.buttons & 1 && !(padHeld & 1)) accept = true;
                padHeld = pad.buttons;
            }
        }
        for (k = 0; k < bus.left.length; ++k) if (down[bus.left[k]]) x -= 1;
        for (k = 0; k < bus.right.length; ++k) if (down[bus.right[k]]) x += 1;
        for (k = 0; k < bus.up.length; ++k) if (down[bus.up[k]]) y -= 1;
        for (k = 0; k < bus.down.length; ++k) if (down[bus.down[k]]) y += 1;
        for (k = 0; k < bus.accept.length; ++k) if (down[bus.accept[k]] && !pressed[bus.accept[k]]) accept = true;
        pressed = down;
        len = Math.sqrt(x * x + y * y);
        if (len) {
            // Uma diagonal fica na circunferencia, como limit_length(1) no Godot.
            if (len > 1) { x /= len; y /= len; }
            axes = (Math.round(x * 32767) & 65535) | (Math.round(y * 32767) << 16);
        }
        if (accept && scene.tap) tap = true;
    }
    S.keepAwake(true);
    S.setNativeCanvas(true);
    S.fillScreen(0);
    try {
        g = require("c3d").open({dir: S.appDir(), pack: "models", kb: levels[0].kb || 1024, w: 1024, h: 600, pixelScale: 2});
        // A escala sobe quando o quadro custa mais que o orcamento e volta a
        // descer quando sobra tempo. O preview do PC fica na escala fina.
        if (models.adaptive)
            g.adaptiveScale({maxScale: models.adaptive.max_scale, budgetMs: models.adaptive.budget_ms,
                recoverMs: models.adaptive.recover_ms});
        if (scene.prewarm && !S.nativeCall(g.handle, 5, -1, g.pixelScale))
            throw new Error("Falha ao preparar a cena fixa");
        camera = require("orbit")(g, scene.camera);
        last = S.millis();
        while (true) {
            now = S.millis();
            dt = (now - last) >>> 0;
            last = now;
            points = S.getTouches();
            if (scene.control ? control(points, dt) : camera.update(points, dt)) break;
            busInput();
            result = S.nativeCall(g.handle, 5, Math.min(200, dt) | (tap ? 65536 : 0), axes);
            next = (result >> 1) & 127;
            if (!(result & 1) || !levels[next]) throw new Error("Falha no controlador");
            if (level !== next) {
                level = next;
                scene = levels[level];
                camera = require("orbit")(g, scene.camera);
                origin = null;
                axes = 0;
                tap = false;
            }
            if (!g.frame(dt)) throw new Error("Tela indisponivel");
            // playWav bloqueia pelo tempo do clipe: tocar depois de entregar o
            // quadro para o som nao adiar a pintura nem a simulacao seguinte.
            audio = result >>> 8;
            if (audio && typeof S.playWav === "function") {
                S.print(S.playWav(S.appDir() + "/" + scene.audio[audio - 1]) ? "C3D: WAV OK" : "C3D: audio indisponivel");
            }
            // A troca sincronizada ja cede a CPU enquanto aguarda o painel.
            if (!(g.flags & 4)) System.delay(1);
        }
    } catch (e) {
        S.print("C3D: " + (e.stack || e));
    }
    if (g) g.close();
    S.keepAwake(false);
    S.exitApp();
})(System);

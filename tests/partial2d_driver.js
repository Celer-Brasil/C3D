// O app 2D exportado roda no Node em três telas sintéticas com framebuffer
// persistente: o redesenho integral e o desenho parcial por regiões, com
// copySprite e com setClip/pushSprite. Compara os três framebuffers quadro a
// quadro e conta os pixels que cada tela escreve por quadro.
// App retido (sem física 2D): três simulações, como o godot_ui.js. App com
// física 2D: uma simulação e três renderers, como o godot_physics.js.
// Uso: node --single-threaded partial2d_driver.js <app> <quadros>
const path = require("node:path"), assert = require("node:assert/strict");
const app = process.argv[2], steps = +process.argv[3] || 130, dt = 1 / 60;
const data = require(path.join(app, "scenes"));
const renderer = require(path.join(app, "draw")), create = require(path.join(app, "tree"));
const W = 1024, H = 600;

// O padrão depende da coordenada no atlas e um pixel em sete é transparente,
// como a chave de cor da placa. O recorte de setClip vale para tudo.
function surface(clip, copy) {
    const pixels = new Uint32Array(W * H);
    let left = 0, top = 0, right = W, bottom = H, sprite = 0, size = 1, datum = 0, color = 0;
    const out = {
        pixels: Buffer.from(pixels.buffer), area: 0, clips: 0,
        fillRect(x, y, w, h, c) {
            x = Math.trunc(x); y = Math.trunc(y);
            const x0 = Math.max(left, x), y0 = Math.max(top, y);
            const x1 = Math.min(right, x + Math.trunc(w)), y1 = Math.min(bottom, y + Math.trunc(h));
            if (x1 <= x0 || y1 <= y0) return;
            for (let row = y0; row < y1; row++) pixels.fill(c, row * W + x0, row * W + x1);
            out.area += (x1 - x0) * (y1 - y0);
        },
        fillRoundRect(x, y, w, h, r, c) {
            x = Math.trunc(x); y = Math.trunc(y); w = Math.trunc(w); h = Math.trunc(h);
            const x0 = Math.max(left, x), y0 = Math.max(top, y), x1 = Math.min(right, x + w), y1 = Math.min(bottom, y + h);
            for (let row = y0; row < y1; row++) for (let col = x0; col < x1; col++) {
                const dx = col < x + r ? x + r - col : col > x + w - r - 1 ? col - (x + w - r - 1) : 0;
                const dy = row < y + r ? y + r - row : row > y + h - r - 1 ? row - (y + h - r - 1) : 0;
                if (dx * dx + dy * dy > r * r) continue;
                pixels[row * W + col] = c; out.area++;
            }
        },
        setTextSize(s) { size = s; }, setTextDatum(d) { datum = d; }, setTextColor(c) { color = c; },
        textWidth(s, face) { return size * s.length * (face === 1 ? 6 : 9); },
        // Um bloco por caractere, com a cor do texto e o código da letra.
        drawString(s, x, y, face) {
            const w = this.textWidth(s, face), h = size * (face === 1 ? 8 : 16);
            x -= w * (datum % 4) / 2; y -= h * Math.floor(datum / 4) / 2;
            for (let i = 0; i < s.length; i++) this.fillRect(x + i * w / s.length, y, w / s.length - 1, h, color + s.charCodeAt(i));
        },
    };
    function blit(sx, sy, w, h, x, y) {
        const x0 = Math.max(left, x), y0 = Math.max(top, y), x1 = Math.min(right, x + w), y1 = Math.min(bottom, y + h);
        if (x1 <= x0 || y1 <= y0) return;
        for (let row = y0; row < y1; row++) {
            const src = (sy + row - y) * W + sx + x0 - x, dst = row * W + x0;
            for (let col = 0; col < x1 - x0; col++) if ((src + col) % 7) pixels[dst + col] = src + col + 65536;
        }
        out.area += (x1 - x0) * (y1 - y0);
    }
    if (clip) {
        out.setClip = (x, y, w, h) => {
            left = Math.max(0, x); top = Math.max(0, y); right = Math.min(W, x + w); bottom = Math.min(H, y + h);
            out.clips++;
        };
        out.clearClip = () => { left = top = 0; right = W; bottom = H; };
        out.useSprite = (i) => { sprite = i; };
        out.pushSprite = (x, y) => blit(left - x, top - y, right - left, bottom - top, left, top);
    }
    if (copy) out.copySprite = (id, sx, sy, w, h, x, y) => blit(sx, sy, w, h, x, y);
    return out;
}

const storage = { get: (k, d) => d, set: () => true };
// Cada vista guarda a área e o número de recortes que escreveu por quadro.
function views() { return { full: { areas: [], clips: [] }, partial: { areas: [], clips: [] }, noCopy: { areas: [], clips: [] } }; }
function record(out, name, screen) {
    out[name].areas.push(screen.area); out[name].clips.push(screen.clips);
}
let out = views(), tree, diverged = null, scene;
if (data.retained === true) {
    // O integral é o mesmo app sem o modo retido: clear e visita completa a cada quadro.
    const simulations = {};
    for (const [name, retained, clip, copy] of [["full", false, false, true], ["partial", true, true, true], ["noCopy", true, true, false]]) {
        const options = retained ? data : { ...data, retained: false };
        const screen = surface(clip, copy);
        simulations[name] = { screen, view: renderer(screen, options, 1), tree: create(options, storage) };
    }
    for (let i = 0; i < steps; i++) {
        for (const [name, s] of Object.entries(simulations)) {
            s.screen.area = 0; s.screen.clips = 0;
            // Como o main2d.js: clear, step e finish.
            s.view.clear(); s.tree.step(dt, null, s.view.draw); s.view.finish();
            record(out, name, s.screen);
            if (!diverged && !s.screen.pixels.equals(simulations.full.screen.pixels)) diverged = name + " quadro " + (i + 1);
        }
        if (!diverged && !simulations.partial.screen.pixels.equals(simulations.noCopy.screen.pixels)) diverged = "noCopy x partial quadro " + (i + 1);
    }
    tree = simulations.full.tree;
} else {
    // Sem o modo retido a árvore visita tudo a cada quadro e os três renderers
    // recebem os mesmos nós. O integral é o renderer sem o parcial (sem physics2d).
    const screens = { full: surface(false, true), partial: surface(false, true), noCopy: surface(true, false) };
    const renderers = { full: renderer(screens.full, { ...data, physics2d: null }, 1),
        partial: renderer(screens.partial, data, 1), noCopy: renderer(screens.noCopy, data, 1) };
    tree = create(data, storage);
    for (let i = 0; i < steps; i++) {
        for (const s of Object.values(screens)) { s.area = 0; s.clips = 0; }
        for (const r of Object.values(renderers)) r.clear();
        tree.step(dt, null, (...args) => { for (const r of Object.values(renderers)) r.draw(...args); });
        for (const r of Object.values(renderers)) r.finish();
        for (const name of Object.keys(screens)) {
            record(out, name, screens[name]);
            if (!diverged && !screens[name].pixels.equals(screens.full.pixels)) diverged = name + " quadro " + (i + 1);
        }
        if (!diverged && !screens.partial.pixels.equals(screens.noCopy.pixels)) diverged = "noCopy x partial quadro " + (i + 1);
    }
}
scene = tree.current_scene;
const frames = [];
for (let i = 0; i < steps; i++) frames.push(i + 1);
const sum = (list, from, to) => list.slice(from, to).reduce((a, b) => a + b, 0);
const pick = (n) => n ? [n.position[0], n.position[1]] : null;
console.log(JSON.stringify({
    mode: data.retained === true ? "retained" : "physics", diverged, frames, size: data.size, scale: data.scale, screen: W * H,
    areas: { full: out.full.areas, partial: out.partial.areas, noCopy: out.noCopy.areas },
    clips: out.partial.clips,
    // Estado final do roteiro, para o teste conferir que as fases aconteceram.
    sample: { hero: pick(scene.get_node("Hero")), foe: pick(scene.get_node("Foe")), tiles: pick(scene.get_node_or_null("Tiles")),
        score: scene.get_node("Score").text, frame: scene.frame },
    totals: { full: sum(out.full.areas, 0, steps), partial: sum(out.partial.areas, 0, steps) },
}));

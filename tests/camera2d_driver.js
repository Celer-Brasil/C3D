// O app 2D exportado roda no Node por vários quadros movendo a câmera; grava os
// comandos de desenho de cada quadro e o estado da Camera2D.
// Uso: node --single-threaded camera2d_driver.js <app> <quadros> [retained]
// Em "retained" a tela emula setClip/clearClip, como a da placa: o desenho só
// se repete quando uma propriedade vigiada muda, e sai no finish().
const path = require("node:path");
const app = process.argv[2], steps = +process.argv[3] || 10, dt = 1 / 60, retained = process.argv[4] === "retained";
const data = require(path.join(app, "scenes"));
let commands = [];
const screen = {
    fillRect: (x, y, w, h, c) => commands.push(["rect", x, y, w, h, c]),
    copySprite: (_, sx, sy, w, h, x, y) => commands.push(["image", sx, sy, w, h, x, y]),
    setTextDatum() {}, textWidth: (s) => s.length * 14, setTextColor() {}, setTextSize() {},
    drawString: (s, x, y) => commands.push(["text", s, x, y]),
};
if (retained) { screen.setClip = () => commands.push(["clip"]); screen.clearClip = () => commands.push(["unclip"]); }
const view = require(path.join(app, "draw"))(screen, data, 1);
const tree = require(path.join(app, "tree"))(data, { get: (k, d) => d, set: () => true });
function find(n, name) {
    if (!n) return null;
    if (n.name === name) return n;
    for (const child of n.children || []) { const hit = find(child, name); if (hit) return hit; }
    return null;
}
function sprites(n, out) {
    if (n.type === "Sprite2D") out.push([n.name, n.position[0], n.position[1], n.image]);
    for (const child of n.children || []) sprites(child, out);
    return out;
}
const scene = tree.current_scene, cam = find(scene, "Cam");
const before = { limit_left: cam.limit_left, limit_top: cam.limit_top, limit_right: cam.limit_right, limit_bottom: cam.limit_bottom,
    limit_enabled: cam.limit_enabled, center: cam.center, camera_offset: cam.camera_offset, position: cam.position.slice() };
const frames = [];
for (let i = 0; i < steps; i++) {
    // Mudanças de limite antes do quadro, como o observador do oráculo faz antes de ler.
    if (i === 4) cam.set_limit_left(300);
    if (i === 7) { cam.set_limit_right(500); cam.set_limit_top(100); }
    commands = [];
    // Como o main2d.js: clear, step e finish; o desenho retido só emite no finish.
    if (retained) view.clear();
    tree.step(dt, null, view.draw);
    if (retained) view.finish();
    frames.push(commands.slice());
}
console.log(JSON.stringify({
    frames, sprites: sprites(scene, []), images: data.images, size: data.size, scale: data.scale, retained: !!data.retained,
    repaint: typeof view.draw.repaint === "function",
    cam: { before, position: cam.position, limits: [cam.get_limit_left(), cam.get_limit_top(), cam.get_limit_right(), cam.get_limit_bottom()] },
}));

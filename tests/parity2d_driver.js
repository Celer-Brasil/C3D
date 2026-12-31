// O app 2D exportado roda no Node por varios quadros. Grava o que o script
// observou, os comandos de tres quadros e o estado final dos nos.
const path = require("node:path");
const app = process.argv[2], steps = +process.argv[3] || 70, dt = +(process.argv[4] || 1 / 60);
const data = require(path.join(app, "scenes"));
let commands = [];
const screen = {
    fillRect: (x, y, w, h, c) => commands.push(["rect", x, y, w, h, c]),
    copySprite: (_, sx, sy, w, h, x, y) => commands.push(["image", sx, sy, w, h, x, y]),
    setTextDatum() {}, textWidth: (s) => s.length * 14, setTextColor() {}, setTextSize() {},
    drawString: (s, x, y) => commands.push(["text", s, x, y]),
};
const view = require(path.join(app, "draw"))(screen, data, 1);
const logs = [];
data.$log = (s) => logs.push(String(s));
const tree = require(path.join(app, "tree"))(data, { get: (k, d) => d, set: () => true });
const frames = {};
for (let i = 0; i < steps; i++) {
    commands = [];
    tree.step(dt, null, view.draw);
    if (i === 9 || i === 29 || i === steps - 1) frames[i] = commands.slice();
}
function find(n, name) {
    if (!n) return null;
    if (n.name === name) return n;
    for (const child of n.children || []) { const hit = find(child, name); if (hit) return hit; }
    return null;
}
const pick = (n) => n ? {
    image: n.image, texture: n.texture, offset: n.offset, size: n.size, progress_layers: n.progress_layers, fill_mode: n.fill_mode,
    frames: n.frames, frame: n.frame, value: n.value, position: n.position, rotation: n.rotation,
} : null;
const scene = tree.current_scene;
console.log(JSON.stringify({
    trace: scene.trace, logs, frames, images: data.images, scale: data.scale, retained: !!data.retained,
    card: pick(find(scene, "Card")), keep: pick(find(scene, "Keep")), energy: pick(find(scene, "Energy")),
    frame: pick(find(scene, "Frame")), hollow: pick(find(scene, "Hollow")), key: data.key,
    hero: pick(find(scene, "Hero")), health: pick(find(scene, "Health")), box: pick(find(scene, "Box")),
}));

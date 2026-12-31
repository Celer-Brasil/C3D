// Comandos gráficos e nós do fixture 2D depois de um passo, para as asserções do teste.
const path = require("node:path");
const app = process.argv[2], commands = [];
const data = require(path.join(app, "scenes"));
const screen = {
    fillRect: (x, y, w, h, c) => commands.push(["rect", x, y, w, h, c]),
    copySprite: (_, sx, sy, w, h, x, y) => commands.push(["image", sx, sy, w, h, x, y]),
    setTextDatum() {}, textWidth: (s) => s.length * 14, setTextColor() {}, setTextSize() {},
    drawString: (s, x, y) => commands.push(["text", s, x, y]),
};
const view = require(path.join(app, "draw"))(screen, data, 1);
const tree = require(path.join(app, "tree"))(data, { get: (k, d) => d, set: () => true });
tree.step(0.02, null, view.draw);
function find(n, name) {
    if (n.name === name) return n;
    for (const child of n.children || []) { const hit = find(child, name); if (hit) return hit; }
    return null;
}
const pick = (n) => n ? { frames: n.frames, frame: n.frame, image: n.image, offset: n.offset, value: n.value, text: n.text } : null;
console.log(JSON.stringify({
    commands,
    hero: pick(find(tree.current_scene, "Hero")),
    region: pick(find(tree.current_scene, "Region")),
    shifted: pick(find(tree.current_scene, "Shifted")),
    bar: pick(find(tree.current_scene, "Bar")),
    sounds: tree.sounds.slice(),
    blip: (find(tree.current_scene, "Blip") || {}).soundFile,
    images: data.images,
    scale: data.scale,
}));

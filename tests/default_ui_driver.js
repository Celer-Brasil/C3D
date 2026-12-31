// Comandos gráficos do perfil ES5 para os controles padrões, com o alfa que o app
// passa ao System.setAlpha. Serve para as asserções do teste de tema padrão.
const path = require("node:path");
const app = process.argv[2], commands = [];
const data = require(path.join(app, "scenes"));
let alpha = 255;
const screen = {
    fillRect: (x, y, w, h, c) => commands.push(alpha < 255 ? ["rect", x, y, w, h, c, alpha] : ["rect", x, y, w, h, c]),
    fillRoundRect: (x, y, w, h, r, c) => commands.push(alpha < 255 ? ["round", x, y, w, h, r, c, alpha] : ["round", x, y, w, h, r, c]),
    setAlpha: (a) => { alpha = a; },
    copySprite: (_, sx, sy, w, h, x, y) => commands.push(["image", sx, sy, w, h, x, y]),
    setTextDatum() {}, textWidth: (s) => s.length * 14, setTextColor() {}, setTextSize() {},
    drawString: (s, x, y) => commands.push(["text", s, x, y]),
};
const view = require(path.join(app, "draw"))(screen, data, 1);
const tree = require(path.join(app, "tree"))(data, { get: (k, d) => d, set: () => true });
view.clear();
tree.step(0.016, null, view.draw);
view.finish();
console.log(JSON.stringify(commands));

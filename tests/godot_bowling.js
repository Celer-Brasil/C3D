// Run the exported tree against the actual Bullet bridge. Coordinates are
// physical S31 pixels, including the input pad outside the Godot viewport.
"use strict";
const assert = require("node:assert/strict");
const path = require("node:path");
const app = path.resolve(process.argv[2]);
const data = require(app + "/scenes");
const steps = Number(process.argv[4]);
const events = [];
const world = require(path.resolve(process.argv[3]));
let calls = 0;
data.$native = (op, arg) => { calls++; return world(op, arg); };
data.$log = line => events.push(line);
assert.equal(data.process_rays, true);
if (process.argv.includes("--reference")) data.process_rays = false;
assert.equal(data.clock.ticks, 60);
assert.ok(steps === 1 || steps === data.clock.steps);
assert.ok(data.shape_streams.length > 0);
const tree = require(app + "/tree")(data, {});
const poses = new Map();
let items = 0;
const screen = {copySprite(){ items++; }, fillRect(){ items++; }};
const view = require(app + "/draw")(screen, data, 1);
function frame(x, y) {
    items = 0;
    const controls = view.controls(x === undefined ? [] : [{x,y}]);
    view.clear(controls.buttons);
    assert.ok(tree.step(steps/60, view.point(controls.points[0]), view.draw, null, controls.buttons));
    view.finish();
    tree.render3D((key, value) => poses.set(key, value));
    assert.ok(items <= 512);
}
frame();
assert.equal(tree.current_scene.name, "MainMenu");
frame(149,278);
frame();
assert.equal(tree.current_scene.name, "Alley");
const ball = tree.current_scene.get_node("Ball");
const pins = tree.current_scene.get_node("Pins2");
const manager = tree.globals.GameManager;
assert.equal(pins.pins.length, 10);
assert.equal(manager.players[0], ball.thrower);
assert.equal(ball.thrower.score, 0);
frame();
assert.equal(pins.pins.filter(p => p.ray.is_colliding()).length, 10);
function roll(charge) {
    for (let i=0; i<charge; i+=steps) frame(969,455);
    assert.ok(ball.throw_multiplier > 0);
    const start = poses.get(8);
    const visible = poses.get(69);
    frame();
    assert.equal(ball.launched, true);
    assert.equal(ball.freeze, false);
    assert.notEqual(poses.get(69), visible);
    let travel = 0;
    for (let i=0; i<960 && ball.launched; i+=steps) {
        frame();
        travel = Math.max(travel, poses.get(8)-start);
    }
    assert.equal(ball.launched, false);
    frame();
    assert.ok(ball.timer.is_stopped());
    assert.equal(ball.freeze, true);
    assert.ok(Math.abs(ball.position[2]-ball.init_pos[2]) < 0.01);
    return travel;
}
if (process.argv.includes("--miss")) {
    roll(steps);
    assert.equal(ball.thrower.score, 0);
    assert.equal(ball.thrower.throws, 1);
    assert.equal(pins.ball, ball);
    console.log("PinPal: lançamento fraco e retorno pelo Timer OK");
    process.exit(0);
}
for (let i=0; i<56; i+=steps) frame();
assert.ok(roll(68) > 10000);
const first = ball.thrower.score;
assert.ok(first > 0 && first < 10);
assert.equal(pins.pins.filter(p => !p.active && !p.visible).length, first);
assert.equal(ball.thrower.throws, 1);
assert.ok(roll(68) > 10000);
assert.equal(manager.frames, 1);
assert.equal(ball.thrower.throws, 0);
assert.ok(ball.thrower.score >= first && ball.thrower.score <= 10);
assert.ok(pins.pins.every(p => p.active && p.visible && !p.fallen));
assert.equal(manager.ui.get_node("Score").text, "Score: " + ball.thrower.score);
assert.ok(events.includes("Throw 1") && events.includes("Throw 2"));
const position = ball.position.slice();
frame(60,200);
assert.ok(ball.position[0] < position[0]);
frame(960,120);
assert.ok(ball.rotation[1] > 0);
console.log(JSON.stringify({steps, calls, events, first, score:ball.thrower.score}));

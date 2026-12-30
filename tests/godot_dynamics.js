// Compare the exported tree and the same C++ worlds used in the preview to
// the installed Godot runtime. The solvers do not share a numerical trajectory.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const [app, addon, reference] = process.argv.slice(2);
const expected = JSON.parse(fs.readFileSync(reference,"utf8"));
const data = require(app+"/scenes");
const native = require(addon);
const create = require(app+"/tree");
// A regular S31 firmware can have the same API number without CLRN.
let awake,diagnostic,exited;
require("node:vm").runInNewContext(fs.readFileSync(app+"/main.js","utf8"), {
    require:()=>data,
    System:{
        keepAwake(value) { awake=value; },
        setNativeCanvas(){}, fillScreen(){}, setTextDatum(){}, setTextColor(){}, setTextSize(){},
        drawString(text){ diagnostic=text; }, delay(){}, print(){}, useSprite(){},
        exitApp(){ exited=true; }
    }
});
assert.match(diagnostic,/CLRN/);
assert.equal(awake,false);
assert.equal(exited,true);
let calls = 0;
data.$native = function(op,v) {
    if(op===1) { assert.equal(v,expected.ticks); calls++; }
    return native(op,v);
};
assert.deepEqual(data.engines,expected.engines);
assert.equal(data.physics2d.ticks,expected.ticks);
assert.equal(data.clock.ticks,expected.ticks);
assert.equal(data.clock.steps,data.physics2d.steps);
assert.deepEqual(Object.keys(data.licenses).sort(),expected.engines.slice().sort());
assert.ok(require(app+"/app.json").requires.includes("native"));
const binary = fs.readFileSync(app+"/world.bin");
assert.equal(require("node:crypto").createHash("sha256").update(binary).digest("hex"),data.world_sha256);
assert.equal(fs.existsSync(app+"/c3d.bin"),!!data.bullet);
const near=(a,b,tolerance)=>assert.ok(Math.abs(a-b)<=tolerance, a+" vs "+b);
const mixed=expected.engines.length===2;
if(mixed) {
    assert.equal(data.pose_packet,true);
    assert.equal(data.canvas_packet,true);
}
const traces=[[],[]];
for(let run=0;run<(mixed?4:2);run++) {
    if(run>=2) data.$packet=()=>native(109,0);
    let lastYaw=0;
    const tree=create(data,{}), root=tree.current_scene;
    const ball=root.get_node("Ball"), door=root.get_node_or_null("Door");
    const player=root.get_node_or_null("Player"), ray=root.get_node_or_null("Ray");
    if(mixed) assert.deepEqual(ball.position,[90,40]);
    if(run>=2) {
        const first=tree.render3D();
        assert.equal(first.length,48);
        assert.equal(first.readInt16LE(0),270);
        assert.equal(first.readInt16LE(2),148);
        assert.equal(first.readUInt32LE(4),24+24*65536);
        assert.equal(first.readUInt16LE(14),65535);
        assert.equal(first.readUInt16LE(46),door.body3.meshes[0]);
        // Both canvas rectangles must be replayed on alternating buffers.
        assert.deepEqual(tree.render3D(),first.subarray(0,32));
    }
    calls=0;
    tree.paused=true;
    tree.step(0.1,null);
    assert.equal(calls,0);
    tree.paused=false;
    // Sample at 30 FPS as well as at the project's own tick frequency.
    const frames=(run%2)?30:expected.ticks;
    let maxAngle=0, maxDeviation=0;
    for(const sample of expected.samples) {
        for(let j=0;j<frames/2;j++) {
            tree.step(1/frames,null);
            if(mixed) {
                const trace=traces[run%2];
                const state=[ball.position,ball.linear_velocity,door.position,door.rotation,root.hits];
                if(run<2) trace.push(state);
                else {
                    assert.deepEqual(state,trace.shift());
                    const packet=tree.render3D();
                    assert.ok(packet.length===32 || packet.length===48);
                    near(packet.readInt16LE(2),Math.round(ball.position[1])+108,1);
                    if(packet.length===48) lastYaw=packet.readInt16LE(40);
                    near(lastYaw,Math.round(door.rotation[1]*10430.37835),1);
                }
            }
            if (door) maxAngle=Math.max(maxAngle,door.rotation[1]);
        }
        assert.equal(root.hits,sample.hits);
        near(ball.position[1],sample.y,player?0.08:3);
        if(ray) assert.equal(ray.get_collider().name,sample.ray);
        if(player) {
            assert.equal(player.is_on_floor(),sample.floor);
            near(player.position[1],sample.player_y,0.01);
            near(ray.get_collision_point()[1],0,0.01);
        }
        if(door) {
            assert.ok(door.rotation[1]>=-0.05 && door.rotation[1]<=1.48);
            maxDeviation=Math.max(maxDeviation,Math.abs(door.rotation[1]-sample.angle));
        }
    }
    assert.equal(calls,expected.ticks*3);
    if(door) {
        assert.ok(maxAngle>1.2 && maxAngle<1.49);
        console.log("Desvio angular máximo nas amostras",maxDeviation.toFixed(3),"rad");
    } else {
        if(player) {
            // The test floor is stationary in the fixture. Move its anchor
            // horizontally to exercise the platform transfer and floor snap.
            const floor=root.get_node("Floor");
            const startX=player.position[0];
            floor.position[0]+=0.1;
            tree.step(1/frames,null);
            near(player.position[0],startX+0.1,0.005);
            player.position[1]=0.56;
            player.velocity=[0,0,0];
            player.move_and_slide();
            assert.equal(player.is_on_floor(),true);
            near(player.position[1],0.5,0.01);
        }
        const start=ball.position[1];
        root.set_ball_frozen(true);
        for(let i=0;i<10;i++) tree.step(1/frames,null);
        near(ball.position[1],start,0.01);
        root.set_ball_frozen(false);
        ball.sleeping=false;
        ball.collision_mask=0;
        for(let i=0;i<frames/2;i++) tree.step(1/frames,null);
        assert.ok(player?ball.position[1]<0:ball.position[1]>300);
        ball.add_constant_force(player?[0,3,0]:[0,3],player?[2,0,0]:[2,0]);
        assert.equal(ball.constant_force[1],3);
        assert.equal(player?ball.constant_torque[2]:ball.constant_torque,6);
    }
    native(0,0);
    console.log(root.name, expected.ticks+" Hz", frames+" FPS", "OK");
}

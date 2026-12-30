"use strict";
const assert=require("node:assert/strict");
const [app,addon,file,iterations,fps]=process.argv.slice(2);
const samples=require(file), ticks=samples.length;
const data=require(app+"/scenes");
assert.equal(data.physics2d.ticks,ticks);
assert.equal(data.physics2d.solver_iterations,+iterations);
assert.equal(data.physics2d.solver_iterations3,+iterations);
// Projects without joints must initialize both native solvers too.
const native=require(addon),configured=[];
data.$native=(op,arg)=>{
    if((op&255)===187) configured.push([op>>8,arg]);
    return native(op,arg);
};
const tree=require(app+"/tree")(data,{}),scene=tree.current_scene;
assert.deepEqual(configured,[[2,+iterations],[3,+iterations]]);
const worst=[0,0,0,0,0], fields=["x","y","vx","vy","spin"];
for(let frame=1;frame<=+fps;frame++) {
    tree.step(1/fps,null);
    const tick=frame*ticks/fps;
    assert.equal(scene.tick,tick);
    const sample=samples[tick-1];
    assert.equal(Object.keys(sample).length,26);
    for(const [name,ref] of Object.entries(sample)) {
        const body=scene.get_node(name);
        if(name.endsWith("_4")) assert.equal(body.calls,tick);
        const spin=Array.isArray(body.angular_velocity)?body.angular_velocity[2]:body.angular_velocity;
        const actual=ref.length===1?[spin]:[...body.position.slice(0,2),...body.linear_velocity.slice(0,2),spin];
        for(let k=0;k<ref.length;k++) {
            const field=ref.length===1?4:k;
            const error=Math.abs(actual[k]-ref[k]);
            const tolerance=name.startsWith("Load")?0.0001:field===4?0.001:name.startsWith("Free2")?0.01:0.001;
            assert.ok(error<=tolerance,`${ticks} Hz, tick ${tick}, ${name} ${fields[field]}: ${actual[k]} vs ${ref[k]}`);
            worst[field]=Math.max(worst[field],error);
        }
    }
}
console.log("Integration",ticks,"Hz",fps,"FPS, peak errors",worst);

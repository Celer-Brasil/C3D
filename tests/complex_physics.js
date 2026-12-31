"use strict";
const assert=require("node:assert/strict");
const [app,addon,file]=process.argv.slice(2);
const data=require(app+"/scenes"),reference=require(file);
const {engine,steps,cases}=reference;
data.$native=require(addon);
assert.equal(!!data.physics2d.jolt,engine==="Jolt Physics");
if(data.physics2d.jolt) assert.equal(data.physics2d.jolt.faces,reference.faces);
const create=require(app+"/tree");
assert.equal(steps.length,60);
const coupled=reference.suite==="coupled";
const support=reference.suite==="support";
const repeat=reference.suite==="repeat";
const middle=repeat||reference.suite==="middle";
const removals=repeat?[0,20,40].map(offset=>reference.phase+offset):[12,32];
const gap=repeat?reference.gap:1;
const branch=middle||reference.suite==="branch";
const columns=reference.suite==="columns";
assert.equal(cases.length,coupled||support||columns||branch?0:81);
// Vertical half-extent of the rotating unit square/cube. In 3D the Y
// row of Godot's YXZ basis is independent of yaw. Use metres in both.
function halfHeight(sample) {
    const x=sample.length===6?0:sample[6],z=sample.length===6?sample[4]:sample[8];
    return (Math.abs(Math.sin(x))+Math.abs(Math.cos(x))*(Math.abs(Math.sin(z))+Math.abs(Math.cos(z))))/2;
}
for(const [index,state] of steps.entries()) {
    if(branch) {
        const tick=index+1;
        const missing=middle?removals.some(i=>i<=tick && tick<i+gap):[12,13,32,33].includes(tick);
        assert.equal(Object.keys(state).length,missing?24:26);
        for(const dim of [2,3]) {
            const down=dim===2?1:-1,unit=dim===2?100:1;
            for(const key of ["Beam","Upper","High","PillarL","PillarR","Span","Cargo","Root",middle?"Fresh":"Layer","Hit","Overlap","Drop"])
                assert.equal(state[key+dim].length,dim===2?6:12);
            const fresh=state[(middle?"Layer":"Fresh")+dim];
            assert.equal(!fresh,missing);
            if(middle && removals.some(i=>i<tick && tick<=i+gap)) {
                if(!missing) assert.equal(fresh[dim],0);
                // The upper box may still be moving upwards when released.
                // Check free fall from its actual incoming velocity.
                const top=steps[index-1]["Fresh"+dim],root=steps[index-1]["Root"+dim];
                const before=down*top[dim+1]/unit;
                const after=down*state["Fresh"+dim][dim+1]/unit;
                // With a long absence the top can strike the bottom box
                // directly. The differential still checks every component.
                if(down*(root[1]-top[1])/unit>halfHeight(top)+halfHeight(root))
                    assert.ok(Math.abs(after-(before*(1-0.1/60)+9.8/60))<1e-6);
            } else if(!middle && (index===13||index===33)) assert.equal(fresh[dim],-0.25*unit);
            for(const [low,high] of [["Beam","Upper"],["Upper","High"],["PillarL","Span"],["PillarR","Span"],["Span","Cargo"]])
                assert.ok(down*(state[low+dim][1]-state[high+dim][1])>0.96*unit);
        }
        continue;
    }
    assert.equal(Object.keys(state).length,columns?32:support?48:coupled?25:8);
    if(support) for(const prefix of ["Base","Middle","Top","Ramp","Hold","Edge","Left","Right","Push","Load","Near","Far",
                                     "Tilt","Lip","Lower","Cap","Foot","Core","Neck","Crown","Plinth","Block","Tier","Peak"]) {
        assert.equal(state[prefix+"2"].length,6);
        assert.equal(state[prefix+"3"].length,12);
    }
    if(coupled) {
        for(const name of ["Link2A","Link2B","Link2C","Sled","Split","Flat","Spin2","Skid"]) assert.equal(state[name].length,6);
        for(const name of ["Link3A","Link3B","Link3C","Corner","Drift","Axes","Twist","TwistLocked","BendLocked",
                           "Reverse","Gentle","Ice","Side","Spin","Crate","Wide","Roll"])
            assert.equal(state[name].length,12);
    }
}
if(branch) {
    assert.ok(steps[0].Hit2[1]>1930 && steps[0].Hit3[1]<-19.30);
    assert.ok(steps[1].Hit2[1]<1907 && steps[59].Hit3[1]>-19.021);
    assert.ok(steps[4].High2[2]>0 && steps[5].High2[2]<0);
    if(repeat && reference.phase===3 && gap===5) {
        // The first landing transfers vertical momentum to the new support.
        // Both 3D boxes accelerate together, then reverse their spin.
        assert.ok(steps[7].Fresh2[3]>129 && steps[7].Layer2[3]===0);
        assert.ok(steps[8].Fresh2[3]<83 && steps[8].Layer2[3]>80);
        for(const key of ["Layer3","Fresh3"])
            assert.ok(steps[8][key][11]>0.22 && steps[11][key][11]<-0.003);
    }
    if(repeat && gap===7 && reference.phase===4) {
        // The third landing tilts the support independently of the upper box.
        assert.ok(steps[53].Layer2[4]<-0.01 && steps[54].Layer2[4]>0.01);
        assert.ok(steps[54].Fresh2[4]<-0.005);
    }
    if(repeat && gap===7 && reference.phase===13) {
        // Spin about X reverses on tick 23, not on the initial impact.
        assert.ok(steps[21].Fresh3[9]>0.00028 && steps[22].Fresh3[9]<-0.011);
        assert.ok(steps[21].Layer3[11]<-0.028 && steps[21].Fresh3[11]<-0.037);
    }
    if(repeat && gap===15 && reference.phase===2) {
        // The upper rectangle passes the side of the replacement, still falling.
        assert.ok(steps[57].Fresh2[3]>350 && steps[57].Fresh2[4]>0.1);
        assert.ok(steps[57].Layer2[4]<-0.16);
    }
    if(repeat && engine==="GodotPhysics3D") {
        // The base rocks under a deep landing. In the next two cases the
        // upper box also reaches the base while the middle body is absent.
        if(gap===14 && reference.phase===3)
            assert.ok(steps[58].Root3[1]<-39.08 && steps[58].Root3[11]>0.89);
        if(gap===16 && reference.phase===3)
            assert.ok(steps[59].Root3[11]<-0.12 && steps[59].Fresh3[11]>1.94);
        if(gap===18 && reference.phase===2)
            assert.ok(steps[59].Fresh3[6]>0.63 && steps[59].Fresh3[4]>0);
    }
    if(middle && (!repeat || (gap===1 && reference.phase===7)) && engine==="GodotPhysics3D") {
        // Both bodies should reverse spin as the lower branch takes the load
        // after the second (and any later) replacement.
        for(const i of removals.slice(1)) for(const key of ["Layer3","Fresh3"]) {
            assert.ok(steps[i+1][key][11]>0.007 && steps[i+2][key][11]<-0.004);
        }
    }
    if(engine==="Jolt Physics") {
        if(middle) {
            for(const i of removals) {
                assert.ok(steps[i+1].Fresh3[4]<-0.02 && steps[i+2].Fresh3[4]>0);
            }
        } else assert.ok(steps[17].Fresh3[3]>0 && steps[37].Fresh3[3]<0 && steps[38].Fresh3[3]>0);
        assert.ok(steps[1].Hit3[7]<-0.0008);
    }
}
if(columns) {
    const phases=new Set();
    for(let i=0;i<8;i++) {
        for(const prefix of ["Foot","Core","Neck","Crown"])
            for(const state of steps) assert.equal(state[prefix+"3_"+i].length,12);
        const speed=steps.map(state=>state["Crown3_"+i][3]);
        const changes=speed.flatMap((v,k)=>k && speed[k-1]*v<0?[k+1]:[]);
        assert.equal(changes.length,5);
        assert.equal(changes[0],6);
        phases.add(changes[1]);
    }
    // A different order of the constraints changes the return time.
    assert.deepEqual([...phases].sort(),[17,18,19]);
}
if(support) for(const dim of [2,3]) {
    // Check the reference itself. A missing floor or a frozen pair must fail
    // even if the exported scene reproduces that mistake.
    const unit=dim===2?100:1,down=dim===2?1:-1,last=steps.at(-1);
    const delta=(name,axis)=>(last[name+dim][axis]-steps[0][name+dim][axis])/unit;
    assert.ok(delta("Ramp",0)>0.7 && down*delta("Ramp",1)>0.2);
    assert.ok(Math.hypot(delta("Hold",0),delta("Hold",1))<0.01);
    assert.ok(down*delta("Edge",1)>1.5 && down*last["Edge"+dim][dim===2?4:8]>0.7);
    assert.ok(down*delta("Lip",1)>1.5 && down*last["Lip"+dim][dim===2?4:8]<-0.7);
    assert.ok(delta("Tilt",0)>0.9 && down*delta("Tilt",1)>0.25);
    for(const slope of ["Ramp","Tilt"]) {
        const spin=steps.map(state=>state[slope+dim].at(-1));
        if(dim===3 && engine==="Jolt Physics") assert.ok(spin.every(w=>Math.abs(w)<0.001));
        else assert.ok(Math.min(...spin)<-0.15 && Math.max(...spin)>0.15);
    }
    for(const state of steps) {
        for(const [low,high] of [["Base","Middle"],["Middle","Top"],["Lower","Cap"],
                                 ["Foot","Core"],["Core","Neck"],["Neck","Crown"],
                                 ["Plinth","Block"],["Block","Tier"],["Tier","Peak"]])
            assert.ok(down*(state[low+dim][1]-state[high+dim][1])>0.97*unit);
    }
    // The staggered tower starts with a shove to the left. The top must
    // reverse direction after the impulse reaches the supporting boxes.
    const lateral=steps.map(state=>state["Crown"+dim][dim]/unit);
    assert.ok(lateral[0]<-0.1 && Math.max(...lateral)>0.05);
    // The second tower has a double-mass base and half-mass top moving
    // in the opposite direction, along Z in 3D.
    const weighted=steps.map(state=>state["Peak"+dim][dim===2?2:5]/unit);
    assert.ok(weighted[0]>0.1 && Math.min(...weighted)<-0.04);
    if(dim===2) {
        // Only count crossings that clear one Q16.16 step on both sides.
        const crossings=v=>v.flatMap((x,i)=>i && x*v[i-1]<0 &&
            Math.min(Math.abs(x),Math.abs(v[i-1]))>1/65536 ? [i+1] : []);
        assert.deepEqual(crossings(lateral),[9,18,28,38,48,57]);
        assert.deepEqual(crossings(weighted),[8,14,21,28,34,41,47,54]);
    }
    if(dim===3 && engine==="Jolt Physics") {
        assert.equal(lateral.findIndex(v=>v>0)+1,6);
        assert.equal(weighted.findIndex(v=>v<0)+1,4);
        assert.ok(lateral[10]>0.11 && lateral[21]<-0.07 && lateral[32]>0.03);
    }
    if(dim===3 && engine==="GodotPhysics3D") {
        const peak=(name,axis)=>Math.max(...steps.map(state=>Math.abs(state[name][axis])));
        assert.ok(peak("Top3",3)>0.13 && peak("Cap3",11)>0.1);
        assert.ok(peak("Middle3",11)>0.08 && peak("Base3",11)<0.01);
        assert.ok(steps[10].Top3[3]<-0.04 && steps[17].Top3[3]>0.13);
    }
    // The high-grip pair passes within the speculative contact distance
    // without geometric overlap. Jolt resolves a rounded edge speculatively.
    const travel=dim===2?0:2;
    assert.ok(steps[0]["Near"+dim][travel]<steps[0]["Far"+dim][travel]);
    assert.ok(last["Near"+dim][travel]>last["Far"+dim][travel]);
    const grazing=dim===3 && engine==="Jolt Physics";
    assert.ok(last["Near"+dim][dim+travel]>2.4*unit);
    assert.ok(last["Far"+dim][dim+travel]<-2.4*unit);
    assert.equal(steps.findIndex(state=>Math.abs(state["Near"+dim][dim+1])>0.1*unit),grazing?21:-1);
    if(grazing) assert.ok(last.Near3[9]>0.03 && last.Far3[9]>0.12);
    const hit=name=>steps.findIndex(state=>state[name+dim][dim]<1.5*unit)+1;
    assert.equal(hit("Left"),32);
    assert.equal(hit("Push"),dim===3 && engine==="Jolt Physics"?21:22);
    assert.ok(last["Left"+dim][dim]<0 && last["Right"+dim][dim]>0);
    assert.ok(Math.abs(last["Push"+dim].at(-1))>0.3);
}
if(coupled) {
    // Ensure the comparison exercises rocking, twisting, and a slower
    // material that is still sliding at the end of the capture.
    assert.ok(steps[59].Ice[3]>0.5);
    assert.ok(steps[0].Spin[10]>0.8 && Math.abs(steps[59].Spin[10])<0.001);
    assert.ok(steps[3].Spin2[5]<-0.25 && steps[5].Spin2[5]>0.25);
    if(engine==="GodotPhysics3D")
        assert.ok(steps[9].Drift[11]<-0.2 && steps[12].Drift[11]>0.3);
    const angles=steps.map(({Link2B:b,Link2C:c})=>Math.atan2(b[0]-c[0],c[1]-b[1]));
    assert.ok(Math.min(...angles)<-0.16 && Math.max(...angles)>0.07);
    assert.ok(Math.abs(steps[8].Corner[5])<0.001 && steps[10].Corner[5]>4);
    // Confirm that the reference actually stopped across the seam and
    // moved entirely onto the second material after the impulse.
    assert.ok(Math.abs(steps[29].Split[2])<0.005 && Math.abs(steps[29].Split[0]+1600)<40);
    assert.ok(steps[59].Split[0]>-1560);
    for(const [name,index] of [["Sled",2],["Corner",5]])
        assert.ok(steps[29][name][index]>0 && steps[31][name][index]<0);
}
assert.equal(data.physics2d.ticks,60);
// Each entry gives the frame duration and the expected number of ticks.
// The variable cadence carries half a tick across a two-tick frame.
const schedules=[["60 FPS",[[1/60,1]]],["30 FPS",[[1/30,2]]]];
if(support||columns||branch) schedules.push(["variable frames",[[1/120,0],[1/30,2],[1/120,1]]]);
for(const [cadence,frames] of schedules) {
    // Recreate the world in the same native module to exercise joint teardown.
    const tree=create(data,{}),scene=tree.current_scene;
    if(repeat) {scene.first_swap=reference.phase;scene.gap=gap;}
    const report=require("./complex_check")(scene,reference);
    let tick=0;
    for(let frame=0;tick<steps.length;frame++) {
        const [dt,count]=frames[frame%frames.length];
        tree.step(dt,null);
        tick+=count;
        assert.equal(scene.tick,tick);
        assert.equal(report.steps,tick);
    }
    report.checkQueries();
    assert.equal(report.steps,steps.length);
    assert.equal(report.queries,cases.length);
    assert.equal(report.error,"",engine+" "+cadence+" phase "+reference.phase+" gap "+gap+" "+report.error);
    console.log(engine,repeat?"(first swap "+reference.phase+", gap "+gap+")":middle?"(support replacement)":columns?"(8 columns)":reference.faces?"(custom settings)":"",cadence+",",steps.length,"steps,",
        cases.length,"queries.",repeat?"Peak velocity errors (px/s, rad/s)":support||columns||branch?"Peak position errors (px, m)":"Peak absolute errors",report.peak);
}

// Stress repeated removals in both profiles, including the 8-bit Jolt generation wrap.
// Replay only the fixture's event clock, keeping the same live physics world.
if(middle && !repeat) {
    const tree=create(data,{}),scene=tree.current_scene;
    for(let cycle=0;cycle<260;cycle++) {
        const old=[scene.get_node("Layer2"),scene.get_node("Layer3")];
        scene.tick=0;
        for(let frame=1;frame<=10;frame++) {
            tree.step(1/30,null);
            for(const dim of [2,3]) {
                const node=scene.get_node_or_null("Layer"+dim);
                if(frame===6) assert.ok(!node);
                else if(frame>6) {
                    assert.ok(node && node!==old[dim-2]);
                    assert.ok(node.position.concat(node.rotation,node.linear_velocity,node.angular_velocity).every(Number.isFinite));
                } else assert.equal(node,old[dim-2]);
            }
        }
        assert.equal(scene.tick,20);
    }
    console.log("260 support replacements in one world OK");
}

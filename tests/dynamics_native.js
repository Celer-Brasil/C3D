"use strict";
// Exercise ownership, filters, sensors, convex casts and streamed vertex storage.
const assert=require("node:assert/strict");
const call=require(process.argv[2]);
const bridge=require("../platforms/godot/dynamics/bridge");
const w=bridge(call);
function body(dim,kind,p,shape,extra={}) {
    return w.add({dim,kind,p,layer:1,mask:1,shapes:[{p:[0,0,0],half:[1,1,1],...shape}],...extra});
}
function run(n) { for(let i=0;i<n;i++) w.step(60); }
function near(actual,expected,eps=0.03) {
    assert.ok(Math.abs(actual-expected)<=eps,actual+" vs "+expected);
}
// Clockwise from above. Both Godot 3D backends let a body enter through
// the back unless the concave shape explicitly requests two-sided contact.
// No gravity or bounce: penetration recovery must not launch the body.
for(const kind of [1,2]) for(const two of [false,true]) for(const side of [1,-1]) {
    body(3,0,[0,0,0],{kind:6,backface_collision:two,
        vertices:[[-5,0,-5],[5,0,-5],[0,0,5]]});
    const box=body(3,1,[0,1.5*side,0],{kind,half:[.5,.5,.5]},
        {gravity_scale:0,velocity:[0,-3*side,0]});
    for(let i=0;i<120;++i) w.step(120);
    if(!two && side<0) {
        assert.ok(w.read(box+17)>1.4);
        near(w.read(box+23),3,.001);
    } else {
        near(w.read(box+17),side*.5,.021);
        near(w.read(box+23),0,.001);
    }
    w.close();
}
// A chassis can have its mass center below the geometric center.
{
    const base=body(3,1,[0,0,0],{kind:1,p:[0,1,0],half:[1,2,3]},{mass:3});
    const node={spatial:true,$base:base,center_of_mass_mode:1};
    function check(expected) {
        w.mass(node,true);
        expected.forEach((value,i)=>near(w.read(base+138+i),value,0.0001));
    }
    check([16,10,8]);
    node.center_of_mass=[0,1,0];
    check([13,10,5]);
    node.inertia=[0,12,0];
    check([13,12,5]);
    w.close();
}
// Uniform density splits the mass 3:6. The second box is rotated by 90°.
{
    const base=w.add({dim:3,kind:1,p:[0,0,0],layer:1,mask:1,mass:9,shapes:[
        {kind:1,p:[0,1,0],half:[1,1,1]},
        {kind:1,p:[0,-0.5,0],half:[2,1,1],r:[0,0,Math.PI/2]}
    ]});
    w.mass({spatial:true,$base:base,center_of_mass_mode:1},true);
    [16.5,6,16.5].forEach((value,i)=>near(w.read(base+138+i),value,0.0001));
    w.close();
}
// A Q16 quaternion can lose unit length. For a pure Z turn the half-angle
// gives an independent oracle for the lazy view, regardless of its norm.
{
    const base=body(3,1,[0,0,0],{kind:1},{r:[0,0,Math.PI/2]});
    const view={$base:base};
    w.bindView(view,{dim:3,kind:1,meshes:[]},{});
    run(1);
    const angle=2*Math.atan2(w.read(base+21),w.read(base+30));
    near(angle,Math.PI/2,0.00004);
    near(view.rotation[2],angle,1e-12);
    w.close();
}
for(let cycle=0;cycle<3;cycle++) {
    const floor=body(2,0,[0,0],{kind:1,half:[2,0.1],one_way:true});
    const sensor=body(2,3,[0,0],{kind:2,half:[1,0]});
    const ball=body(2,1,[0,1],{kind:2,half:[0.15,0]},{velocity:[0,-8]});
    run(18);
    assert.ok(w.read(ball+17)<-0.5);
    assert.ok(w.contacts(sensor).some(d=>d.kind===0));
    run(115);
    near(w.read(ball+17),-0.25);
    w.remove(floor);
    const edge=body(2,0,[0,0],{kind:6,points:[[-2,0],[2,0]]});
    assert.equal(edge,floor);
    run(30);
    near(w.read(ball+17),-0.15);
    w.close();

    const hull=[[-1,0,1],[-1,0,-1],[1,0,-1],[1,0,1],[0,1,0]];
    const triangles=[[-3,0,-3],[-3,0,3],[3,0,-3],[3,0,-3],[-3,0,3],[3,0,3]];
    for(const shape of [{kind:6,vertices:triangles},{kind:7,plane:[0,1,0,0]}]) {
        const base=body(3,0,[0,0,0],shape,{layer:2147483648,mask:0});
        const box=body(3,1,[0,3,0],{kind:5,vertices:hull},{mask:2147483648});
        run(150);
        near(w.read(box+17),0,0.05);
        assert.ok(w.ray(3,[0,2,0],[0,-3,0],2147483648,box,1));
        assert.ok(!w.ray(3,[0,2,0],[0,-3,0],1,box,1));
        assert.equal(call(box+102,0)&15,15);
        assert.equal(call(box+102,0)&15,0);
        w.remove(box); w.remove(base);w.close();
    }
    for(const dim of [2,3]) {
        const sign=dim===2?1:-1;
        body(dim,0,[0,0,0],{kind:1,half:[1,0.1,1]});
        const id=body(dim,1,[0,-sign,0],{kind:2,half:[0.15,0,0]},{mask:0});
        run(50);
        assert.ok(sign*w.read(id+17)>0.1,"Static mask must not stop the body");
        w.close();
    }
}
// Compare every exposed component after each tick, in both creation orders.
// Include friction, angular motion and a stack that requires Bullet's fallback.
function contactTrace(enabled,reverse,stack) {
    call(251,enabled);
    const floor=()=>body(3,0,[0,-0.1,0],{kind:1,half:[20,0.1,5]});
    if(!reverse) floor();
    const ids=[];
    for(let i=0;i<16;i++) {
        ids.push(body(3,1,[stack?0:i-8,0.25+(stack?0.51*i:0.02*i),0],
            {kind:1,half:[0.25,0.25,0.25]},
            {can_sleep:false,friction:0.7,velocity:[0,-0.3,stack?0:0.4],spin:[0,0.1,0]}));
    }
    if(reverse) floor();
    const trace=[];
    for(let i=0;i<120;i++) {
        run(1);
        for(const id of ids) {
            call(id+102,0);
            for(let k=0;k<13;k++) trace.push(call(id+112+k,0));
        }
    }
    if(enabled && !stack) assert.ok(call(251,-1)>0);
    w.close();
    return trace;
}
for(const reverse of [false,true]) for(const stack of [false,true])
    assert.deepEqual(contactTrace(1,reverse,stack),contactTrace(0,reverse,stack));
call(251,1);
// Fill the transfer area with the largest supported mixed packet.
// Its two endpoints use different scratch offsets. No record may be split.
w.initViews({size:[1024,600],scale:1});
const marker=body(2,0,[1,1],{kind:1});
const prop=body(3,0,[1,2,3],{kind:1});
for(let i=0;i<96;i++) {
    call(32,i*65536); call(33,-65536); call(34,24|(24<<16));
    assert.equal(call(marker+107,0x80000000|i),1);
}
assert.equal(call(prop+106,64),0);
for(let i=0;i<64;i++) assert.equal(call(prop+106,i),1);
assert.equal(call(marker+107,0),0);
const packet=call(109,0);
assert.equal(packet.length,2560);
for(let i=0;i<96;i++) {
    assert.equal(packet.readInt16LE(16*i),100+i);
    assert.equal(packet.readInt16LE(16*i+2),99);
    assert.equal(packet.readUInt32LE(16*i+8),0x80000000+i);
}
for(let i=0;i<64;i++) assert.equal(packet.readUInt16LE(16*(96+i)+14),i);
assert.deepEqual(call(109,0),packet.subarray(0,96*16));
w.close();
assert.equal(call(109,0).length,0);
// Native queries are shared by casts, direct space and script exceptions.
for(const dim of [2,3]) {
    const target=body(dim,0,[0,0,0],{kind:1});
    const scale=dim===2?100:1, p=[0,3*scale,0],to=[0,-3*scale,0],origin=[0,0,0];
    const cast=(kind,from=p,end=to,opt={})=>w.query(dim,from,end,0,{kind,half:[0.25,0.25,0.25]},opt,32);
    assert.equal(cast(0,origin,origin).length,1);
    assert.equal(cast(-1,p,to,{collision_mask:2}).length,0);
    const inside=cast(-1,origin,to,{hit_from_inside:true})[0];
    assert.deepEqual(inside.normal,new Array(dim).fill(0));
    for(const kind of [-1,1,2,3,...(dim===3?[4]:[])]) {
        const h=cast(kind)[0];
        near(h.fraction,(kind<0?2:1.75)/6,0.035);
        near(h.normal[1],1);
        if(kind>0) assert.equal(cast(kind,origin,origin)[0].fraction,0);
    }
    w.close();
}

// Read individual solver contacts in Godot units, independent of signals.
for(const dim of [2,3]) {
    const sign=dim===2?1:-1;
    const fixed=body(dim,0,[0,0,0],{kind:1,half:[2,0.1,2]});
    const ball=body(dim,1,[0,-sign,0],{kind:2,half:[0.25,0,0]});
    run(30);
    assert.ok(call(ball+142,-1)>0);
    const hit=w.contact(ball,0);
    near(hit.local_normal[1],-sign);
    near(hit.collider_position[1],-sign*(dim===2?10:0.1),dim===2?1.1:0.01);
    assert.ok(hit.impulse[1]*sign<0);
    assert.equal(hit.local_shape,0);
    assert.equal(hit.collider_shape,0);
    assert.equal(w.lookup(hit.collider).kind,0);
    const pairs=[];
    assert.equal(w.contacts(ball,pairs).length,1);
    assert.equal(pairs[0].points,call(ball+142,-1));
    assert.equal(pairs[0].local,hit.local_shape);
    assert.equal(pairs[0].remote,hit.collider_shape);
    assert.equal(w.contacts(ball,[],pairs),null);
    assert.equal(call(ball+134,1+(fixed>>8)),1);
    run(50);
    assert.equal(call(ball+142,-1),0);
    assert.ok(sign*w.read(ball+17)>0.2);
    w.close();
}
// Shape indices above 255 use the full registers instead of the packed fields.
for(const dim of [2,3]) {
    const sign=dim===2?1:-1;
    body(dim,0,[0,0,0],{index:300,kind:1,half:[2,0.1,2]});
    const ball=body(dim,1,[0,-sign,0],{index:19,kind:2,half:[0.25,0,0]});
    run(30);
    const pairs=[];
    assert.equal(w.contacts(ball,pairs).length,1);
    assert.equal(pairs[0].local,19);
    assert.equal(pairs[0].remote,300);
    w.close();
}
// Signed material mixing and a stationary conveyor reversing direction.
for(const dim of [2,3]) {
    const sign=dim===2?1:-1;
    for(const absorbent of [true,false]) {
        body(dim,0,[0,0,0],{kind:1,half:[4,0.1,4]},{bounce:0.7});
        const ball=body(dim,1,[0,-sign,0],{kind:2,half:[0.15,0,0]},
            {velocity:[0,4*sign,0],bounce:0.3,node:{physics_material_override:{absorbent}}});
        run(14);
        near(-sign*w.read(ball+23),absorbent?1.7:5.05,0.15);
        w.close();
    }
    for(const rough of [true,false]) {
        const n={constant_linear_velocity:dim===2?[100,0]:[1,0,0],
            constant_angular_velocity:dim===2?0:[0,0,0],physics_material_override:{rough}};
        const floor=body(dim,0,[0,0,0],{kind:1,half:[4,0.1,4]},{friction:1,node:n});
        n.$base=floor;
        const box=body(dim,1,[0,-sign*0.32,0],{kind:1,half:[0.2,0.2,0.2]},
            {friction:0,lock_rotation:true});
        run(40);
        near(w.read(box+22),rough?1:0);
        near(w.read(floor+16),0);
        n.constant_linear_velocity[0]*=-1;
        w.configure(n);
        run(36);
        near(w.read(box+22),rough?-1:0);
        near(w.read(floor+16),0);
        w.close();
    }
}
console.log("Native dynamics OK");

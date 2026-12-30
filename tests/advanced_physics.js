"use strict";
const [folder,addon,oracle] = process.argv.slice(2);
const data=require(folder+"/scenes");
const assert=require("node:assert/strict");
data.$native=require(addon);
const tree=require(folder+"/tree")(data,{}),scene=tree.current_scene;
const get=name=>scene.get_node(name),car=get("Car"),wheel=get("Car/Wheel0");
const samples=[];
for(let i=1;i<=180;i++) {
    tree.step(1/60,null);
    if(i<75) continue;
    const sample={
        server:scene.verify_cloth(),cloth:get("Cloth").get_point_transform(8)[1],pin:get("Cloth").get_point_transform(0)[1],
        tick:i,floor:get("Ball").position[1],bone2:get("Rig2/Bone2").position[1],
        feet2:get("Feet2").position[1],feet3:get("Feet3").position[1],
        bone3:get("Rig/Simulation/Bone3").position[1],arm:get("Arm").get_hit_length(),
        tip:get("Arm/Tip").position[2],car_y:car.position[1],car_z:car.position[2],
        speed:car.linear_velocity[2],contact:wheel.is_in_contact(),rpm:wheel.get_rpm()
    };
    if([75,135,180].includes(i)) console.log("ADV",JSON.stringify(sample));
    samples.push(sample);
}
// Check the visible animation channels as well as the C++ point state.
const writes=new Map();
tree.render3D((key,value)=>writes.set(key,value));
const cloth=get("Cloth");
assert.equal(cloth.get_point_count(),9);
assert.ok(cloth.is_point_pinned(0) && !cloth.is_point_pinned(8));
assert.equal(writes.get((8<<14)|(cloth.mesh_slot<<8)|75),
    Math.round((samples.at(-1).cloth-cloth.position[1])*2048));
assert.equal(wheel.get_contact_body()?.name,"Road");
assert.ok(wheel.get_contact_normal()[1]>0.98);
assert.ok(get("Rig/Simulation").is_simulating_physics());
assert.equal(get("Rig/Simulation/Bone3").get_bone_id(),0);
assert.ok(get("Rig2/Bone2").is_simulating_physics());
assert.ok(get("Arm").remove_excluded_object(get("Wall").get_rid()));
const bone2=get("Rig2/Bone2");
bone2.set_bone2d_nodepath("");
bone2.set_bone2d_index(0);
cloth.set_point_pinned(8,true);
const held=cloth.get_point_transform(8);
get("Rig/Simulation").physical_bones_stop_simulation();
tree.step(1/60,null);
assert.ok(!get("Rig/Simulation").is_simulating_physics());
assert.equal(bone2.get_bone2d_nodepath(),"../Arm2");
assert.deepEqual(get("Rig2/Arm2").global_position,bone2.global_position);
assert.ok(get("Arm").get_hit_length()<2);
assert.deepEqual(cloth.get_point_transform(8),held);
cloth.set_point_pinned(8,false);
cloth.apply_impulse(8,[0,0.5,0]);
tree.step(1/60,null);
assert.notDeepEqual(cloth.get_point_transform(8),held);
assert.ok(samples.every(s=>s.server));
scene.move_pin();
assert.ok(cloth.is_point_pinned(8));
assert.deepEqual(cloth.get_point_transform(8),[0,1.5,0]);
assert.equal(cloth.total_mass,3);
if(oracle) {
    const reference=JSON.parse(oracle);
    const tolerance={floor:1,bone2:1,feet2:0.1,feet3:0.002,bone3:0.02,
        arm:0.002,tip:0.002,car_y:0.001,car_z:0.001,speed:0.001,rpm:0.025,cloth:0.06,pin:0.001};
    assert.equal(reference.length,106);
    for(const [i,s] of samples.entries()) {
        for(const [key,target] of Object.entries(reference[i])) {
            if(key in tolerance)
                assert.ok(Math.abs(s[key]-target)<=tolerance[key],key+" at "+s.tick+": "+s[key]+" vs "+target);
            else assert.equal(s[key],target,key);
        }
    }
}
const server=scene.server3(),copy=scene.duplicate_cloth();
for(const key of JSON.parse(process.argv[5]).PhysicsServer3D)
    if(key.startsWith("soft_body_")) assert.equal(typeof server[key],"function",key);
assert.equal(server.soft_body_get_space(copy),-3);
const transform={origin:[0,4,0],rotation:[0,0,0]};
server.soft_body_set_transform(copy,transform);
assert.deepEqual(server.soft_body_get_state(copy,0),transform);
server.soft_body_set_state(copy,1,[0,-1,0]);
assert.deepEqual(server.soft_body_get_state(copy,1),[0,-1,0]);
const height=()=>server.soft_body_get_point_global_position(copy,0)[1];
const y=height();
tree.step(1/60,null);
assert.ok(height()<y);
server.soft_body_set_space(copy,0);
const frozen=height();
tree.step(1/60,null);
assert.equal(height(),frozen);
const points=[];
server.soft_body_update_rendering_server(copy,{set_vertex:(i,p)=>points[i]=p});
assert.equal(points.length,get("Cloth").get_point_count());
server.free_rid(copy);
assert.throws(()=>server.soft_body_get_space(copy));
data.$native(0,0);

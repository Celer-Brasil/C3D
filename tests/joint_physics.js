"use strict";
const assert=require("node:assert/strict");
const [, ,app,addon,reference]=process.argv;
const data=require(app+"/scenes");
data.$native=require(addon);
const tree=require(app+"/tree")(data,{}),scene=tree.current_scene,node=name=>scene.get_node(name);
const step=()=>tree.step(1/60,null);
const samples=JSON.parse(reference);
assert.deepEqual(samples.map(x=>x.tick),[1,2,8,20,26,27,28,43,46,47,48,55,60,74,79,80,81,82,90,105]);
function near(a,b,tolerance) {assert.ok(Math.abs(a-b)<=tolerance,a+" vs "+b);}
assert.ok(samples.every(s=>s.configured && s.spaces));
const report=require("./joint_check")(scene,samples);
for(let i=0;i<samples.at(-1).tick;i++) step();
assert.equal(report.count,samples.length);
assert.equal(report.passed,samples.length,report.failure);
console.log("JointLab peak errors",report.peak);
const flat=scene.server2(),solid=scene.server3();
const rid=name=>node(name).get_rid();
const pin=rid("Pin");
flat.pin_joint_set_flag(pin,1,false);
assert.equal(node("Pin").is_motor_enabled(),false);
node("Pin").set_motor_target_velocity(3);
assert.equal(flat.pin_joint_get_param(pin,3),3);
node("Groove").set_length(45);
node("Groove").set_initial_offset(7);
assert.equal(node("Groove").get_initial_offset(),7);
node("Spring").set_rest_length(10);
assert.equal(flat.damped_spring_joint_get_param(rid("Spring"),0),10);
const jid=flat.joint_create();
flat.joint_make_damped_spring(jid,[200,80],[200,207],rid("Fixed2"),rid("Drop"));
flat.damped_spring_joint_set_param(jid,1,40);
assert.equal(flat.damped_spring_joint_get_param(jid,1),40);
step();
flat.joint_make_pin(jid,node("Drop").position,rid("Drop"));
const start=node("Drop").position.slice();
for(let i=0;i<12;i++) step();
near(node("Drop").position[1],start[1],0.1);
flat.free_rid(jid);
assert.throws(()=>flat.joint_get_type(jid));
const six=node("Six");
six.set_angular_target_rotation([0,0,0,1]);
assert.ok(six.has_target_rotation());
six.clear_angular_target_rotation();
assert.equal(six.has_target_rotation(),false);
for(const [i,key] of ["x","y","z"].entries()){
    six["set_param_"+key](1,i+1);
    six["set_flag_"+key](3,true);
    assert.equal(solid.generic_6dof_joint_get_param(rid("Six"),i,1),i+1);
    assert.equal(solid.generic_6dof_joint_get_flag(rid("Six"),i,3),true);
}
const id=solid.joint_create(),a=rid("Fixed3"),b=rid("Load");
const frame={origin:[0,0,0],rotation:[0,0,0]};
for(const [i,type] of ["pin","hinge","slider","cone_twist","generic_6dof"].entries()){
    const pa=[0,node("Load").position[1]-3,0];
    if(!i) {
        solid.joint_make_pin(id,a,pa,b,frame.origin);
        solid.pin_joint_set_local_a(id,pa);
        assert.deepEqual(solid.pin_joint_get_local_a(id),pa);
    } else solid["joint_make_"+type](id,a,{...frame,origin:pa},b,frame);
    solid.joint_set_solver_priority(id,2);
    solid.joint_disable_collisions_between_bodies(id,false);
    assert.equal(solid.joint_is_disabled_collisions_between_bodies(id),false);
    assert.equal(solid.joint_get_type(id),i);
    if(i===4) {
        solid.generic_6dof_joint_set_angular_target_rotation(id,[0,0,0,1]);
        solid.generic_6dof_joint_set_flag(id,1,2,true);
        solid.generic_6dof_joint_set_param(id,1,19,10);
    } else {
        solid[type+"_joint_set_param"](id,0,0.8);
        assert.equal(solid[type+"_joint_get_param"](id,0),0.8);
    }
    for(let k=0;k<5;k++) step();
    near(node("Load").position[1],pa[1]+3,0.03);
}
solid.free_rid(id);
assert.throws(()=>solid.joint_get_type(id));
for(const [api,dim] of [[flat,2],[solid,3]]) {
    const other=api.space_create(),home=-dim,body=api.body_create();
    const shape=dim===2?api.circle_shape_create():api.sphere_shape_create();
    const origin=dim===2?[200,20]:[0,1,0];
    api.shape_set_data(shape,dim===2?10:0.25);
    api.body_add_shape(body,shape);
    api.body_set_space(body,other);
    assert.equal(api.space_is_active(other),false);
    api.space_set_active(other,true);
    api.space_set_param(other,dim===2?8:7,12);
    assert.equal(api.space_get_param(other,dim===2?8:7),12);
    api.body_set_collision_priority(body,1.25);
    assert.equal(api.body_get_collision_priority(body),1.25);
    api.body_set_state(body,0,{origin,rotation:dim===2?0:[0,0,0]});
    step();
    const query=space=>api.space_get_direct_state(space).intersect_point({position:origin});
    assert.ok(!query(home).some(x=>x.rid===body));
    assert.deepEqual(query(other).map(x=>x.rid),[body]);
    if(dim===2) {
        api.body_attach_canvas_instance_id(body,412);
        assert.equal(query(other).length,0);
        assert.equal(api.space_get_direct_state(other).intersect_point({position:origin,canvas_instance_id:412})[0].rid,body);
    }
    api.body_set_mode(body,2);
    const y=()=>api.body_get_state(body,0).origin[1];
    step();
    assert.ok(api.get_process_info(0)>0);
    assert.ok(api.get_process_info(2)>0);
    api.set_active(false);
    const first=y();
    step();step();
    near(y(),first,0.0001);
    api.set_active(true);
    step();
    assert.notEqual(y(),first);
    api.space_set_active(other,false);
    const last=y();
    step();step();
    near(y(),last,0.0001);
    api.space_set_active(other,true);
    step();
    assert.notEqual(y(),last);
    api.free_rid(other);
    assert.equal(api.body_get_space(body),0);
    assert.throws(()=>api.space_get_direct_state(other));
    api.free_rid(body);
    api.free_rid(shape);
}
const tri=[[0,0,0],[0,0,1],[1,0,0]];
const ray={length:2,slide_on_slope:false};
for(const [api,dim,cases] of [
    [flat,2,[
        ["world_boundary",0,[[0,-1],30]],["separation_ray",1,ray],
        ["segment",2,{position:[-10,0],size:[10,0]}],["capsule",5,[40,10]],
        ["convex_polygon",6,[[0,0],[10,0],[10,10],[0,10]]],
        ["concave_polygon",7,[[0,0],[10,10],[10,10],[20,0]]]
    ]],
    [solid,3,[
        ["world_boundary",0,{normal:[0,1,0],d:0}],["separation_ray",1,ray],
        ["convex_polygon",6,tri.concat([[0,1,0]])],
        ["concave_polygon",7,{faces:tri,backface_collision:true}],
        ["heightmap",8,{width:2,depth:2,heights:[0,0,0,0],min_height:0,max_height:0}]
    ]]
]) {
    const body=api.body_create(),space=api.space_create();
    // Concave meshes, boundaries and terrain use a stationary collider.
    api.body_set_mode(body,0);
    api.body_set_space(body,space);
    api.space_set_active(space,true);
    for(const [name,type,value] of cases) {
        const shape=api[name+"_shape_create"]();
        api.shape_set_data(shape,value);
        assert.equal(api.shape_get_type(shape),type);
        assert.deepEqual(JSON.parse(JSON.stringify(api.shape_get_data(shape))),value);
        if(dim===3) {api.shape_set_margin(shape,0.02);near(api.shape_get_margin(shape),0.02,0.0001);}
        api.body_add_shape(body,shape);
        step();
        if(type!==1) {
            const q=dim===2?{from:[4,-60],to:[4,80]}:{from:[0.2,2,0.2],to:[0.2,-2,0.2]};
            assert.equal(api.space_get_direct_state(space).intersect_ray(q).rid,body,name);
        }
        api.free_rid(shape);
    }
    api.free_rid(body);api.free_rid(space);
}
for(const [api,dim,fixed,offset,origin] of [
    [flat,2,node("Fixed2"),[0,100],[40,160]],[solid,3,node("Fixed3"),[2,0,0],[2,3,0]]
]) {
    const owner=fixed.create_shape_owner(scene),shape=fixed.get_node("Shape").shape;
    assert.equal(fixed.shape_owner_get_owner(owner),scene);
    fixed.shape_owner_set_transform(owner,{origin:offset,rotation:dim===2?0:[0,0,0]});
    fixed.shape_owner_add_shape(owner,shape);
    fixed.shape_owner_add_shape(owner,shape);
    assert.equal(fixed.shape_owner_get_shape_count(owner),2);
    assert.equal(api.body_get_shape_count(fixed.get_rid()),3);
    assert.equal(api.body_get_shape(fixed.get_rid(),2),shape.get_rid());
    assert.deepEqual(api.body_get_shape_transform(fixed.get_rid(),2).origin,offset);
    assert.equal(fixed.shape_find_owner(2),owner);
    fixed.shape_owner_remove_shape(owner,0);
    assert.equal(fixed.shape_owner_get_shape_index(owner,0),1);
    const hits=()=>api.space_get_direct_state(-dim).intersect_point({position:origin}).filter(x=>x.rid===fixed.get_rid());
    assert.equal(hits()[0].shape,1);
    fixed.shape_owner_set_disabled(owner,true);
    assert.equal(hits().length,0);
    fixed.shape_owner_set_disabled(owner,false);
    assert.equal(hits().length,1);
    fixed.shape_owner_clear_shapes(owner);
    assert.equal(hits().length,0);
    fixed.remove_shape_owner(owner);
    assert.deepEqual(fixed.get_shape_owners(),[0]);
}
assert.ok(scene.overlap(12,0));
assert.ok(!scene.overlap(24,0));
assert.ok(scene.overlap(24,12));
const circle=node("Fixed2/Shape").shape;
const pose=x=>({origin:[x,0],rotation:0});
const witnesses=circle.collide_and_get_contacts(pose(0),circle,pose(12));
near(witnesses[0][0],8,0.01);
near(witnesses[1][0],4,0.01);
assert.ok(scene.world_refs());
scene.debug_geometry();
step();
assert.equal(node("Load/Shape").shape.type,"ConvexPolygonShape3D");
assert.equal(scene.debug_mesh().get_surface_count(),1);
let rows=0;
node("Fixed2").$shapeDraw({fillRect:(x,y,w,h,color)=>{assert.equal(color,2016);rows++;}},40,60,0,1);
assert.ok(rows>=14);

for(const [dim,target,next] of [[2,[450,200],[470,200]],[3,[6,4,0],[7,4,0]]]) {
    const mover=node("Mover"+dim),server=dim===2?flat:solid;
    const at=position=>server.space_get_direct_state(-dim).intersect_point({position}).some(h=>h.rid===mover.get_rid());
    assert.ok(mover.is_sync_to_physics_enabled());
    mover.position=target;
    assert.ok(!at(target));
    step();
    assert.ok(at(target));
    mover.set_sync_to_physics(false);
    mover.position=next;
    assert.ok(at(next));
}

// Validate actual receiver bindings as well as the compiler vocabulary.
// The optional soft-body API is inspected in advanced_physics.js.
const apiNames=JSON.parse(process.argv[5]);
const receivers={PhysicsServer2D:flat,PhysicsServer3D:solid,Joint2D:node("Pin"),Joint3D:node("Hinge")};
for(const name of ["Pin","Pin3","Groove","Spring","Hinge","Slide","Swing","Six"]) receivers[node(name).type]=node(name);
for(const [cls,keys] of Object.entries(apiNames)) {
    assert.ok(receivers[cls],cls);
    for(const key of keys) if(!key.startsWith("soft_body_"))
        assert.equal(typeof receivers[cls][key],"function",cls+"."+key);
}

// Compare server-owned objects before assigning them a space or a shape.
// These defaults differ from the inspector defaults on Area2D/Area3D nodes.
function serverSample(api,dim) {
    const b=api.body_create(),a=api.area_create();
    const result={
        mode:api.body_get_mode(b),
        masks:[api.body_get_collision_layer(b),api.body_get_collision_mask(b),
            api.area_get_collision_layer(a),api.area_get_collision_mask(a)],
        body:[],area:[],states:[],changes:[]
    };
    for(let k=0;k<10;k++) result.body.push(api.body_get_param(b,k));
    for(let k=1;k<5;k++) result.states.push(api.body_get_state(b,k));
    for(let k=0;k<(dim===2?10:14);k++) result.area.push(api.area_get_param(a,k));
    api.area_set_param(a,2,dim===2?[4,-3]:[4,-3,0]);
    for(const point of [true,false]) {
        api.area_set_param(a,3,point);
        result.changes.push(api.area_get_param(a,2));
    }
    if(dim===3) for(let k=10;k<14;k++) {
        api.area_set_param(a,k,[12.5,[1,2,3],[0,4,-3],0.75][k-10]);
        result.changes.push(api.area_get_param(a,k));
    }
    for(const mode of [0,1,3,2]) {
        api.body_set_mode(b,mode);
        result.changes.push([api.body_get_mode(b),api.body_get_state(b,3)]);
    }
    api.free_rid(b);
    api.free_rid(a);
    return result;
}
function compareServer(actual,ref,path) {
    if(typeof ref==="number") {
        assert.ok(typeof actual==="number" && Math.abs(actual-ref)<1e-6,path+": "+actual+" vs "+ref);
    } else if(ref && typeof ref==="object") {
        assert.deepEqual(Object.keys(actual).sort(),Object.keys(ref).sort(),path);
        for(const key of Object.keys(ref)) compareServer(actual[key],ref[key],path+"."+key);
    } else assert.equal(actual,ref==="inf"?Infinity:ref,path);
}
compareServer([serverSample(flat,2),serverSample(solid,3)],samples[0].servers,"servers");
console.log("JointLab OK");

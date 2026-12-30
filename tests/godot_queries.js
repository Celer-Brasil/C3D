const [path, addon, sample] = process.argv.slice(2);
const data = require(path + "/scenes"), ref = JSON.parse(sample);
const assert = require("node:assert/strict");
data.$native = require(addon);
const tree = require(path + "/tree")(data, {}), root = tree.current_scene;
const get = name => root.get_node(name);
for (let i = 0; i < 80; i++) tree.step(1/60, null);
const ids = root.spawn_pair();
for (let i = 0; i < 10; i++) tree.step(1/60, null);
const custom = get("Custom"), mass = get("Mass3"), scan = get("Scan2");
const rest2=root.rest2(),rest3=root.rest3();
const actual = {
    point2:rest2.point[0],point3:rest3.point[0],
    vx2:rest2.linear_velocity[0],vy2:rest2.linear_velocity[1],
    vx3:rest3.linear_velocity[0],vy3:rest3.linear_velocity[1],vz3:rest3.linear_velocity[2],
    normal2:rest2.normal[0],normal3:rest3.normal[0],
    lifetime: root.check_pair(ids), resources: root.test_resources(), motion: root.test_motion(), reuse: root.test_reuse(), pairs: root.test_pairs(),
    shape2: root.test_shape(), shape3: root.test_direct3(), rid: root.test_rid(),
    entered: root.entered, exited: root.exited, query: root.query(),
    scan2: scan.get_collider(0)?.name, scan3: get("Scan3").get_collider(0)?.name,
    shape: scan.get_collider_shape(0),
    inside: Math.hypot(...get("RayInside").get_collision_normal()),
    x: custom.position[0], y: custom.position[1], calls: custom.calls,
    mx: mass.position[0], my: mass.position[1]
};
console.log("C3D", actual);
const tolerance = { point2:0.003,point3:0.0001,normal2:0.001,normal3:0.001,
    vx2:0.005,vy2:0.005,vx3:0.0002,vy3:0.0002,vz3:0.0002,x:0.003, y: 0.002, mx: 0.001, my: 0.001 };
for (const key of Object.keys(ref)) {
    if (key in tolerance)
        assert.ok(Math.abs(actual[key] - ref[key]) <= tolerance[key], key);
    else assert.equal(actual[key], ref[key], key);
}
assert.ok(actual.lifetime && actual.resources && actual.motion && actual.reuse && actual.pairs && actual.rid && actual.shape2 && actual.shape3);
assert.ok(actual.entered > 0 && actual.exited > 0 && actual.query);
assert.equal(scan.get_collider_rid(0), get("Floor").get_rid());
assert.ok(scan.is_enabled() && scan.is_collide_with_bodies_enabled());
assert.equal(scan.get_collision_result()[0].rid,get("Floor").get_rid());
assert.equal(scan.get_shape().get_radius(),get("Ball/Collider").shape.radius);
const target=scan.get_target_position();
scan.set_target_position([0,1]);
scan.force_shapecast_update();
assert.equal(scan.is_colliding(),false);
scan.set_target_position(target);
scan.add_exception(get("Floor"));
scan.force_shapecast_update();
assert.equal(scan.is_colliding(), false);
scan.clear_exceptions();
scan.force_shapecast_update();
assert.ok(scan.is_colliding());
custom.add_collision_exception_with(get("Floor"));
assert.equal(custom.get_collision_exceptions()[0], get("Floor"));
custom.remove_collision_exception_with(get("Floor"));
assert.equal(custom.get_collision_exceptions().length, 0);
// Toggle and resize shapes without changing their body's RID or its joints.
for (const [name, child, cast] of [["Floor", "Shape", "Scan2"], ["Post", "Collider", "Scan3"]]) {
    const body = get(name), collider = body.get_node(child), id = body.get_rid();
    collider.disabled = true;
    tree.step(1/60, null);
    assert.notEqual(get(cast).get_collider(0)?.name, name);
    collider.disabled = false;
    tree.step(1/60, null);
    assert.equal(get(cast).get_collider(0)?.name, name);
    assert.equal(body.get_rid(), id);
}
get("Floor").get_node("Shape").shape.size[0] = 12;
tree.step(1/60, null);
assert.equal(scan.is_colliding(), false);

extends Node

var joint2: RID
var joint3: RID
var tick := 0
var configured := false
var cleared := false
var spaces := false

func _ready() -> void:
	spaces = check_spaces()
	$Pin.set_motor_enabled(true)
	$Pin.set_motor_target_velocity(2.0)
	$Hinge.set_param(HingeJoint3D.PARAM_MOTOR_TARGET_VELOCITY,1.5)
	$Hinge.set_flag(HingeJoint3D.FLAG_ENABLE_MOTOR,true)
	joint2 = PhysicsServer2D.joint_create()
	joint3 = PhysicsServer3D.joint_create()
	PhysicsServer2D.joint_make_pin(joint2,Vector2(200,80),$Drop.get_rid(),$Fixed2.get_rid())
	PhysicsServer2D.joint_set_param(joint2,PhysicsServer2D.JOINT_PARAM_BIAS,0.25)
	PhysicsServer3D.joint_make_pin(joint3,$Fixed3.get_rid(),Vector3(0,-1,0),$Load.get_rid(),Vector3.ZERO)
	PhysicsServer3D.pin_joint_set_param(joint3,PhysicsServer3D.PIN_JOINT_DAMPING,0.8)
	var motor = $Hinge.get_flag(HingeJoint3D.FLAG_ENABLE_MOTOR) and $Pin.is_motor_enabled()
	var pin = PhysicsServer3D.pin_joint_get_local_a(joint3)
	var bias = PhysicsServer2D.joint_get_param(joint2,PhysicsServer2D.JOINT_PARAM_BIAS)
	configured = motor and bias == 0.25 and pin.y == -1.0 and PhysicsServer3D.joint_get_type(joint3) == PhysicsServer3D.JOINT_TYPE_PIN

func _physics_process(_dt: float) -> void:
	tick += 1
	if tick == 26:
		$Pin.motor_target_velocity = -1.0
		$Hinge.set_param(HingeJoint3D.PARAM_MOTOR_TARGET_VELOCITY,-1.0)
	if tick == 46:
		PhysicsServer2D.joint_make_groove(joint2,Vector2(200,80),Vector2(200,120),Vector2(200,80),$Fixed2.get_rid(),$Drop.get_rid())
	if tick == 80:
		PhysicsServer2D.joint_clear(joint2)
		PhysicsServer3D.joint_clear(joint3)
		cleared = PhysicsServer2D.joint_get_type(joint2) == PhysicsServer2D.JOINT_TYPE_MAX and PhysicsServer3D.joint_get_type(joint3) == PhysicsServer3D.JOINT_TYPE_MAX
		PhysicsServer3D.free_rid(joint3)
		PhysicsServer2D.free_rid(joint2)

func read_owners():
	return $Fixed2.get_shape_owners()

func server2():
	return PhysicsServer2D

func server3():
	return PhysicsServer3D

func check_spaces() -> bool:
	var space = PhysicsServer2D.space_create()
	PhysicsServer2D.space_set_active(space,true)
	var shape = PhysicsServer2D.segment_shape_create()
	PhysicsServer2D.shape_set_data(shape,Rect2(Vector2(-4,0),Vector2(4,0)))
	var body = PhysicsServer2D.body_create()
	PhysicsServer2D.body_set_space(body,space)
	PhysicsServer2D.body_add_shape(body,shape)
	var active = PhysicsServer2D.space_is_active(space) and PhysicsServer2D.body_get_space(body) == space
	var segment = PhysicsServer2D.shape_get_type(shape) == PhysicsServer2D.SHAPE_SEGMENT
	PhysicsServer2D.free_rid(body)
	PhysicsServer2D.free_rid(shape)
	PhysicsServer2D.free_rid(space)
	var grid = HeightMapShape3D.new()
	grid.set_map_data(PackedFloat32Array([0.0,1.0,2.0,0.0]))
	return active and segment and grid.get_max_height() == 2.0

func overlap(offset: float, motion: float) -> bool:
	var a = $Fixed2/Shape.shape
	var b = $Rotor/Shape.shape
	var t = Transform2D(0.0,Vector2(offset,0))
	return a.collide_with_motion(Transform2D.IDENTITY,Vector2(motion,0),b,t,Vector2.ZERO)

func world_refs() -> bool:
	var flat = $Fixed2.get_world_2d()
	var solid = $Fixed3.get_world_3d()
	return flat.get_canvas() == flat.canvas and solid.get_scenario() == solid.scenario and flat.get_navigation_map() != solid.get_navigation_map()

func debug_geometry() -> void:
	$Fixed2/Shape.shape.draw($Fixed2.get_canvas_item(),Color(0.0,1.0,0.0))
	$Load/Shape.make_convex_from_siblings()

func debug_mesh():
	return $Fixed3/Shape.shape.get_debug_mesh()

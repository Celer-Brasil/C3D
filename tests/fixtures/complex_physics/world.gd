extends Node

var tick := 0

func _physics_process(_delta: float) -> void:
	tick += 1
	if tick == 30:
		$JointLinear.set_param_x(Generic6DOFJoint3D.PARAM_LINEAR_MOTOR_TARGET_VELOCITY,-1.25)
		$JointAngular.set_param_z(Generic6DOFJoint3D.PARAM_ANGULAR_MOTOR_TARGET_VELOCITY,-0.75)
		$Spring2.rest_length = 65.0

func cast2(x: float, y: float, angle: float, length: float, line: int):
	var q = PhysicsShapeQueryParameters2D.new()
	q.shape = $Fixed2/Poly.shape
	if line == 2:
		q.shape = $Fixed2/Edges.shape
	if line == 1:
		q.shape = $Fixed2/Line.shape
	q.transform = Transform2D(angle,Vector2(x,y))
	q.motion = Vector2(length,0)
	var space = $Target2.get_world_2d().direct_space_state
	var hits = space.intersect_shape(q)
	var fractions = space.cast_motion(q)
	var index = -1
	if hits.size() > 0:
		index = hits[0].shape
	return [hits.size(),index,fractions[0],fractions[1]]

func cast3(x: float, y: float, length: float, dy: float):
	var q = PhysicsShapeQueryParameters3D.new()
	q.shape = $Fixed3/Hull.shape
	q.transform = Transform3D(Basis.IDENTITY,Vector3(x,y,0))
	q.motion = Vector3(length,dy,0)
	var space = $Target3.get_world_3d().direct_space_state
	var hits = space.intersect_shape(q)
	var fractions = space.cast_motion(q)
	var index = -1
	if hits.size() > 0:
		index = hits[0].shape
	return [hits.size(),index,fractions[0],fractions[1]]

func ray3(x: float, z: float, start: float, finish: float, back: bool):
	var q = PhysicsRayQueryParameters3D.create(Vector3(x,start,z),Vector3(x,finish,z))
	q.hit_back_faces = back
	var hit = $Target3.get_world_3d().direct_space_state.intersect_ray(q)
	if hit.is_empty():
		return []
	return [hit.shape, hit.face_index, hit.position.y, hit.normal.y, hit.normal.z]

func node2(x: float, y: float):
	var sweep = $Sweep2
	sweep.position = Vector2(x,y)
	sweep.force_shapecast_update()
	var index = -1
	if sweep.is_colliding():
		index = sweep.get_collider_shape(0)
	return [sweep.get_collision_count(),index,sweep.get_closest_collision_safe_fraction(),sweep.get_closest_collision_unsafe_fraction()]

func node3(x: float, y: float):
	var sweep = $Sweep3
	sweep.position = Vector3(x,y,0)
	sweep.force_shapecast_update()
	var index = -1
	if sweep.is_colliding():
		index = sweep.get_collider_shape(0)
	return [sweep.get_collision_count(),index,sweep.get_closest_collision_safe_fraction(),sweep.get_closest_collision_unsafe_fraction()]

extends Node3D

func change(index: int):
	if index == 1:
		$Rig/Boom/Camera.fov = 40.0
	elif index == 2:
		$Rig/Boom/Camera.fov = 90.0
		$Rig/Boom/Camera.near = 0.1
		$Ray.set_margin(0.4)
	elif index == 3:
		$Rig/Boom/Camera.near = 0.5
		$Rig/Boom.collision_mask = 2
		$Ball.set_collision_mask(2)
	elif index == 4:
		$Rig/Boom.spring_length = 1.5
		$Ray.set_length(1.0)
	elif index == 5:
		$Rig/Boom.set_length(5.0)
		$Rig/Boom.set_collision_mask(3)
		$Rig.rotation = Vector3(0, PI * 0.5, 0)
	elif index == 6:
		$Rig.rotation = Vector3.ZERO
		$Rig/Boom/Camera.rotation = Vector3(0, 0, PI * 0.5)
	elif index == 7:
		$Rig/Boom/Camera.rotation = Vector3.ZERO
		$Rig/Boom.add_excluded_object($Edge.get_rid())
	elif index == 8:
		$Rig/Boom.remove_excluded_object($Edge.get_rid())
	elif index == 9:
		$Rig/Boom.add_excluded_object($Edge.get_rid())
		$Rig/Boom.add_excluded_object($Wall.get_rid())
	elif index == 10:
		$Rig/Boom.clear_excluded_objects()

func hit() -> float:
	return $Rig/Boom.get_hit_length()

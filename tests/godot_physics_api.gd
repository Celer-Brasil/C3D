extends SceneTree
## Enumerate the physics API of the installed editor, including inherited physics
## classes once at the point of declaration. No editor plugin is required.

const ROOTS := ["CollisionObject2D", "CollisionObject3D", "Shape2D", "Shape3D",
	"Joint2D", "Joint3D", "PhysicsMaterial", "PhysicsServer2D", "PhysicsServer3D",
	"RayCast2D", "RayCast3D", "ShapeCast2D", "ShapeCast3D", "SoftBody3D",
	"CollisionShape2D", "CollisionShape3D", "CollisionPolygon2D", "CollisionPolygon3D",
	"KinematicCollision2D", "KinematicCollision3D", "World2D", "World3D",
	"PhysicalBoneSimulator3D", "PhysicalBone3D", "VehicleWheel3D", "SpringArm3D"]

func _initialize() -> void:
	var classes := {}
	for name in ClassDB.get_class_list():
		if name.ends_with("Extension") or name.ends_with("Manager"):
			continue
		var relevant := name.begins_with("Physics") or name.begins_with("PhysicalBone")
		for base in ROOTS:
			if name == base or ClassDB.is_parent_class(name, base):
				relevant = true
				break
		if not relevant:
			continue
		var props: Array[String] = []
		for p in ClassDB.class_get_property_list(name, true):
			if not p.usage & (PROPERTY_USAGE_CATEGORY | PROPERTY_USAGE_GROUP | PROPERTY_USAGE_SUBGROUP):
				props.append(p.name)
		var methods: Array[String] = []
		for method in ClassDB.class_get_method_list(name, true):
			methods.append(method.name)
		var signals: Array[String] = []
		for s in ClassDB.class_get_signal_list(name, true):
			signals.append(s.name)
		props.sort()
		methods.sort()
		signals.sort()
		classes[name] = {"base": ClassDB.get_parent_class(name), "properties": props,
			"methods": methods, "signals": signals}
	var output := FileAccess.open(OS.get_cmdline_user_args()[0], FileAccess.WRITE)
	if not output:
		quit(1)
		return
	output.store_string(JSON.stringify({"editor": Engine.get_version_info().string,
		"classes": classes}, "  ", true) + "\n")
	output.close()
	print("C3D physics inventory: ", classes.size(), " classes")
	quit()

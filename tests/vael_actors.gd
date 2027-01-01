extends RefCounted
## Use the same VaelGo rigs and profiles in isolated combat and outdoor tests.
static func hero(scene: Node3D, at: Vector3, faces: int) -> void:
	var source = load("res://assets/meshes/characters/hero_lod0.glb").instantiate()
	var visual = source.find_children("*","MeshInstance3D",true,false)[0]
	visual.name = "Hero"
	source.rotation.y = PI
	source.position = at
	visual.set_meta("c3d_hero",true)
	visual.set_meta("c3d_faces",faces)
	var puppet := Puppet3D.new()
	puppet.profile = load("res://game/core/puppets.gd").tuning("hero")
	visual.get_parent().add_child(puppet,true)
	scene.add_child(source)


static func enemy(scene: Node3D, index: int, kind: String, at: Vector3, faces: int, solo := false) -> void:
	var body = load("res://game/creatures/actor.tscn").instantiate()
	body.name = "Enemy"+str(index)
	body.get_node("Body").profile = load("res://game/creatures/enemies/"+kind+".tres")
	body.position = at
	if solo:
		body.set_meta("c3d_rite_wait",0.0)
	body.set_meta("c3d_faces",faces)
	scene.add_child(body)

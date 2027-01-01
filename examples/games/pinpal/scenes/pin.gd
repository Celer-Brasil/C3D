class_name BowlingPin
extends RigidBody3D

var fallen := false
var active := true
var prev_pos := Vector3.ZERO
var delta_vel := 0.0

@onready var ray := $RayCast3D


func _ready() -> void:
	mass = 1.5


func _process(delta: float) -> void:
	if active:
		fallen = false
		
		if not ray.is_colliding():
			fallen = true
		else:
			if abs(transform.basis.y.dot(Vector3.UP)) < 0.90:
				fallen = true


func _physics_process(delta: float) -> void:
	delta_vel = position.distance_to(prev_pos)
	prev_pos = position


func _on_body_entered(body: Node) -> void:
	# O som vem do stream da cena: o APP1 nao resolve load() em runtime
	# (fail 104 ao atribuir a string ao stream) e o banco so leva o que a
	# cena referencia. Variacao pelo pitch no lugar de 13 amostras.
	if delta_vel > 0.01:
		$AudioStreamPlayer.pitch_scale = randf_range(0.9, 1.15)
		$AudioStreamPlayer.volume_db = linear_to_db(clampf(delta_vel / 0.2, 0.1, 1.0))
		$AudioStreamPlayer.play()


func set_active(p_active):
	active = p_active
	visible = p_active
	$CollisionShape3D.disabled = not p_active

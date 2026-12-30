extends CharacterBody3D

@export var velocidade := 4.0
@onready var corpo: MeshInstance3D = $Corpo


func _physics_process(_delta: float) -> void:
	var eixo := Input.get_vector("oeste", "leste", "norte", "sul")
	velocity = Vector3(eixo.x, 0.0, eixo.y) * velocidade
	if eixo.length_squared() > 0.01:
		corpo.rotation.y = atan2(-velocity.x, -velocity.z)
	move_and_slide()

extends CharacterBody3D

@export var velocidade: float = 2.0


func _physics_process(_delta: float) -> void:
	var eixo := Vector2(Input.get_axis("ui_left", "ui_right"), Input.get_axis("ui_up", "ui_down"))
	var movimento := eixo * velocidade
	velocity.x = movimento.x
	velocity.z = movimento.y
	move_and_slide()

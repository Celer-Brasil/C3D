extends CharacterBody3D

@export var inicio := 1.0
@export var fim := 4.2
@export var velocidade := 1.6
var sentido := 1.0


func _physics_process(_delta: float) -> void:
	if position.x >= fim:
		sentido = -1.0
	elif position.x <= inicio:
		sentido = 1.0
	velocity.x = velocidade * sentido
	velocity.z = 0.0
	move_and_slide()

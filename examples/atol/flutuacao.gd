extends MeshInstance3D

# A malha recebe os movimentos do casco. O leme e a camera ficam no corpo pai.
@export var oceano: MeshInstance3D
@onready var apoio: Vector2 = get_meta("c3d_buoyancy")
var camera: Camera3D
var anterior := Vector3.ZERO
var centro_camera := Vector3.ZERO
var margem := 0.0
var pose := Vector3.ZERO
var velocidade := Vector3.ZERO


func _ready() -> void:
	if oceano:
		camera = $"../Camera"
		margem = camera.get_meta("c3d_deadzone")
		centro_camera = camera.position
		anterior = get_parent_node_3d().global_position


func _physics_process(delta: float) -> void:
	var tempo := Expedicao.tempo_mar
	if oceano:
		oceano.mesh.material.set_shader_parameter("tempo", tempo)
		oceano.mesh.material.set_shader_parameter("temporal", Expedicao.temporal)
	if not is_visible_in_tree():
		return
	var centro := get_parent_node_3d().global_position
	if camera:
		var passo := centro - anterior
		anterior = centro
		# Recentrar o eixo em movimento para que a deriva nao empurre
		# a camera assim que o jogador soltar o leme.
		var atraso := centro_camera - camera.position
		for eixo in [0, 2]:
			if absf(passo[eixo]) > 1.25 * delta:
				atraso[eixo] = move_toward(atraso[eixo], 0.0, delta)
			else:
				atraso[eixo] = clampf(atraso[eixo] + passo[eixo], -margem, margem)
		camera.position = centro_camera if passo.length_squared() > 9.0 else centro_camera - atraso
	var rumo := rotation.y
	var frente := Vector3.FORWARD.rotated(Vector3.UP, rumo) * apoio.x
	var esquerda := Vector3.LEFT.rotated(Vector3.UP, rumo) * apoio.y
	var proa := Expedicao.onda(centro + frente)
	var popa := Expedicao.onda(centro - frente)
	var bombordo := Expedicao.onda(centro + esquerda)
	var boreste := Expedicao.onda(centro - esquerda)
	var nivel := (2.0*Expedicao.onda(centro) + proa + popa + bombordo + boreste) / 6.0
	var alvo := Vector3(nivel - 0.024, atan((proa - popa)/(2.0*apoio.x)),
			atan((boreste - bombordo)/(2.0*apoio.y)))
	# Empuxo linear e amortecimento nos tres graus de liberdade, em passos curtos.
	var passos := maxi(1, ceili(delta * 100.0))
	var dt := delta / passos
	for i in passos:
		velocidade += ((alvo - pose)*196.0 - velocidade*21.0)*dt
		pose += velocidade*dt
	position.y = pose.x
	rotation = Vector3(pose.y, rumo, pose.z)

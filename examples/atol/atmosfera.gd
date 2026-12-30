extends CanvasLayer

@onready var luz: ShaderMaterial = $Luz.material
@onready var chuva: CPUParticles2D = $Chuva
@onready var fx: Node2D = $Faiscas
@onready var portador: Node3D = get_node(get_meta("c3d_lamp"))
var projecoes: Array[ShaderMaterial] = []
var lanterna := Vector2.ZERO
var impacto := Vector2.ZERO
var anel := PackedVector2Array()


func _ready() -> void:
	var gota := Image.create(1, 5, false, Image.FORMAT_RGBA8)
	gota.fill(Color.WHITE)
	chuva.texture = ImageTexture.create_from_image(gota)
	fx.draw.connect(desenhar)
	var no_mar := not has_meta("c3d_ground")
	for modo in (2 if no_mar else 1):
		var material := ShaderMaterial.new()
		material.shader = preload("res://projecao.gdshader")
		material.set_shader_parameter("espelho", modo == 1)
		material.set_shader_parameter("oceano", no_mar)
		material.set_shader_parameter("piso", get_meta("c3d_ground", 0.0))
		material.render_priority = -2 + modo
		projecoes.append(material)
		for caminho in get_meta("c3d_casters", []):
			var origem := get_node(NodePath(caminho)) as MeshInstance3D
			var copia := MeshInstance3D.new()
			copia.mesh = origem.mesh
			copia.extra_cull_margin = 5.0
			copia.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			copia.material_override = material
			origem.add_child(copia)


func _process(_delta: float) -> void:
	var camera := get_viewport().get_camera_3d()
	if not camera:
		return
	lanterna = camera.unproject_position(portador.global_position) - Vector2(0, 22)
	var fase := TAU * Expedicao.hora / 40.0
	var direcao := Vector2(-1.26*sin(fase + 0.71), 0.57 + 0.32*cos(fase))
	for material in projecoes:
		material.set_shader_parameter("direcao", direcao)
		material.set_shader_parameter("tempo", Expedicao.tempo_mar)
		material.set_shader_parameter("temporal", Expedicao.temporal)
	var t := Expedicao.idade_raio
	var alvo := Expedicao.alvo_raio
	impacto = camera.unproject_position(alvo)
	anel.clear()
	if Expedicao.aviso_raio > 0.0:
		for i in 49:
			var angulo := TAU * i / 48.0
			anel.append(camera.unproject_position(alvo + Vector3(cos(angulo), 0, sin(angulo)) * 2.0))
	luz.set_shader_parameter("hora", Expedicao.hora)
	luz.set_shader_parameter("lanterna", lanterna)
	luz.set_shader_parameter("impacto", impacto)
	luz.set_shader_parameter("clarao", maxf(0.0, 1.0 - t*3.2))
	chuva.emitting = Expedicao.temporal > 0.15
	chuva.modulate.a = Expedicao.temporal
	fx.queue_redraw()


func desenhar() -> void:
	var t := Expedicao.idade_raio
	if not anel.is_empty():
		fx.draw_polyline(anel, Color(1, 0.34, 0.08), 4.0)
		fx.draw_arc(impacto, 6 + 48 * Expedicao.aviso_raio, 0, TAU, 40, Color(1, 0.91, 0.36), 3.0)
	if t < 0.24:
		var de := impacto
		for k in 16:
			var ate := de + Vector2(36.0*sin(k*8.1 + impacto.x), -32)
			fx.draw_line(de, ate, Color(0.36, 0.62, 1, 0.65), 10.0)
			fx.draw_line(de, ate, Color.WHITE, 3.0)
			if k % 4 == 1:
				fx.draw_line(de, de + Vector2(-46, 24), Color(0.7, 0.86, 1), 2.0)
			de = ate
	if t < 0.65:
		for k in 22:
			var v := Vector2(sin(k*2.4)*110.0, -85.0 - (k*41)%160)
			fx.draw_circle(impacto + v*t + Vector2(0, 360*t*t), 3.0 - 3*t, Color(0.8, 0.95, 1))
	if Expedicao.hora > 6.0 and Expedicao.hora < 26.0:
		fx.draw_circle(lanterna, 4.0, Color(1, 0.92, 0.57))
		for k in 9:
			var fase := fmod(Expedicao.hora + k*0.37, 1.4)
			var pos := lanterna + Vector2(sin(k*4.0 + fase*3.2)*(8 + k*3), -fase*34.0)
			fx.draw_circle(pos, 2.3 - fase, Color(1, 0.73, 0.24))

@tool
extends RefCounted
## Lista de desenho imediato para paineis C3D. Cores RGB565, texto pelo centro ou a esquerda.
## Os metodos de gravacao tambem sao compilados por rules.py.
var comandos := []
var estilos := {}
var altura_fonte := 22


## Circula em cada eixo sem trocar de linha ao atravessar uma borda.
func cursor_grade(index: int, dx: int, dy: int, columns: int, total: int) -> int:
	var col := index % columns
	return posmod(index-col+dy*columns,total) + posmod(col+dx,columns)


## Barra horizontal com preenchimento inteiro e valor limitado ao intervalo.
func barra(x: int, y: int, width: int, height: int, value: int, total: int, back_color: int, ink: int) -> void:
	if width<=0 or height<=0 or total<=0:
		return
	var amount := int(width*clampi(value,0,total)/float(total))
	caixa(x,y,width,height,0,back_color)
	if amount>0:
		caixa(x,y,amount,height,0,ink)


func caixa(x: int, y: int, w: int, h: int, raio: int, cor: int) -> void:
	comandos.append([0,x,y,w,h,raio,cor])


func disco(x: int, y: int, r: int, cor: int) -> void:
	comandos.append([1,x,y,r,cor])


func traco(x: int, y: int, u: int, v: int, esp: int, cor: int) -> void:
	comandos.append([2,x,y,u,v,esp,cor])


func texto(x: int, y: int, s: String, tamanho: int, cor: int) -> void:
	comandos.append([3,x,y,s,tamanho,cor])


func legenda(x: int, y: int, s: String, tamanho: int, cor: int) -> void:
	comandos.append([4,x,y,s,tamanho,cor])


func triangulo(x: int, y: int, u: int, v: int, a: int, b: int, cor: int) -> void:
	comandos.append([5,x,y,u,v,a,b,cor])


func linhas(frase: String, limite: int) -> Array:
	var lista := []
	var atual := ""
	var palavras := frase.split(" ")
	for palavra in palavras:
		if palavra == "":
			continue
		if atual != "" and atual.length()+1+palavra.length() > limite:
			lista.append(atual)
			atual = ""
		if atual != "":
			atual += " "
		atual += palavra
	if atual != "":
		lista.append(atual)
	return lista


func anel(x: int, y: int, r: int, cor: int) -> void:
	comandos.append([6,x,y,r,cor])


func rgb(c: int) -> Color:
	return Color((c>>11)/31.0, ((c>>5)&63)/63.0, (c&31)/31.0)


func pintar(tela: Control) -> void:
	var fonte := tela.get_theme_default_font()
	for op in comandos:
		var p := Vector2(op[1],op[2])
		match op[0]:
			0:
				var r := Rect2(p,Vector2(op[3],op[4]))
				if op[5] == 0:
					tela.draw_rect(r,rgb(op[6]))
					continue
				var chave: int = op[5] << 16 | op[6]
				if not estilos.has(chave):
					var estilo := StyleBoxFlat.new()
					estilo.bg_color = rgb(op[6])
					estilo.set_corner_radius_all(op[5])
					estilos[chave] = estilo
				tela.draw_style_box(estilos[chave],r)
			1:
				tela.draw_circle(p,op[3],rgb(op[4]),true,-1,true)
			2:
				tela.draw_line(p,Vector2(op[3],op[4]),rgb(op[6]),op[5],true)
			5:
				var pontos := PackedVector2Array([p,Vector2(op[3],op[4]),Vector2(op[5],op[6])])
				tela.draw_colored_polygon(pontos,rgb(op[7]))
			6:
				tela.draw_arc(p,op[3],0,TAU,64,rgb(op[4]),1.0,true)
			3, 4:
				var px: int = altura_fonte * op[4]
				p.y += roundf((fonte.get_ascent(px)-fonte.get_descent(px))*0.5)
				if op[0] == 3:
					p.x -= roundf(fonte.get_string_size(op[3],HORIZONTAL_ALIGNMENT_LEFT,-1,px).x * 0.5)
				tela.draw_string(fonte,p,op[3],HORIZONTAL_ALIGNMENT_LEFT,-1,px,rgb(op[5]))

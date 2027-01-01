@tool
extends Resource
## Caminhos minimos em mapas com duas vias. A busca parte sempre do menor
## identificador para desempatar da mesma maneira na ida e na volta.
## Os destinos bloqueados podem ser marcados, mas nao servir como atalho.
func shortest_path(graph: Dictionary, start: String, goal: String, blocked: Array) -> Array:
	if goal=="" or start==goal or start not in graph or goal not in graph:
		return []
	var reverse_order := start>goal
	var first := goal if reverse_order else start
	var last := start if reverse_order else goal
	var queue := [first]
	var before := {}
	before[first] = first
	var head := 0
	while head<queue.size():
		var at: String = queue[head]
		head += 1
		for adj in graph[at]:
			if adj in before or adj not in graph or (adj!=last and adj in blocked):
				continue
			before[adj] = at
			if adj==last:
				var path := []
				while last!=first:
					if reverse_order:
						path.append(before[last])
					else:
						path.push_front(last)
					last = before[last]
				return path
			queue.append(adj)
	return []

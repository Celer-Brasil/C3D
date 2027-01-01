extends SceneTree
## Exercise the installed LimboHSM in isolation. Positions are fixed so that
## physics, streaming and animation do not influence the decision trace.
const STATES := ["idle","flee","chase","windup","charge","recover","stagger","ritual","burrow","rage","dead"]
const MOVES := ["","hit","special","charge","ranged","caster","emerge"]
const DT := 1.0/30.0


func _init() -> void:
	run.call_deferred()


func run() -> void:
	var args := OS.get_cmdline_user_args()
	var game = root.get_node("Game")
	game.reset()
	load("res://game/fx/fx.gd").sounds["whoosh"] = null
	var stage := Node3D.new()
	root.add_child(stage)
	var hero = load("res://game/hero/hero.tscn").instantiate()
	stage.add_child(hero)
	var file := FileAccess.open(args[1]+"/reference.txt", FileAccess.WRITE)
	for i in args.size()-2:
		for trial in 4:
			var body = load("res://game/creatures/actor.tscn").instantiate()
			body.kind = args[i+2]
			body.position.z = 7.0 if trial == 1 else 1.0
			stage.add_child(body)
			body.wait = 0.0
			body.special_wait = 0.0
			body.rite_wait = 0.0 if trial == 3 else 4.0
			body.count = 2 if trial == 0 else 0
			for tick in 90:
				game.clock = (tick+1)*DT
				hero.position = Vector3.ZERO
				body.to_hero = -body.position
				body.gap = body.position.z
				body.gone = false
				body.pace = 0.0
				body.steer = Vector3.ZERO
				body.look = Vector3.ZERO
				if trial == 2 and tick == 3:
					body.hp -= 20.0
					body.on_hit.blackboard.set_var(&"quiet",false)
					body.on_hit.blackboard.set_var(&"stance",38.0)
					body.on_hit.blackboard.set_var(&"damage",20.0)
					body.on_hit.update(0.0)
				body.clock -= DT
				body.wait -= DT
				body.special_wait -= DT
				body.posture = maxf(0.0,body.posture-12.0*DT)
				body.flinch = maxf(0.0,body.flinch-DT*body.max_hp*0.1)
				body.fury = 1.2 if body.data.has("enrage") and body.hp < body.max_hp*body.data.enrage else 1.0
				body.brain.update(DT)
				file.store_line("%s %d %d %d %d %d %d" % [body.kind,i,trial,tick,STATES.find(body.state),MOVES.find(body.move.get("id","")),body.count])
			body.free()
	file.close()
	stage.queue_free()
	await process_frame
	await create_timer(0.25,true,false,true).timeout
	quit()

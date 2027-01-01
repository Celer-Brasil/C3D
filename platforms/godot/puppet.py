"""Specialise the shared PuppetKernel rig for the fixed-step Godot profile."""

from math import dist, pi, sqrt

from .biome import number


def joints(motion):
    parts = motion["parts"]
    if len(parts) != 16 or sorted(p["slot"] for p in parts) != list(range(16)):
        raise ValueError("Puppet exige 16 articulações distintas")
    settings = motion["settings"]
    strength = settings.get("strength", 1)
    damping = settings.get("damping_ratio", 1)
    impulse = settings.get("partial_hit_impulse", 25)
    frequency = settings.get("pin_frequency", 6)
    if not all(0 < p["mass"] < 10000 for p in parts) or min(strength, damping, frequency, impulse) < 0:
        raise ValueError("Perfil físico do Puppet inválido")
    # Partial hits drive the spine, head and arms. Keep the authored gait
    # from the pelvis down. Fold each distal mass into its parent's inertia.
    chains = [[i] for i in range(len(parts))]
    for i in range(len(parts) - 1, 0, -1):
        parent = parts[i]["parent"]
        if not isinstance(parent, int) or not 0 <= parent < i:
            raise ValueError("Hierarquia de Puppet inválida")
        chains[parent].extend(chains[i])
    if not settings.get("react_to_hits", True):
        return []
    drives = []
    for i, leverage in enumerate((0, 0.24, 0.52, -0.035, -0.06, 0.018, 0.002, -0.06, 0.018, 0.002)):
        if not leverage:
            continue
        p = parts[i]
        low, high = (v[0] for v in p["limits"])
        inertia = sum(parts[j]["mass"] * (dist(p["pos"], parts[j]["pos"]) ** 2 + 0.0075) for j in chains[i])
        w = min(1.25, 2 * pi * frequency * sqrt(strength) * 0.4 / 30)
        kick = max(-0.32, min(0.32, leverage * impulse * 0.35 / (30 * inertia)))
        drag = 1 / (1 + 2 * w * damping + w * w)
        drives.append(
            "{" + str(p["slot"]) + "," + ",".join(map(number, [kick, w * w, drag, low, high])) + "}"
        )
    return drives


def compile_body(program, obj, i, init, inputs, steps):
    motion = obj["motion"]
    parts = joints(motion)
    clips = {c["name"]: idx for idx, c in enumerate(obj["clips"])}
    duration = {c["name"]: (len(c["samples"]) - int(not c["loop"])) / c["fps"] for c in obj["clips"]}
    player = motion["role"] == "hero"
    enemy = motion["role"] == "enemy"
    combat = "foe" in motion or motion.get("controlled")
    if len(obj["bones"]) != 16:
        raise ValueError("Paleta de ossos inválida para Puppet")
    program.puppets.append(i)
    program.fields.append(f"puppet::Body puppet{i};")
    ref = f"vars.puppet{i}"
    body = f"s.object[{i}]"
    init.extend([f"{ref}={{}};", f"{body}.speed=0;"])
    dx, dy = motion["forward"]
    init.extend([f"{ref}.x={number(dy)};", f"{ref}.y={number(-dx)};"])
    latency = max(1, round(30 * motion["settings"].get("reaction_delay", 0.065)))
    steps.extend(["{", f"auto& actor={ref}; auto& visual={body};"])
    if combat:
        target = "vars.hero" if player else f"vars.foe[{motion['foe']}]"
        # Read health after the damage tree. Blocked attacks have no impulse.
        init.append(f"{ref}.hp={target}.hp;")
        steps.extend(
            [
                f"const auto& agent={target};",
                f"if (actor.hp>agent.hp) actor.impulse(c3d::clamp((actor.hp-agent.hp)/20.f,.25f,1.5f),{latency});",
                "actor.hp=agent.hp;",
            ]
        )
    else:
        program.tap = program.input_used = True
        if parts:
            inputs.append(f"if(actionTap) {ref}.impulse(1.f,{latency});")
    if parts:
        steps.extend(
            [
                "static constexpr puppet::Joint joints[]={" + ",".join(parts) + "};",
                f"actor.step(joints,{len(parts)});",
            ]
        )
    if clips:
        idle = clips.get("idle", -1)
        init.append(f"{body}.clip={idle};")
        steps.append(f"int action={idle}; float speed=1.f;")
        if combat and "run" in clips:
            moving = "agent.pace>.1f" if enemy else "agent.velocity.length_squared()>.01f"
            steps.append(f"if ({moving}) action={clips['run']};")
        if combat and "attack" in clips:
            if enemy:
                # Match VaelGo's fallback clip contact at 50% of the cycle.
                steps.append(
                    f"if (agent.state==vael::Windup || (agent.state==vael::Recover && visual.clip=={clips['attack']} && visual.time<{number(duration['attack'])})) {{ action={clips['attack']}; speed={number(15 * duration['attack'])}/c3d::max(1,agent.move.windup); }}"
                )
            else:
                steps.append(
                    f"if (agent.reload>0) {{ action={clips['attack']}; speed={number(duration['attack'] / 0.35)}; }}"
                )
        if combat and enemy:
            for k, label in enumerate(motion.get("spells", [])):
                if label in clips:
                    gate = f"agent.second=={int(k)} && " if len(motion["spells"]) == 2 else ""
                    steps.append(
                        f"if ({gate}agent.state==vael::Ritual) {{ action={clips[label]}; speed={number(duration[label])}/c3d::max(agent.windup,.01f); }}"
                    )
        if combat and player:
            for label, gate, seconds in [
                ("crouchidle", "agent.crouched", None),
                ("swordheavy", "agent.reload>0 && agent.heavySwing", 0.68),
                ("swordblock", "agent.guard>0", 0.24),
                ("jump", "agent.airborne", 0.4),
                ("roll", "agent.dodge", 8 / 30),
            ]:
                if label in clips:
                    speed = number(duration[label] / seconds if seconds else 1)
                    steps.append(f"if ({gate}) {{ action={clips[label]}; speed={speed}; }}")
        if "hit" in clips:
            steps.append(f"if(actor.hit) action={clips['hit']};")
        if "talk" in clips and program.dialogue:
            steps.append(f"if(vars.page && vars.speaker=={i}) action={clips['talk']};")
        steps.append("actor.play(visual,action,speed);")
    else:
        steps.append("(void)visual;")
    steps.append("}")


def code(levels):
    if not any(scene[0].puppets for scene in levels):
        return []
    lines = [
        "#define C3D_POSE_MODIFIER gdPuppet",
        "template<class State> const puppet::Body* gdPuppet(const State& s,int index) {",
        "switch(s.scripts.level) {",
    ]
    for level, (prog, *_) in enumerate(levels):
        if prog.puppets:
            lines.append(f"case {level}: switch(index) {{")
            for i in prog.puppets:
                lines.append(f"case {i}: return &s.scripts.level{level}.puppet{i};")
            lines.append("default: break; } break;")
    return lines + ["default: break; } return nullptr; }"]

// InputMap do projeto. O teclado chega em usos HID, o gamepad em bitmasks
// do CelerOS. Nenhum evento é injetado no sistema pelo jogo.
function createInput() {
    var bindings=data.actions, actions=Object.keys(bindings);
    var state=Object.create(null), keys={}, pad=[], axes=[], mods=0, pointer=null, handled=false;
    var padBits=[0,1,2,3,8,10,9,11,12,4,5], dpadBits=[0,2,3,1];
    var api={};
    function entry(name) {
        if (!state[name]) throw Error("Ação não configurada: "+name);
        return state[name];
    }
    actions.forEach(function (name) {
        state[name]={raw:0,strength:0,pressed:false,manual:0};
    });
    function contribution(b) {
        switch (b[0]) {
            case "key": return keys[b[1]] && (mods & b[2])===b[2]?1:0;
            case "mouse": return pointer && b[1]===1?1:0;
            case "pad": return pad[b[1]]?1:0;
            case "axis": return Math.max(0,(axes[b[1]]||0)*b[2]);
        }
        return 0;
    }
    function refresh() {
        for (var i=0;i<actions.length;i++) {
            var name=actions[i],s=state[name],map=bindings[name],dead=map[0],events=map[1];
            var raw=s.touch?1:s.manual,strength=raw;
            for (var j=0;j<events.length;j++) {
                var v=contribution(events[j]);
                raw=Math.max(raw,v);
                if (events[j][0]==="axis" && v<1) v=dead>=1?0:Math.max(0,(v-dead)/(1-dead));
                strength=Math.max(strength,v);
            }
            s.raw=raw;
            s.strength=strength;
            if (s.pressed!==(strength>0)) {
                s.pressed=strength>0;
                if (s.pressed) s.down=true;
                else s.up=true;
            }
        }
    }
    api.is_action_pressed=function (name) { return entry(name).pressed; };
    api.is_action_just_pressed=function (name) { return !api.physicsStep && !!(entry(name).down || (api.physicsStep===0 && entry(name).nextDown)); };
    api.is_action_just_released=function (name) { return !api.physicsStep && !!(entry(name).up || (api.physicsStep===0 && entry(name).nextUp)); };
    api.get_action_strength=function (name) { return entry(name).strength; };
    api.get_action_raw_strength=function (name) { return entry(name).raw; };
    api.get_axis=function (neg,pos) { return entry(pos).strength-entry(neg).strength; };
    api.get_vector=function (left,right,up,down,dz) {
        var x=entry(right).raw-entry(left).raw,y=entry(down).raw-entry(up).raw,r=Math.sqrt(x*x+y*y);
        if (dz===undefined || dz<0)
            dz=(bindings[left][0]+bindings[right][0]+bindings[up][0]+bindings[down][0])*0.25;
        if (r<=dz) return [0,0];
        var gain=r>1?1/r:(r-dz)/((1-dz)*r);
        return [x*gain,y*gain];
    };
    api.action_press=function (name,strength) {
        entry(name).manual=strength===undefined?1:Math.min(1,Math.max(0,strength));
        refresh();
    };
    api.action_release=function (name) { api.action_press(name,0); };
    api.is_key_pressed=api.is_physical_key_pressed=function (key) { return !!keys[key]; };
    api.is_mouse_button_pressed=function (button) { return button===1 && !!pointer; };
    api.is_joy_button_pressed=function (device,button) { return device===0 && !!pad[button]; };
    api.get_joy_axis=function (device,axis) { return device===0?axes[axis]||0:0; };
    api.has_action=function (name) { return !!state[name]; };
    api.get_actions=function () { return actions.slice(); };
    api.action_get_deadzone=function (name) { return bindings[name][0]; };
    viewport.set_input_as_handled=function () { handled=true; };
    viewport.is_input_handled=function () { return handled; };
    function route(n,method,ev) {
        if (!n || handled || !n.$inside) return;
        for (var i=n.children.length-1;i>=0 && !handled;i--) route(n.children[i],method,ev);
        if (!handled && n[method]) n[method](ev);
    }
    function send(ev,kind,id) {
        var autoloads=Object.keys(globals);
        function dispatch(method) {
            route(tree.current_scene,method,ev);
            for (var i=autoloads.length-1;i>=0 && !handled;i--) route(globals[autoloads[i]],method,ev);
        }
        handled=false;
        ev.is_pressed=function () { return !!ev.pressed; };
        ev.is_echo=function () { return !!ev.echo; };
        ev.is_action=function (action) {
            return !!bindings[action] && bindings[action][1].some(function (b) {
                return b[0]===kind && b[1]===id && (kind!=="key" || (mods&b[2])===b[2]) &&
                    (kind!=="axis" || ev.axis_value*b[2]>0);
            });
        };
        ev.is_action_pressed=function (action,allowEcho) {
            return !!(ev.pressed && (!ev.echo || allowEcho) && ev.is_action(action));
        };
        ev.is_action_released=function (action) { return !ev.pressed && ev.is_action(action); };
        dispatch("_input");
        if (!handled && !(ev.position && hit(ev.position))) dispatch("_unhandled_input");
    }
    function keyboard(bus) {
        for (var i=0;i<64;i++) {
            var key=bus.poll();
            if (!key) break;
            var code=data.keys[key.key],echo=!!keys[code];
            mods=(key.mods|key.mods>>4)&15;
            if (!code) continue;
            keys[code]=!!key.down;
            refresh();
            send({type:"InputEventKey",keycode:code,physical_keycode:code,pressed:!!key.down,
                echo:echo && !!key.down,ctrl_pressed:!!(mods&1),shift_pressed:!!(mods&2),
                alt_pressed:!!(mods&4),meta_pressed:!!(mods&8)},"key",code);
        }
    }
    function gamepad(p) {
        var i,v;
        if (!p || !p.seq) return;
        for (i=0;i<15;i++) {
            v=!!(i<11?p.buttons & (1<<padBits[i]):p.dpad & (1<<dpadBits[i-11]));
            if (v===!!pad[i]) continue;
            pad[i]=v;
            refresh();
            send({type:"InputEventJoypadButton",button_index:i,pressed:v,device:0},"pad",i);
        }
        var a=[p.lx,p.ly,p.rx,p.ry,p.buttons&64?127:0,p.buttons&128?127:0];
        for (i=0;i<a.length;i++) {
            v=(a[i]||0)/127;
            if (v===(axes[i]||0)) continue;
            axes[i]=v;
            refresh();
            send({type:"InputEventJoypadMotion",axis:i,axis_value:v,pressed:Math.abs(v)>0.5,device:0},"axis",i);
        }
    }
    api.begin=function (p,bus,buttons) {
        var old=pointer;
        if (data.touch) {
            var changed=false;
            for (var i=0;i<data.touch.length;i++) {
                var name=data.touch[i][0],value=!!(buttons && buttons[name]);
                // Botão com acorde (a+b): vale para cada ação, como no APP1.
                var held=state[name]?[name]:name.split("+");
                for (var k=0;k<held.length;k++) {
                    var s=entry(held[k]);
                    if (!!s.touch!==value) {
                        s.touch=value;
                        changed=true;
                    }
                }
            }
            if (changed) refresh();
        }
        if (bus) {
            if (bus.poll) keyboard(bus);
            if (bus.padState) gamepad(bus.padState());
        }
        pointer=p;
        if (!!p!==!!old) {
            refresh();
            send({type:"InputEventScreenTouch",index:0,pressed:!!p,position:p||old});
            if (data.emulate_mouse)
                send({type:"InputEventMouseButton",button_index:1,pressed:!!p,position:p||old},"mouse",1);
        } else if (p && !gdEq(p,old)) {
            send({type:"InputEventScreenDrag",index:0,position:p,relative:sub(p,old)});
            if (data.emulate_mouse)
                send({type:"InputEventMouseMotion",position:p,relative:sub(p,old)});
        }
    };
    api.end=function (count) {
        for (var i=0;i<actions.length;i++) {
            var s=state[actions[i]];
            s.nextDown=!count && (s.down || s.nextDown);
            s.nextUp=!count && (s.up || s.nextUp);
            s.down=s.up=false;
        }
    };
    return api;
}

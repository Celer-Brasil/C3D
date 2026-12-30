// SceneTree 2D da C3D. O mesmo módulo roda no Node e no Duktape da placa.
module.exports = function (data, storage) {
    "use strict";
    var globals = {}, tree = {}, next = data.main, down, focus, hover, held, buttons, quit = false;
    // GENERATED
    var fixed=data.physics2d || data.clock, carry=0, processDelta=0, physicsDelta=0, camera=null;
    function signNumber(x) { return x<0?-1:x>0?1:0; }
    function moveToward(x,y,step) { return Math.abs(y-x)<=step?y:x+signNumber(y-x)*step; }
    function unit(a) {
        var len=Math.sqrt(a[0]*a[0]+a[1]*a[1]+(a.length===3?a[2]*a[2]:0));
        if(a.length===3) return len?gdMul(a,1/len):[0,0,0];
        return len?[a[0]/len,a[1]/len]:[0,0];
    }
    function transform(n) {
        var x=0,y=0,r=0,t,c,s;
        while (n) {
            if (n.spatial) break;
            if (n.rotation) {
                c=Math.cos(n.rotation); s=Math.sin(n.rotation);
                t=x*c-y*s; y=y*c+x*s; x=t; r+=n.rotation;
            }
            if (n.position) { x+=n.position[0]; y+=n.position[1]; }
            n=n.$parent;
        }
        return [[x,y],r];
    }
    function diagnostic(message) {
        if(data.$log) data.$log(String(message));
    }
    function audioResource(path) {
        if(!/\.(ogg|wav|mp3)$/i.test(path)) throw Error("Recurso sem suporte: "+path);
        return path;
    }
    function resizeArray(a,n) {
        if(n<0 || n>65536 || n!==Math.floor(n)) throw Error("Tamanho de array inválido");
        while(a.length<n) a.push(null);
        a.length=n;
        return 0;
    }
    function randomItem(a) { return a.length?a[randomRange(0,a.length-1)]:null; }
    function interpolateValue(a,b,t) { return gdAdd(a,mul(sub(b,a),t)); }
    function vectorMetric(a,b,dot) {
        var x=dot?a:sub(a,b), y=dot?b:x;
        var v=x[0]*y[0]+x[1]*y[1]+(x.length===3?x[2]*y[2]:0);
        return dot?v:Math.sqrt(v);
    }
    function lengthOf(a) { return typeof a === "number" ? a : a.length; }
    function vec3(x,y,z) { return arguments.length?[x,y,z]:[0,0,0]; }
    function vec(x,y) { return [x,y]; }
    function ivec(x,y) { return [gdInt(x),gdInt(y)]; }
    function sub(a,b) { return Array.isArray(a) ? (a.length===3?[a[0]-b[0],a[1]-b[1],a[2]-b[2]]:[a[0]-b[0],a[1]-b[1]]) : a-b; }
    function mul(a,b) {
        if (Array.isArray(a) && Array.isArray(b)) return a.length===3?[a[0]*b[0],a[1]*b[1],a[2]*b[2]]:[a[0]*b[0],a[1]*b[1]];
        return Array.isArray(b) ? gdMul(b,a) : gdMul(a,b);
    }
    function randomRange(lo,hi) { return lo + Math.floor(Math.random()*(hi-lo+1)); }
    function wrap(x,lo,hi) { return lo + gdPosmod(x-lo,hi-lo); }

    function duplicate(a) {
        return Array.isArray(a) ? a.map(duplicate) : a;
    }
    function shuffle(a) {
        for (var i=a.length-1;i>0;i--) {
            var j=randomRange(0,i), value=a[j];
            a[j]=a[i]; a[i]=value;
        }
    }
    function formatText(fmt,values) {
        var args=Array.isArray(values)?values:[values], i=0;
        return fmt.replace(/%([0-9]*)([ds%])/g,function (_,size,type) {
            if (type==="%") return "%";
            var text=String(type==="d"?gdInt(args[i++]):args[i++]);
            while (text.length<Number(size)) text=(size[0]==="0"?"0":" ")+text;
            return text;
        });
    }

    function key(path) {
        if (path.slice(0,7) !== "user://") throw Error("FileAccess: use user://");
        var h = 0, i;
        for (i=7; i<path.length; i++) h = ((h*31)+path.charCodeAt(i))|0;
        return "gd"+(h>>>0).toString(16);
    }
    var files = {
        READ:1, WRITE:2, error:0,
        get_open_error:function () { return this.error; },
        file_exists:function (path) { return storage.get(key(path),"") !== ""; },
        open:function (path,mode) {
            var k=key(path);
            this.error = mode===1 && !this.file_exists(path) ? 7 : 0;
            if (this.error) return null;
            return {
                get_as_text:function () { return storage.get(k,""); },
                store_string:function (s) {
                    if (mode!==2 || !storage.set(k,s)) throw Error("Falha ao salvar "+path);
                }
            };
        }
    };
    var Json = {stringify:JSON.stringify, "new":function () {
        var value;
        return {parse:function (s) {
            try { value=JSON.parse(s); return 0; } catch (e) { return 43; }
        }, get_data:function () { return value; }};
    }};

    var timers=[], deferred=[], pendingFree=[], physicsUsed=false;
    var slice=Array.prototype.slice;
    function valid(n) { return !!n && !n.$dead; }
    function bindArgs(fn,args) {
        function bound() { return fn.apply(null,slice.call(arguments).concat(args)); }
        bound.$owner=fn.$owner;
        bound.$base=fn;
        bound.$args=args;
        return bound;
    }
    function unbindArgs(fn,args) {
        function unbound() { return fn.apply(null,slice.call(arguments,0,arguments.length-args[0])); }
        unbound.$owner=fn.$owner;
        unbound.$base=fn;
        unbound.$drop=args[0];
        return unbound;
    }
    function same(a,b) {
        return a===b || (a.$base && b.$base && a.$drop===b.$drop &&
            gdEq(a.$args,b.$args) && same(a.$base,b.$base));
    }
    function invoke(item,args) {
        if (!item.owner || valid(item.owner)) item.fn.apply(item.owner,args);
    }
    function detach(item) {
        var incoming=item.owner && item.owner.$incoming;
        item.source.listeners.splice(item.source.listeners.indexOf(item),1);
        if (incoming) incoming.splice(incoming.indexOf(item),1);
    }
    function Signal(n) { this.node=n; this.listeners=[]; }
    Signal.prototype.find=function (fn) {
        for (var i=0;i<this.listeners.length;i++)
            if (same(fn,this.listeners[i].fn)) return this.listeners[i];
    };
    Signal.prototype.is_connected=function (fn) { return !!this.find(fn); };
    Signal.prototype.connect=function (fn,flags) {
        var owner=fn && fn.$owner,item=this.find(fn);
        if (typeof fn!=="function" || (flags & ~31)) throw Error("Conexão inválida");
        if (item) {
            if (!(flags & 8)) return 31;
            item.count++;
            return 0;
        }
        item={fn:fn,flags:flags||0,owner:owner,source:this,count:1};
        this.listeners.push(item);
        if (owner) (owner.$incoming || (owner.$incoming=[])).push(item);
        return 0;
    };
    Signal.prototype.disconnect=function (fn) {
        var item=this.find(fn);
        if (item && --item.count===0) detach(item);
    };
    Signal.prototype.emit=function () {
        var list=this.listeners.slice(), i,item,args;
        // Um callback pode emitir o sinal recursivamente ou instalar novos ouvintes.
        for (i=0;i<list.length;i++) if (list[i].flags & 4) detach(list[i]);
        for (i=0;i<list.length;i++) {
            item=list[i];
            args=item.flags & 16?slice.call(arguments).concat([this.node]):arguments;
            if (item.flags & 1) deferred.push([item,slice.call(args)]);
            else invoke(item,args);
        }
    };
    function signal(n,name) {
        if (name==="child_entered_tree" || name==="child_exiting_tree" || name==="child_order_changed")
            n.$childEvents=true;
        var signals=n.$signals || (n.$signals=Object.create(null));
        var s=signals[name] || (signals[name]=new Signal(n));
        if (n.$localSignal===name) {
            n.$localSignal=null;
            s.connect(n.$localCallback);
            n.$localCallback=null;
        }
        return s;
    }
    function emit(n,name,args) {
        if (n.$localSignal===name && valid(n)) {
            n.$localCallback.apply(n,args);
            return;
        }
        var s=n.$signals && n.$signals[name];
        if (s) s.emit.apply(s,args);
    }
    function coroutine(owner,run) {
        var done;
        function finish(value) {
            if (done) done.emit(value);
            return value;
        }
        function resume(value) {
            if (!(value instanceof Signal)) return run(resume,finish,value);
            if (!done) done=new Signal(owner);
            value.connect(wake,4);
            return done;
        }
        function wake(value) {
            run(resume,finish,arguments.length>1?slice.call(arguments):arguments.length?value:null);
        }
        wake.$owner=owner;
        return run(resume,finish,null);
    }
    tree.process_frame=new Signal(tree);
    tree.physics_frame=new Signal(tree);
    tree.scene_changed=new Signal(tree);
    tree.paused=false;
    tree.create_timer=function (seconds,always,physics,ignoreScale) {
        var timer={time_left:seconds,always:always!==false,physics:!!physics};
        timer.timeout=new Signal(timer);
        timers.push(timer);
        return timer;
    };
    function updateTimers(dt,physics) {
        // Só processar os temporizadores já existentes no início desta fase.
        for (var i=0,end=timers.length;i<end;i++) {
            var timer=timers[i];
            if (timer.physics!==physics || (!timer.always && tree.paused)) continue;
            timer.time_left-=dt;
            if (timer.time_left<=1e-9) {
                timers.splice(i--,1);
                end--;
                timer.time_left=0;
                timer.timeout.emit();
            }
        }
    }
    function flush() {
        for (var i=0;i<deferred.length;i++) invoke(deferred[i][0],deferred[i][1]);
        deferred.length=0;
        if (pendingFree.length) releaseQueued();
    }
    tree.change_scene_to_file = function (path) { next=path; return 0; };
    tree.quit = function () { quit=true; };
    tree.get_nodes_in_group=function (group) {
        var result=[];
        function scan(n) {
            if (!n || !n.$inside) return;
            if (n.is_in_group(group)) result.push(n);
            n.children.forEach(scan);
        }
        Object.keys(globals).forEach(function (key) { scan(globals[key]); });
        scan(tree.current_scene);
        return result;
    };
    tree.get_first_node_in_group=function (group) { return tree.get_nodes_in_group(group)[0] || null; };
    tree.get_node_count_in_group=function (group) { return tree.get_nodes_in_group(group).length; };
    tree.call_group=function (group,method) {
        var args=slice.call(arguments,2);
        tree.get_nodes_in_group(group).forEach(function (n) {
            if (typeof n[method]==="function" && method[0]!=="$" && method!=="constructor")
                n[method].apply(n,args);
        });
    };
    tree.set_group=function (group,prop,value) {
        if (prop[0]==="$" || prop==="__proto__" || prop==="constructor") throw Error("Propriedade inválida");
        tree.get_nodes_in_group(group).forEach(function (n) {
            if (prop in n && typeof n[prop]!=="function") n[prop]=value;
        });
    };
    var viewport={get_visible_rect:function () { return rect2(0,0,data.size[0],data.size[1]); }};
    var gdInput=createInput();

    // Uma tela de controles pode ficar vários segundos sem alteração.
    // Separar as mudanças de geometria (incluem os alvos de toque) das
    // alterações que afetam apenas os pixels do próprio controle.
    var lastDraw=null, layout=true, changes=[], rows=null, forcePaint=true;
    var buttonCount=0, reindex=true;
    function invalidateLayout() { layout=forcePaint=true; }
    function invalidate(n) {
        if (layout && n.$slot!==undefined && n.type!=="TextureButton") forcePaint=true;
        if (!layout && n.$inside && !n.$dirty) {
            n.$dirty=true;
            changes.push(n);
        }
    }
    var watched=Object.create(null);
    function watch(name) {
        var slot=watched[name]="$ui_"+name;
        Object.defineProperty(Node.prototype,name,{
            get:function () { return this[slot]; },
            set:function (value) {
                if (value===this[slot]) return;
                this[slot]=value;
                if (!this.$inside) {
                    if (this.$slot!==undefined) forcePaint=true;
                    return;
                }
                if (name==="disabled" && value && focus && focus[0]===this) {
                    focus=null;
                    this.$pressing=false;
                    emit(this,"button_up",[]);
                }
                if (name==="columns" || name==="size") queueGrid(this);
                if (name==="custom_minimum_size" || name==="size_flags_horizontal" ||
                        name==="size_flags_vertical" || name==="visible") queueGrid(this.$parent);
                if (data.retained && (name==="texture_normal" || name==="text")) invalidate(this);
                else if (name==="position" && this.type==="TextureButton") layout=true;
                else invalidateLayout();
            }
        });
    }
    function Node() {}
    Node.prototype = {
        queue_redraw:invalidateLayout,
        connect:function (name,fn,flags) { return signal(this,name).connect(fn,flags); },
        disconnect:function (name,fn) { signal(this,name).disconnect(fn); },
        is_connected:function (name,fn) { return signal(this,name).is_connected(fn); },
        emit_signal:function (name) { emit(this,name,slice.call(arguments,1)); return 0; },
        call_deferred:function (method) {
            var fn=this[method];
            if (typeof fn!=="function" || method==="constructor" || method[0]==="$")
                throw Error("Método inválido "+method);
            deferred.push([{owner:this,fn:fn},slice.call(arguments,1)]);
        },
        add_to_group:function (group) {
            if (!this.groups) this.groups=[];
            if (!this.is_in_group(group)) this.groups.push(group);
        },
        remove_from_group:function (group) { if (this.groups) gdErase(this.groups,group); },
        is_in_group:function (group) { return !!this.groups && this.groups.indexOf(group)>=0; },
        get_groups:function () { return (this.groups||[]).slice(); },
        is_inside_tree:function () { return !!this.$inside; },
        is_queued_for_deletion:function () { return !!this.$free; },
        request_ready:function () { this.$started=false; },
        get_index:function () { return this.$parent?this.$parent.children.indexOf(this):-1; },
        get_viewport_rect:function () { return viewport.get_visible_rect(); },
        get_viewport_size:function () { return data.size.slice(); },
        get_physics_process_delta_time:function () { return physicsDelta; },
        get_process_delta_time:function () { return processDelta; },
        set_deferred:function (key,value) {
            if (key[0]==="$" || key==="__proto__" || key==="constructor" || typeof this[key]==="function")
                throw Error("Propriedade inválida "+key);
            deferred.push([{owner:this,fn:function () { this[key]=value; }},[]]);
        },
        get_viewport:function () { return viewport; },
        get_tree:function () { return tree; },
        get_parent:function () { return this.$parent; },
        get_children:function () { return this.children.slice(); },
        get_child_count:function () { return this.children.length; },
        get_child:function (i) { return this.children[i<0 ? this.children.length+i : i]; },
        get_node:function (path) {
            var n=this.get_node_or_null(path);
            if (!n) throw Error(this.name+": nó ausente "+path);
            return n;
        },
        has_node:function (path) { return !!this.get_node_or_null(path); },
        get_node_or_null:function (path) {
            var n=this, parts=path.split("/"), i, j, p;
            if (path.slice(0,6)==="/root/") {
                n=globals[parts[2]] || (tree.current_scene && tree.current_scene.name===parts[2]?tree.current_scene:null);
                if (!n) return null;
                parts=parts.slice(3);
            }
            for (i=0;i<parts.length;i++) {
                p=parts[i];
                if (p===".") continue;
                if (p==="..") n=n.$parent;
                else if (p[0]==="%") n=n.$scene.$unique && n.$scene.$unique[p.slice(1)];
                else {
                    for (j=0;j<n.children.length && n.children[j].name!==p;j++) {}
                    n=n.children[j];
                }
                if (!valid(n)) return null;
            }
            return n;
        },
        is_ancestor_of:function (node) {
            for (var p=node.$parent;p;p=p.$parent) if (p===this) return true;
            return false;
        },
        reparent:function (parent,keep) {
            if (!this.$parent || !valid(parent) || parent===this || this.is_ancestor_of(parent))
                throw Error("Novo pai inválido");
            if (parent===this.$parent) return;
            var pose=keep!==false && this.position && transform(this);
            this.$parent.remove_child(this);
            parent.add_child(this);
            if (pose) {
                this.global_position=pose[0];
                if (!this.size) this.rotation=pose[1]-transform(parent)[1];
            }
        },
        add_sibling:function (sibling) {
            if (!this.$parent) throw Error("Nó sem pai");
            this.$parent.$attach(sibling,this.get_index()+1);
        },
        $attach:function (child,at) {
            if (!valid(child) || child.$parent || child.$inside) throw Error("Nó já vinculado ou inválido");
            for (var p=this;p;p=p.$parent) if (p===child) throw Error("Ciclo na árvore");
            if (child.type==="CollisionShape2D") { this.$single=null; this.$shapeCount=-1; }
            if (child.$paint) for (var ancestor=this;ancestor;ancestor=ancestor.$parent)
                ancestor.$paint=true;
            if (at===undefined) this.children.push(child);
            else this.children.splice(at,0,child);
            child.$parent=this;
            if (this.$inside) {
                if (!world && !this.$childEvents && !child.children.length && !child.$signals && !child._enter_tree &&
                        !child.$ready && !child._ready && !child.autostart && !child.autoplay &&
                        child.type!=="Camera2D" && (!child.$localSignal || child.$localSignal==="gui_input")) {
                    // Folha sem callbacks de entrada ou inicialização.
                    ticks=null; layout=true; child.$inside=child.$started=true;
                } else ready(child);
                if (data.grids) queueGrid(this);
            }
            if (this.$childEvents) emit(this,"child_order_changed",[]);
        },
        add_child:function (child) {
            this.$attach(child);
        },
        remove_child:function (child) {
            var i=this.children.indexOf(child);
            if (i<0) throw Error("Filho ausente");
            var inside=child.$inside;
            if (inside) leave(child);
            if (child.type==="CollisionShape2D") { this.$single=null; this.$shapeCount=-1; }
            this.children.splice(i,1);
            child.$parent=null;
            if (this.$childEvents) emit(this,"child_order_changed",[]);
            if (inside) exited(child);
            if (this.$inside) queueGrid(this);
        },
        move_child:function (child,i) {
            var a=this.children, index=a.indexOf(child);
            if (index<0) throw Error("Filho ausente");
            ticks=null; layout=true;
            a.splice(index,1);
            a.splice(i<0?a.length+1+i:i,0,child);
            if (this.$childEvents) emit(this,"child_order_changed",[]);
            if (this.$inside) queueGrid(this);
        },
        queue_free:function () {
            if (!this.$free) pendingFree.push(this);
            this.$free=true;
        },
        show:function () { this.visible=true; },
        hide:function () { this.visible=false; },
        start:function (time) {
            if (time>0) this.wait_time=time;
            this.time_left=this.wait_time;
        },
        stop:function () { this.time_left=0; this.$clip=null; },
        is_stopped:function () { return !this.time_left; },
        play:function (name) {
            this.$clip=this.clips[name];
            if (!this.$clip) throw Error("Animação ausente "+name);
            this.$clipName=name;
            this.$time=0;
        }
    };
    controlMethods(Node.prototype);
    watch("disabled");
    if (data.buttonTextures)
        "texture_pressed texture_hover texture_hover_pressed texture_disabled action_mode toggle_mode".split(" ").forEach(watch);
    if (data.retained || data.grids) "size visible".split(" ").forEach(watch);
    if (data.grids) "columns custom_minimum_size size_flags_horizontal size_flags_vertical".split(" ").forEach(watch);
    if (data.retained)
        ("position rotation $alpha text texture_normal color image bg theme_type_variation " +
            "offset centered font_size uppercase align valign border thickness min_value max_value enabled camera_offset")
            .split(" ").forEach(watch);
    Object.defineProperty(Node.prototype,"global_position",{
        get:function () { return this.spatial?this.position.slice():transform(this)[0]; },
        set:function (v) {
            if(this.spatial) { this.position=v.slice(); return; }
            var origin=transform(this.$parent),p=sub(v,origin[0]),r=origin[1],c=Math.cos(r),s=Math.sin(r);
            this.position=[c*p[0]+s*p[1],c*p[1]-s*p[0]];
        }
    });
    var world=createPhysics(Node.prototype);
    // Só alocar sinais acessados por código ou persistidos na cena.
    ("body_shape_entered body_shape_exited area_shape_entered area_shape_exited sleeping_state_changed area_entered area_exited body_entered body_exited timeout pressed button_down button_up toggled gui_input value_changed animation_finished ready tree_entered tree_exiting tree_exited child_entered_tree child_exiting_tree child_order_changed")
        .split(" ").forEach(function (name) {
            Object.defineProperty(Node.prototype,name,{
                get:function () { return signal(this,name); },
                set:function (v) { Object.defineProperty(this,name,{value:v,writable:true,configurable:true}); }
            });
        });

    function wire(n) {
        if(n.node_refs) for(var key in n.node_refs) n[key]=n.$scene.get_node(n.node_refs[key]);
        var links=n.links || [],i,link,target,fn;
        for (i=0;i<links.length;i++) {
            link=links[i];
            target=link[1]==="."?n.$scene:n.$scene.get_node(link[1]);
            fn=target[link[2]];
            if (typeof fn!=="function") throw Error("Callback ausente "+link[2]);
            // Um único evento local persistido não precisa de uma lista de
            // ouvintes até a primeira consulta, conexão ou desconexão em script.
            if (links.length===1 && !n.$signals && link.length===3 && n===target && fn.$owner===n &&
                    link[0].slice(0,6)!=="child_") {
                n.$localSignal=link[0]; n.$localCallback=fn;
                break;
            }
            if (!fn.$owner) { fn=fn.bind(target); fn.$owner=target; }
            if (link[4] && link[4].length) fn=bindArgs(fn,link[4]);
            if (link[5]) fn=unbindArgs(fn,[link[5]]);
            signal(n,link[0]).connect(fn,link[3]);
        }
        if (n.children.length) n.children.forEach(wire);
    }

    var constructed=0,removed=0;
    function make(def,scene,template) {
        if (data.$yield && ++constructed%32===0) data.$yield();
        var n=template?Object.create(template.base):new Node(), i,k;
        if (!scene) { scene=n; if (def.children && def.children.length) n.$unique={}; }
        n.$scene=scene;
        if (template) {
            for (i=0;i<template.arrays.length;i++) {
                var a=template.arrays[i],values=a[1];
                n[a[0]]=values.length===2?[values[0],values[1]]:values.slice();
            }
        } else for (k in def) if (k!=="children") n[k]=Array.isArray(def[k])?def[k].slice():def[k];
        if (n.unique) {
            if (!scene.$unique) scene.$unique={};
            scene.$unique[n.name]=n;
        }
        if (!template || template.base.$drawable===undefined) {
            var base=template?template.base:n;
            base.$drawable=n.image>=0 || n.bg>=0 || n.type==="Sprite2D" || n.type==="TextureRect" ||
                n.type==="Button" || n.type==="TextureButton" || n.type==="Label" || n.type==="ColorRect" ||
                n.type==="PanelContainer" || n.type==="HSlider" || n.type==="TextureProgressBar";
            base.$paint=base.$drawable;
            base.$button=n.type==="TextureButton" || n.type==="Button" || n.type==="HSlider";
        }
        if(n.type==="AudioStreamPlayer" || n.type==="AudioStreamPlayer3D") {
            n.playing=false;
            n.play=function(){ this.playing=true; };
            n.stop=function(){ this.playing=false; };
        }
        n.children=[];
        for (i=0;i<(def.children||[]).length;i++) n.add_child(make(def.children[i],scene));
        if (n.script) scripts[n.script](n);
        if (def.props && (!template || template.props)) for (k in def.props) n[k]=Array.isArray(def.props[k])?def.props[k].slice():def.props[k];
        if (n._physics_process || n.physics) physicsUsed=true;
        if (n===scene && (n.links || n.children.length)) wire(n);
        return n;
    }
    function packed(path) {
        if (data.textures[path]!==undefined) return data.textures[path];
        path=data.aliases[path] || path;
        var def=data.scenes[path],template;
        return {instantiate:function () {
            if (!def) throw Error("Cena ausente "+path);
            // Compartilhar os valores iniciais escalares de cenas instanciadas
            // repetidamente. Vetores, filhos, script e sinais seguem por instância.
            if (data.retained && !template) {
                template={base:new Node(),arrays:[],props:def.props && Object.keys(def.props).length};
                for (var k in def) if (k!=="children") {
                    if (Array.isArray(def[k]) && k!=="minimum" && k!=="grid_gap" && k!=="links") {
                        // O nó ainda está fora da árvore. O valor inicial
                        // não requer agendamento de layout nem redesenho.
                        template.arrays.push([watched[k] || k,def[k]]);
                    } else template.base[k]=def[k];
                }
            }
            return make(def,null,template);
        }};
    }
    function enter(n) {
        if (n.$inside) return;
        ticks=null; layout=true;
        n.$inside=true;
        if (world) world.register(n);
        if (n.type==="Camera2D" && n.enabled && !camera) camera=n;
        if (n._enter_tree) n._enter_tree();
        emit(n,"tree_entered",[]);
        if (n.$parent && n.$parent.$childEvents) emit(n.$parent,"child_entered_tree",[n]);
        if (n.children.length) n.children.forEach(enter);
    }
    function startNode(n) {
        if (n.children.length) n.children.forEach(startNode);
        if (n.$started) return;
        n.$started=true;
        if (n.autostart) n.start();
        if (n.autoplay) n.play(n.autoplay);
        if (n.$ready) n.$ready();
        if (n._ready) n._ready();
        emit(n,"ready",[]);
    }
    function ready(n) { enter(n); startNode(n); }
    function leave(n) {
        if (hover===n) hover=null;
        if (focus && focus[0]===n) { focus=null; n.$pressing=false; }
        for (var i=n.children.length-1;i>=0;i--) leave(n.children[i]);
        if (n._exit_tree) n._exit_tree();
        emit(n,"tree_exiting",[]);
        if (n.$parent && n.$parent.$childEvents) emit(n.$parent,"child_exiting_tree",[n]);
        if (world) world.unregister(n);
        if (camera===n) camera=null;
        ticks=null; layout=true;
        n.$inside=false;
    }
    // O Godot só avisa tree_exited depois de remover o ramo da lista
    // do pai e emitir child_order_changed.
    function exited(n) {
        for (var i=n.children.length-1;i>=0;i--) exited(n.children[i]);
        emit(n,"tree_exited",[]);
    }
    // A fila é FIFO. Uma sequência de irmãos sem observadores pode sair
    // com um só splice. Nunca antecipar a remoção além de um callback.
    function simpleLeaf(n) {
        return !n.children.length && !n.$signals && !n.$incoming && !n._exit_tree &&
            !n.unique && n.type!=="Camera2D" && n.type!=="CollisionShape2D" &&
            (!n.$localSignal || n.$localSignal==="gui_input");
    }
    function releaseQueued() {
        var i=0,first,p,a,index,n;
        while (i<pendingFree.length) {
            n=pendingFree[i];
            p=n.$parent;
            if (world || !p || p.$childEvents || i+1===pendingFree.length || pendingFree[i+1].$parent!==p || !simpleLeaf(n)) {
                i++;
                destroy(n);
                continue;
            }
            a=p.children;
            index=a.indexOf(n);
            if (index<0) throw Error("Filho ausente");
            first=i;
            do {
                if (n===hover) hover=null;
                if (focus && focus[0]===n) focus=null;
                n.$inside=false;
                n.$parent=null;
                n.$dead=true;
                if (n.$localSignal) n.$localSignal=n.$localCallback=null;
                if (data.$yield && ++removed%64===0) data.$yield();
                n=pendingFree[++i];
            } while (n && a[index+i-first]===n && simpleLeaf(n));
            a.splice(index,i-first);
            ticks=null; layout=true;
            if (p.$inside && data.grids) queueGrid(p);
        }
        pendingFree.length=0;
    }
    function destroy(n) {
        if (!valid(n)) return;
        if (data.$yield && ++removed%64===0) data.$yield();
        if (n.$parent) n.$parent.remove_child(n);
        else if (n.$inside) { leave(n); exited(n); }
        n.$dead=true;
        if (n.$localSignal) n.$localSignal=n.$localCallback=null;
        if (n===tree.current_scene) tree.current_scene=null;
        if (n.unique && n.$scene.$unique[n.name]===n) delete n.$scene.$unique[n.name];
        while (n.$incoming && n.$incoming.length) detach(n.$incoming[0]);
        if (n.$signals) Object.keys(n.$signals).forEach(function (key) {
            var a=n.$signals[key].listeners;
            while (a.length) detach(a[0]);
        });
        while (n.children.length) destroy(n.children[n.children.length-1]);
    }
    function change() {
        var path=next;
        next=null;
        focus=null;
        destroy(tree.current_scene);
        tree.current_scene=packed(path).instantiate();
        ready(tree.current_scene);
        tree.scene_changed.emit();
    }
    function ease(t,c) {
        if (c===1) return t;
        if (!c) return 0;
        if (c>0) return c<1?1-Math.pow(1-t,1/c):Math.pow(t,c);
        return t<0.5?Math.pow(t*2,-c)*0.5:1-Math.pow((1-t)*2,-c)*0.5;
    }
    function interpolate(track,clip,t) {
        var keys=track[1],j,p,q,end,u;
        for (j=keys.length-1;j>0 && keys[j][0]>t;j--) {}
        p=keys[j]; q=keys[j+1];
        if (!q && clip.loop && track[4]) q=keys[0];
        if (!q || track[3] || t<=p[0]) return p[1];
        end=q[0]+(q[0]<=p[0]?clip.length:0);
        u=ease((t-p[0])/(end-p[0]),p[2]);
        var a=p[1],b=q[1];
        if (typeof a==="number") return a+(b-a)*u;
        return [a[0]+(b[0]-a[0])*u,a[1]+(b[1]-a[1])*u];
    }
    // Refazer as duas listas em ordem de árvore apenas quando a hierarquia muda.
    var ticks=null;
    function collect(n) {
        if (n._process || (n.type==="Timer" || n.type==="AnimationPlayer") && !n.physics) ticks[0].push(n);
        if (n._physics_process || (n.type==="Timer" || n.type==="AnimationPlayer") && n.physics) ticks[1].push(n);
        for (var i=0;i<n.children.length;i++) collect(n.children[i]);
    }
    function tick(n,dt,physics) {
        var i,t,clip,track,target;
        if (physics) {
            if (n._physics_process) n._physics_process(dt);
        } else if (n._process) n._process(dt);
        if (n.type==="Timer" && !!n.physics===physics && !n.paused && n.time_left>0) {
            n.time_left-=dt;
            if (n.time_left<=1e-9) {
                n.time_left=n.one_shot?0:Math.max(1e-8,n.time_left+n.wait_time);
                emit(n,"timeout",[]);
            }
        }
        clip=n.$clip;
        if (clip && !!n.physics===physics) {
            n.$time+=dt*n.speed_scale;
            t=clip.loop?n.$time%clip.length:Math.min(n.$time,clip.length);
            for (i=0;i<clip.tracks.length;i++) {
                track=clip.tracks[i];
                target=n.animation_root===".." && track[0]==="."?n.$parent:
                    n.get_node(n.animation_root).get_node(track[0]);
                target[track[2]==="modulate"?"$alpha":track[2]]=interpolate(track,clip,t);
                if (world && world.animated) world.animated(target,track[2]);
            }
            if (!clip.loop && t>=clip.length) { n.$clip=null; emit(n,"animation_finished",[n.$clipName]); }
        }
    }
    function processNodes(dt,physics) {
        if (tree.paused || (physics && !physicsUsed)) return;
        if (!ticks) {
            ticks=[[],[]];
            Object.keys(globals).forEach(function (name) { collect(globals[name]); });
            if (tree.current_scene) collect(tree.current_scene);
        }
        var list=ticks[physics?1:0];
        for (var i=0;i<list.length;i++) {
            var n=list[i];
            if (n.$inside && (!next || n.$scene!==tree.current_scene)) tick(n,dt,physics);
        }
    }
    function pointAt(n) {
        if (hover===n) return;
        var old=hover;
        hover=n;
        if (data.buttonTextures) {
            if (old && old.type==="TextureButton") invalidate(old);
            if (n && n.type==="TextureButton") invalidate(n);
        }
    }
    function press(n) {
        if (n.disabled) return;
        if (n.toggle_mode) n.button_pressed=!n.button_pressed;
        emit(n,"pressed",[]);
    }
    function hit(p) {
        var i,b;
        var list=rows?(rows[Math.floor(p[1]/64)] || []):buttons;
        for (i=list.length-1;i>=0;i--) {
            b=list[i];
            var pad=b[0].type==="HSlider"?10:0;
            if (gdInside(b[1],b[2]-pad,b[0].size[0],b[0].size[1]+2*pad,p)) return b;
        }
        return null;
    }
    function indexButtons() {
        if (!reindex && buttons.length===buttonCount) return;
        reindex=false;
        buttons.length=buttonCount;
        rows=null;
        if (buttons.length<32) return;
        rows=Object.create(null);
        for (var i=0;i<buttons.length;i++) {
            var b=buttons[i],pad=b[0].type==="HSlider"?10:0;
            var lo=Math.floor((b[2]-pad)/64),hi=Math.floor((b[2]+b[0].size[1]+pad)/64);
            if (!(lo>=-1048576 && hi<=1048576) || hi-lo>128) { rows=null; return; }
            for (var j=lo;j<=hi;j++) (rows[j] || (rows[j]=[])).push(b);
        }
    }
    function visit(n,x,y,draw,angle) {
        if (!n || n.visible===false || n.$alpha===0) return;
        var pos=n.spatial?null:n.position;
        if (pos) {
            if (angle && (pos[0] || pos[1])) {
                var c=Math.cos(angle),s=Math.sin(angle);
                x+=c*pos[0]-s*pos[1]; y+=s*pos[0]+c*pos[1];
            } else { x+=pos[0]; y+=pos[1]; }
        }
        angle=(angle||0)+(n.spatial?0:n.rotation||0);
        if (n.$button) {
            if (!data.retained) buttons.push([n,x,y]);
            else {
                // A faixa depende só do alcance vertical. O alvo de toque, ao
                // contrário, deve apontar para a instância nova imediatamente.
                var b=buttons[buttonCount],height=n.size[1],slider=n.type==="HSlider";
                if (!b || b[2]!==y || b[3]!==height || b[4]!==slider) {
                    buttons[buttonCount]=[n,x,y,height,slider];
                    reindex=true;
                } else { b[0]=n; b[1]=x; }
                buttonCount++;
            }
        }
        if (draw && n.$drawable) draw(n,x,y,angle);
        for (var i=0;i<n.children.length;i++) if (n.children[i].$paint) visit(n.children[i],x,y,draw,angle);
    }
    Object.keys(data.globals).forEach(function (name) {
        var n=make({name:name,script:data.globals[name]});
        globals[name]=n;
        ready(n);
    });
    change();
    tree.step=function (dt,p,draw,bus,buttonsHeld) {
        var node, value, end;
        if (data.physics2d) dt=Math.min(dt,fixed.steps/fixed.ticks);
        if (gdInput) gdInput.begin(p,bus,buttonsHeld);
        if (p && !down) {
            held=0;
            focus=hit(p);
            if (focus && data.retained) focus=focus.slice();
            node=focus && focus[0];
            pointAt(node);
            if (node && node.disabled) focus=null;
            if (focus && node.type!=="HSlider") {
                node.$pressing=true;
                if (data.buttonTextures) invalidate(node);
                emit(node,"button_down",[]);
                if (focus && node.action_mode===0) press(node);
            }
        }
        if (focus && p) {
            node=focus[0];
            held+=dt;
            if (node.type!=="HSlider") {
                var inside=gdInside(focus[1],focus[2],node.size[0],node.size[1],p);
                pointAt(inside?node:null);
                if (node.$pressing!==inside && !node.disabled) {
                    node.$pressing=inside;
                    if (data.buttonTextures) invalidate(node);
                }
            } else {
                value=Math.min(1,Math.max(0,(p[0]-focus[1])/node.size[0]));
                value=node.min_value+value*(node.max_value-node.min_value);
                node.value=value;
            }
        }
        if (!p && down && focus) {
            end=hit(down);
            node=focus[0];
            if (end && end[0]===node && !node.disabled && (node.$pressing || node.type==="HSlider")) {
                // Esperar a soltura para distinguir clique curto de botão direito.
                emit(node,"gui_input",[{type:"InputEventMouseButton",pressed:true,button_index:held>=0.45?2:1}]);
                if (node.action_mode===1) press(node);
            }
            if (node.type!=="HSlider" && !node.disabled && node.$inside) {
                node.$pressing=false;
                if (data.buttonTextures) invalidate(node);
                emit(node,"button_up",[]);
            }
            focus=null;
        }
        down=p;
        processDelta=dt;
        physicsDelta=fixed?1/fixed.ticks:dt;
        var count=1;
        if (fixed) {
            carry+=dt;
            count=Math.floor(carry*fixed.ticks+1e-7);
            carry-=count*physicsDelta;
            count=Math.min(fixed.steps,count);
        }
        for (var step=0;step<count;step++) {
            if (gdInput) gdInput.physicsStep=step;
            var idle=!physicsUsed && !timers.length && !tree.physics_frame.listeners.length &&
                !deferred.length && !pendingFree.length;
            var changed=world && !tree.paused && world.step(step+1===count || idle);
            // Sem callbacks, timers ou contatos novos, nada altera os corpos
            // antes da próxima chamada de _process.
            if (idle && !changed) break;
            if (tree.physics_frame.listeners.length) tree.physics_frame.emit();
            processNodes(physicsDelta,true);
            if (deferred.length || pendingFree.length) flush();
            if (timers.length) updateTimers(physicsDelta,true);
        }
        if (gdInput) gdInput.physicsStep=null;
        tree.process_frame.emit();
        processNodes(dt,false);
        flush();
        if (next) change();
        updateTimers(dt,false);
        if (pendingGrids.length) flushGrids();
        var offset=[0,0];
        var cached=data.retained && draw && draw.repaint;
        if (!(data.$packet && data.canvas_packet) &&
                (!cached || layout || draw!==lastDraw || !draw.repaint(changes))) {
            if (data.retained) buttonCount=0;
            else buttons=[];
            if (cached) draw.reset(forcePaint || draw!==lastDraw || changes.length>0);
            if (camera && camera.enabled) {
                offset=sub(camera.center?gdMul(data.size,0.5):[0,0],gdAdd(camera.global_position,camera.camera_offset));
            }
            visit(tree.current_scene,offset[0],offset[1],draw);
            if (data.retained) indexButtons();
        }
        if (data.retained) {
            lastDraw=cached?draw:null;
            layout=forcePaint=!cached;
            for (var j=0;j<changes.length;j++) changes[j].$dirty=false;
            changes.length=0;
        }
        if (gdInput) gdInput.end(count);
        return !quit;
    };
    buttons=[];
    visit(tree.current_scene,0,0);
    tree.globals=globals;
    if (world && world.render) tree.render3D=world.render;
    return tree;
};

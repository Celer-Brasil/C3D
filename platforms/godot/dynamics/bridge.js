// Called by Duktape and by the host preview. Keep IDs local to this world.
module.exports=function (call,settings) {
    "use strict";
    var slots=[],free=[],nextRid=1,byRid={};
    function send(op,arg) {
        if (!call(op,arg|0)) throw Error("Falha na física nativa, operação "+(op&255));
    }
    function put(i,x) {
        if (!(x>=-32768 && x<32768)) throw Error("Física fora de Q16.16: "+x);
        send(32+i,Math.min(2147483647,Math.round(x*65536)));
    }
    // A single Q16.16 rounding can change which four witnesses survive
    // clipping in a stack. Keep extra fractional bits for small
    // GodotPhysics coefficients without extra bridge calls.
    function coefficient(i,x,spatial) {
        if((spatial ? (!settings || settings.jolt) : i<10) || !(x>=-128 && x<128)) return put(i,x);
        var small=x>=-8 && x<8;
        send((small?512:256)+32+i,Math.min(2147483647,Math.round(x*(small?268435456:16777216))));
    }
    function gravity(d) {
        var v=d.gravity || (d.dim===2?[0,9.8]:[0,-9.8,0]);
        for(var i=0;i<3;i++) coefficient(18+i,i<v.length?v[i]:0,d.dim===3);
    }
    function vec(i,v) {
        put(i,v[0]); put(i+1,v[1]); put(i+2,v.length>2?v[2]:0);
    }
    function pose(p,r) {
        vec(0,p);
        vec(3,typeof r==="number"?[0,0,r]:(r||[0,0,0]));
    }
    function read(op) { return (call(op,0)|0)/65536; }
    // The four Q16 components no longer have exactly unit length.
    function rotation(x,y,z,t) {
        var scale=2/(x*x+y*y+z*z+t*t||1);
        return [Math.asin(Math.min(1,Math.max(-1,scale*(t*x-y*z)))),
            Math.atan2(scale*(x*z+t*y),1-scale*(x*x+y*y)),
            Math.atan2(scale*(x*y+t*z),1-scale*(x*x+z*z))];
    }
    var revision=0;
    function bindView(n,d,data) {
        var i;
        if(d.dim===3) {
            for(i=0;i<d.meshes.length;i++) send(n.$base+106,d.meshes[i]);
        } else if(data.canvas_packet) {
            for(i=0;i<n.children.length;i++) {
                var c=n.children[i];
                if(c.type!=="ColorRect" || !(c.color>=0)) continue;
                put(0,c.position[0]); put(1,c.position[1]);
                send(34,Math.round(c.size[0]*data.scale)|(Math.round(c.size[1]*data.scale)<<16));
                send(n.$base+107,c.color|0x80000000);
            }
        }
        if(d.kind!==1) return;
        // A script can inspect a pose between fixed ticks even when no
        // canvas or mesh queried it. Cache only for that simulation tick.
        function lazy(name,get) {
            var seen=revision, value=n[name];
            Object.defineProperty(n,name,{configurable:true,enumerable:true,get:function() {
                if(seen!==revision) { value=get(); seen=revision; }
                return value;
            }});
        }
        var base=n.$base;
        function v(i) {return [read(base+i),read(base+i+1),read(base+i+2)];}
        if(d.dim===3) {
            lazy("position",function(){return v(16);});
            lazy("rotation",function(){
                return rotation(read(base+19),read(base+20),read(base+21),read(base+30));
            });
            lazy("linear_velocity",function(){return v(22);});
            lazy("angular_velocity",function(){return v(25);});
        } else {
            var origin=n.$origin,cos=Math.cos(origin[1]),sin=Math.sin(origin[1]);
            lazy("position",function(){
                var x=100*read(base+16)-origin[0][0],y=100*read(base+17)-origin[0][1];
                return [x*cos+y*sin,y*cos-x*sin];
            });
            lazy("rotation",function(){return read(base+21)-origin[1];});
            lazy("linear_velocity",function(){return [100*read(base+22),100*read(base+23)];});
            lazy("angular_velocity",function(){return read(base+27);});
        }
        lazy("sleeping",function(){return !call(base+28,0);});
    }
    function initViews(data) {
        send(32,Math.floor((1024-data.size[0]*data.scale)/2));
        send(33,Math.floor((600-data.size[1]*data.scale)/2));
        put(2,data.scale);
        send(108,0);
    }
    function add(d) {
        var index=free.length?free.pop():slots.length, base=index*256;
        if (d.dim!==2 && d.dim!==3) throw Error("Dimensão inválida");
        pose(d.p,d.r);
        send(38,d.kind); put(7,d.mass===undefined?1:d.mass);
        send(40,d.layer); send(41,d.mask);
        put(10,d.gravity_scale===undefined?1:d.gravity_scale);
        coefficient(11,d.linear_damp||0,d.dim===3); coefficient(12,d.angular_damp||0,d.dim===3);
        send(45,d.ccd); send(46,d.lock_rotation); send(47,d.can_sleep!==false);
        coefficient(16,d.friction===undefined?1:d.friction,d.dim===3); put(17,d.bounce||0);
        gravity(d);
        d.flags=materialFlags(d.node && d.node.physics_material_override);
        send(63,d.flags|(settings && d.dim===3?(settings.jolt?8:4):0));send(base+3,d.dim);
        slots[index]=d;
        d.rid=nextRid++; byRid[d.rid]=d;
        if(d.node) d.node.$rid=d.rid;
        send(base+2,0);
        attach(base,d);
        if(d.node && d.node.constant_linear_velocity && !d.kind) surface(base,d,d.node);
        if (d.velocity || d.spin) action(base,5,d.velocity,d.spin);
        return base;
    }
    function attach(base,d) {
        for (var i=0;i<d.shapes.length;i++) {
            var s=d.shapes[i];
            pose(s.p,s.r);
            vec(21,s.half);
            if(d.dim===2) {
                send(92,s.one_way);
                if(s.one_way && s.direction) put(58,(s.r||0)+Math.atan2(-s.direction[0],s.direction[1]));
                else if(s.one_way) put(58,s.r||0);
            }
            send(93,s.index===undefined?i:s.index);
            if(s.stream!==undefined) {
                var coords=data.shape_streams[s.stream];
                send(base+103,coords.length/3);
                for(var a=0;a<coords.length;a+=3) {
                    send(57,coords[a]);send(58,coords[a+1]);send(59,coords[a+2]);send(base+104,0);
                    if(data.$yield && (a%768===765)) data.$yield();
                }
            }
            if(s.kind===5 && d.dim===3) put(59,s.margin||0);
            if(s.kind===6 && d.dim===3) send(92,s.heightmap?2:+(s.backface_collision!==false));
            if(s.vertices) {
                send(base+103,s.vertices.length);
                for(var k=0;k<s.vertices.length;k++) {
                    vec(25,s.vertices[k]);send(base+104,0);
                }
            }
            if(s.plane) { vec(25,s.plane); put(28,s.plane[3]); }
            if(s.points) {
                send(56,s.points.length);
                for(var j=0;j<s.points.length;j++) {
                    put(25+j*2,s.points[j][0]); put(26+j*2,s.points[j][1]);
                }
            }
            send(base+4,s.kind);
        }
    }
    function reshape(n,shapes) {
        var base=n.$base,d=slots[base>>8];
        d.shapes=shapes;
        coefficient(16,d.friction===undefined?1:d.friction,d.dim===3); put(17,d.bounce||0);
        send(base+144,shapes.length);
        attach(base,d);
        if(d.surface) { d.surface=null; surface(base,d,n); }
        if(n.mass!==undefined) mass(n,true);
    }
    function action(base,op,p,r) {
        // Linear and angular commands consume disjoint registers.
        if(op===7 || op===8) {
            put(0,p[0]); put(1,p[1]);
            if(slots[base>>8].dim===3) put(2,p[2]);
        } else if(op===12 || op===13) {
            if(slots[base>>8].dim===3) vec(3,r);
            else put(5,r);
        } else pose(p||[0,0,0],r);
        send(base+op,0);
    }
    function joint(a,b,d) {
        if(d.key) {
            for(var k=0;k<d.extra.length;k++) put(k,d.extra[k]);
            send(78,d.priority||1);
            put(47,d.jolt?1+d.jolt.projection:0);
            send(182,d.key);
        }
        pose(d.p,d.r);
        send(38,d.limit); put(7,d.low||0); put(8,d.high||0);
        send(41,d.motor); put(10,d.speed||0); put(11,d.impulse||0);
        send(44,d.collide); put(13,d.angular_low||0); put(14,d.angular_high||0);
        if (d.limit_bias!==undefined) {
            put(15,d.limit_bias);put(16,d.softness);put(17,d.relaxation);
        }
        if (d.axes) for(var i=0;i<d.axes.length;i++) put(16+i,d.axes[i]);
        send(95,b>>8);
        send(a+11,d.kind);
    }
    function ray(dim,from,to,mask,exclude,flags) {
        vec(0,from);vec(3,to);send(38,mask);send(39,exclude===undefined?-1:exclude>>8);send(40,flags|8);
        send(50,0);var id=call(10,dim)-1;
        if (id<0) return null;
        var p=[],n=[];
        for (var i=0;i<dim;i++) {
            p.push((call(14,i)|0)/65536); n.push((call(14,i+3)|0)/65536);
        }
        return {body:slots[id],point:p,normal:n};
    }
    function objectId(d) {
        var n=d.node;
        return n && n.$objectId!==undefined?n.$objectId:n && n.$serverShapes?0:d.rid;
    }
    function query(dim,p,to,r,shape,options,limit,motionOnly,index,jolt) {
        var unit=dim===2?100:1, result=[],i,j;
        function scaled(v) {return [v[0]/unit,v[1]/unit,(v[2]||0)/unit];}
        if(shape.kind===5 || (dim===2 && shape.kind===6)) {
            var vertices=shape.vertices;
            if(!vertices || !vertices.length) return [];
            if(shape.kind===6 && vertices.length%2) throw Error("Segmento incompleto");
            if(vertices.length<(dim===2?2:4) || vertices.length>(dim===2 && shape.kind===5?255:4096))
                throw Error("Vértices da consulta fora do limite");
            send((dim<<8)+191,vertices.length);
            for(i=0;i<vertices.length;i++) {
                vec(20,scaled(vertices[i]));
                send((dim<<8)+192,0);
            }
        }
        vec(0,scaled(p)); vec(3,scaled(to));
        send(38,options.collision_mask===undefined?-1:options.collision_mask);
        send(39,options.$body?options.$body.$base>>8:-1);
        send(40,(options.collide_with_bodies===false?0:1)|(options.collide_with_areas?2:0)|
            (options.hit_from_inside?4:0)|(options.hit_back_faces===false?0:8)|(motionOnly?16:0)|(jolt?32:0));
        send(41,shape.kind); vec(10,shape.half||[0,0]);
        vec(13,typeof r==="number"?[0,0,r]:r||[0,0,0]);
        put(16,(options.margin||0)/unit);send(49,limit);
        var skip=options.exclude||options.$exceptions||[];
        for(i=0;i<skip.length;i++) {
            var d=byRid[skip[i]];
            if(d && d.node) send(d.node.$base+125,0);
        }
        if(options.exclude_parent && options.$parent && options.$parent.$base!==undefined)
            send(options.$parent.$base+125,0);
        if(dim===2 && shape.kind===0 && (api.filterCanvas || options.canvas_instance_id)) {
            for(i=0;i<slots.length;i++) {
                var slot=slots[i];
                if(slot && slot.dim===2 && slot.node && (slot.node.$canvasId||0)!==(options.canvas_instance_id||0))
                    send((i<<8)+125,0);
            }
        }
        send(50,options.$body?options.$body.$spaceIndex:index);
        var count=call(126,dim);
        for(i=0;i<count;i++) {
            var b=slots[call(127,i)-1],pos=[],normal=[];
            for(j=0;j<dim;j++) {
                pos.push(unit*(call(14,j)|0)/65536); normal.push((call(14,j+3)|0)/65536);
            }
            result.push({collider:b.node && b.node.$serverShapes?null:b.node,rid:b.rid,collider_id:objectId(b),
                shape:call(128,0),face_index:call(129,0)|0,point:pos,position:pos,normal:normal,
                separation:shape.kind>0?unit*read(145):0,fraction:(call(14,6)|0)/65536});
        }
        return result;
    }
    function mass(n,force) {
        var spatial=n.spatial, base=n.$base, dim=spatial?3:2;
        var center=n.center_of_mass||[],inertia=n.inertia||(spatial?[0,0,0]:0);
        var flags=(n.center_of_mass_mode?1:0)|(n.lock_rotation?2:0)|(n.continuous_cd?4:0);
        if(spatial) {
            flags|=(n.axis_lock_linear_x?8:0)|(n.axis_lock_linear_y?16:0)|(n.axis_lock_linear_z?32:0)|
                (n.axis_lock_angular_x?64:0)|(n.axis_lock_angular_y?128:0)|(n.axis_lock_angular_z?256:0);
        }
        var prev=n.$massProps;
        var ix=spatial?inertia[0]:inertia,iy=spatial?inertia[1]:0,iz=spatial?inertia[2]:0;
        if(!force && prev && prev[0]===flags && prev[1]===(center[0]||0) &&
            prev[2]===(center[1]||0) && prev[3]===(center[2]||0) &&
            prev[4]===ix && prev[5]===iy && prev[6]===iz) return;
        var values=[flags,center[0]||0,center[1]||0,center[2]||0,ix,iy,iz];
        n.$massProps=values;
        if(!prev && !force && !(flags&~6) && !values[4] && !values[5] && !values[6]) return;
        for(var k=1;k<=6;k++) put(k-1,values[k]/(spatial?1:(k<4?100:10000)));
        send(base+133,flags);
    }
    function materialFlags(m) {return m?(m.rough?1:0)|(m.absorbent?2:0):0;}
    function material(base,friction,bounce) {
        var d=slots[base>>8];
        coefficient(16,friction===undefined?1:friction,d.dim===3); put(17,bounce||0); send(base+141,d.flags);
    }
    function surface(base,d,n) {
        var v=n.constant_linear_velocity,a=n.constant_angular_velocity;
        var old=d.surface;
        if(!old && !v[0] && !v[1] && (d.dim===2?!a:!v[2] && !a[0] && !a[1] && !a[2])) return;
        if(old && v[0]===old[0] && v[1]===old[1] && (d.dim===2?a===old[2]:
            v[2]===old[2] && a[0]===old[3] && a[1]===old[4] && a[2]===old[5])) return;
        action(base,147,d.dim===2?[v[0]/100,v[1]/100]:v,a);
        d.surface=v.concat(a);
    }
    function configure(n) {
        var d=slots[n.$base>>8], base=n.$base;
        if(n.collision_layer!==undefined && (n.collision_layer!==d.layer || n.collision_mask!==d.mask)) {
            send(40,n.collision_layer);send(41,n.collision_mask);send(base+96,0);
            d.layer=n.collision_layer; d.mask=n.collision_mask;
        }
        if(n.constant_linear_velocity && !d.kind) surface(base,d,n);
        if(n.physics_material_override!==undefined) {
            var mat=n.physics_material_override,flags=materialFlags(mat);
            var friction=mat?mat.friction:1,bounce=mat?mat.bounce:0;
            if(d.flags!==flags || d.friction!==friction || d.bounce!==bounce) {
                d.flags=flags;d.friction=friction;d.bounce=bounce;
                material(base,friction,bounce);
            }
        }
        if(n.mass===undefined) return;
        var mode=n.$detached?0:n.freeze?(n.freeze_mode?2:0):1;
        var changed=n.mass!==d.mass || mode!==d.kind;
        if(changed) {
            put(7,n.mass);send(38,mode);send(base+101,0);
            d.mass=n.mass;d.kind=mode;
            if(n.spatial) n.body3.kind=d.kind;
            if(d.kind) {
                put(10,n.gravity_scale); gravity(d);send(base+97,0);
            }
        }
        mass(n,changed);
        if(n.gravity_scale!==d.gravity_scale || changed) {
            n.$field=null;
            put(10,n.gravity_scale); gravity(d);send(base+97,0);
            d.gravity_scale=n.gravity_scale;
        }
        if(n.can_sleep!==d.can_sleep) {
            send(base+99,n.can_sleep); d.can_sleep=n.can_sleep;
        }
        if(!!n.sleeping!==!!n.$asleep) {
            send(base+98,n.sleeping); n.$asleep=false;
        }
    }
    function field(n,gravity,linear,angular) {
        n.$effective=[gravity,linear,angular];
        var scale=n.custom_integrator?0:n.gravity_scale/(n.spatial?1:100);
        if(n.custom_integrator) linear=angular=0;
        var x=gravity[0]*scale,y=gravity[1]*scale,z=n.spatial?gravity[2]*scale:0;
        var last=n.$field;
        var changed=!last || last[0]!==x || last[1]!==y || last[2]!==z ||
            last[3]!==linear || last[4]!==angular;
        if(!changed && n.spatial) return;
        n.$field=[x,y,z,linear,angular];
        for(var i=0;i<5;i++) coefficient(i,n.$field[i],n.spatial);
        send(n.$base+105,changed);
    }
    function sweep(base,motion,ignore) {
        vec(0,motion);
        var id=call(base+15,ignore?(ignore.$base>>8)+1:0)-1;
        if(id<0) return null;
        function hit(i) { return (call(14,i)|0)/65536; }
        var pair=call(base+131,0);
        return {body:slots[id].node,local:pair&65535,remote:pair>>>16,point:[hit(0),hit(1),hit(2)],
            normal:[hit(3),hit(4),hit(5)],fraction:hit(6)};
    }
    function contact(base,i) {
        var other=slots[call(base+142,i)-1];
        if(!other) throw Error("Índice de contato inválido");
        var pair=call(base+131,0),dim=other.dim,unit=dim===2?100:1;
        function vector(k,scale) {
            var v=[];
            for(var j=0;j<dim;j++) v.push(scale*(call(base+143,3*k+j)|0)/65536);
            return v;
        }
        var raw=other.node && other.node.$serverShapes;
        return {collider:other.rid,collider_id:objectId(other),collider_object:raw?null:other.node,
            local_shape:pair&65535,collider_shape:pair>>>16,local_position:vector(0,unit),
            collider_position:vector(1,unit),local_normal:vector(2,1),impulse:vector(3,unit),
            local_velocity_at_position:vector(4,unit),collider_velocity_at_position:vector(5,unit)};
    }
    function contacts(base,details,previous) {
        var list=[],i=0,id,word,pair,local,remote,points,d,prev,same=!!previous;
        while ((word=call(base+(details?146:29),i)|0)!==0) {
            id=word&2047;
            d=slots[id-1];
            if(details) {
                if(word<0) {
                    pair=call(base+131,0);
                    local=pair&65535; remote=pair>>>16; points=call(base+132,0);
                } else {
                    local=(word>>>11)&255; remote=(word>>>19)&255; points=word>>>27;
                }
                prev=previous && previous[i];
                if(prev && prev.rid===d.rid && prev.local===local && prev.remote===remote && prev.points===points) {
                    details.push(prev);
                } else {
                    same=false;
                    details.push({node:d.node,rid:d.rid,local:local,remote:remote,points:points});
                }
            }
            if(list.indexOf(d)<0) list.push(d);
            i++;
        }
        // The caller may reuse the previous overlaps and contact count only
        // for unfiltered bodies, with an unchanged reporting limit.
        return same && i===previous.length ? null : list;
    }
    send(0,0);
    // The project configures contacts as well as joints. Set it once per
    // world, before the first body, leaving later space overrides intact.
    if(settings) {
        send((2<<8)+187,settings.solver_iterations||16);
        send((3<<8)+187,settings.solver_iterations3||(settings.jolt?10:16));
        if(settings.jolt && settings.jolt.steps!==undefined && settings.jolt.bias!==undefined &&
           (settings.jolt.steps!==2 || Math.abs(settings.jolt.bias-0.2)>1e-8)) {
            send(512+32,Math.round(settings.jolt.bias*268435456));
            send(248,settings.jolt.steps);
        }
    }
    function wheel(base,op,index,params) {
        for(var i=0;i<params.length;i++) put(i,params[i]);
        send(base+op,index);
    }
    function clearJoint(dim,key){send((dim<<8)+183,key);}
    var api={assign:function(base,index){send(base+185,index);},
        each:function(dim,fn){for(var i=0;i<slots.length;i++) if(slots[i] && slots[i].dim===dim) fn(slots[i].node);},
        clearJoint:clearJoint,wheel:wheel,node:function(i){return slots[i]?slots[i].node:null;},add:add, reshape:reshape, material:material, mass:mass, query:query, contact:contact, lookup:function(rid){return byRid[rid];}, bindView:bindView, initViews:initViews, field:field, sweep:sweep, configure:configure, action:action, joint:joint, read:read, rotation:rotation, ray:ray, contacts:contacts,
        remove:function (base) { send(base+9,0);if(slots[base>>8].node) slots[base>>8].node.$rid=0;delete byRid[slots[base>>8].rid];slots[base>>8]=null;free.push(base>>8); },
        step:function (ticks) { send(1,ticks); revision++; },
        peak:function () { return call(255,0); },
        close:function () { send(0,0); slots=[];free=[];byRid={}; }};
    return api;
};

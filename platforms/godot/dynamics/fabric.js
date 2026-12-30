// Deformation is computed in C++. Transfer positions to the rasterizer once
// per presented frame, independently of the number of physics ticks.
function installFabric(proto,w,space,fields) {
    var bodies=[],call=data.$native,nextSlot=64,server=null;
    function send(key,v) {
        if(!call(key,v|0)) throw Error("Falha no corpo deformável, operação "+(key&255));
    }
    function put(i,v) {
        if(!(v>=-32768 && v<32768)) throw Error("SoftBody3D fora de Q16.16");
        send(i+32,Math.round(v*65536));
    }
    function vec(i,p) {for(var j=0;j<3;j++) put(i+j,p[j]);}
    function point(n,i) {
        if(i<0 || i>=n.point_count || i!==(i|0)) throw Error("Ponto fora da malha");
        return n.$fabric;
    }
    function add(n) {
        if(!n.soft) return;
        var base=n.$fabric=n.mesh_slot<<8,pts=n.soft.vertices,tris=n.soft.triangles;
        n.$rid=-(100+n.mesh_slot);
        n.$startRotation=(n.rotation||[0,0,0]).slice();
        n.rotation=n.$startRotation.slice();
        n.mesh={get_rid:function(){return -3000001-4*n.mesh_slot;}};
        n.get_mesh=function(){return n.mesh;};
        n.$pinned={};n.$attachments={};n.$ignore=[];n.$pivot=n.position.slice();
        n.$gravity=n.soft.gravity;
        bodies.push(n);
        populate(n,pts,tris);
    }
    function populate(n,pts,tris) {
        var base=n.$fabric;
        send(base+170,pts.length);
        for(var i=0;i<pts.length;i++) {
            vec(0,pts[i]);
            n.$pinned[i]=n.pins.indexOf(i)>=0;
            send(35,n.$pinned[i]);
            send(base+171,i);
        }
        var edges={};
        function link(a,b) {
            var id=Math.min(a,b)*2048+Math.max(a,b);
            if(a===b || edges[id]) return;
            edges[id]=true;
            send(32,b);send(base+173,a);
        }
        for(i=0;i<tris.length;i+=3) {
            var a=tris[i],b=tris[i+1],c=tris[i+2];
            send(32,b);send(33,c);send(base+172,a);
            link(a,b);link(b,c);link(c,a);
        }
    }
    function remove(n) {
        var i=bodies.indexOf(n);
        if(i<0) return;
        bodies.splice(i,1);
        send(n.$fabric+181,0);
        n.$rid=0;
    }
    proto.get_point_count=function(){return this.point_count;};
    proto.get_physics_rid=function(){return this.$rid;};
    proto.get_point_transform=function(i) {
        var base=point(this,i);
        return [(call(base+178,i)|0)/65536,(call(base+179,i)|0)/65536,(call(base+180,i)|0)/65536];
    };
    proto.is_point_pinned=function(i){point(this,i);return !!this.$pinned[i];};
    proto.set_point_pinned=function(i,on,path) {
        var base=point(this,i);
        send(32,on);send(33,0);send(base+174,i);
        this.$pinned[i]=on;
        delete this.$attachments[i];
        if(on && path) {
            var target=this.get_node(path);
            this.$attachments[i]={node:target,offset:sub(this.get_point_transform(i),target.global_position)};
        }
    };
    ["apply_force","apply_impulse","apply_central_force","apply_central_impulse"].forEach(function(key){
        var rigid=proto[key];
        proto[key]=function(i,v) {
            if(!this.soft) return rigid.apply(this,arguments);
            if(key.indexOf("central")>=0) {v=i;i=-1;} else point(this,i);
            vec(0,v);put(3,this.total_mass);
            send(this.$fabric+(key.indexOf("impulse")>=0?177:176),i);
        };
    });
    ["add_collision_exception_with","remove_collision_exception_with"].forEach(function(key){
        var rigid=proto[key];
        proto[key]=function(other) {
            if(!this.soft) return rigid.call(this,other);
            var i=this.$ignore.indexOf(other);
            if(key.indexOf("add")===0) {if(i<0) this.$ignore.push(other);}
            else if(i>=0) this.$ignore.splice(i,1);
        };
    });
    ("linear_stiffness simulation_precision damping_coefficient drag_coefficient pressure_coefficient "+
     "shrinking_factor total_mass parent_collision_ignore disable_mode").split(" ").forEach(function(key){
        proto["set_"+key]=function(v){this[key]=v;};
        proto["get_"+key]=function(){return this[key];};
    });
    function wind(n,index) {
        for(var j=0;j<fields.length;j++) {
            var field=fields[j];
            if(!field.spatial || !field.wind_force_magnitude || !(field.collision_mask & n.collision_layer) ||
                (field.$spaceIndex||0)!==index) continue;
            var source=field.wind_source_path?field.get_node_or_null(field.wind_source_path):field;
            if(!source) continue;
            var direction=field.wind_direction||space.rotate([0,0,-1],source.rotation);
            var origin=field.wind_source||source.position;
            var q={collision_mask:field.collision_layer,collide_with_bodies:false,collide_with_areas:true};
            for(var k=0;k<n.point_count;k++) {
                if(n.$pinned[k]) continue;
                var p=n.get_point_transform(k);
                var hits=w.query(3,p,p,0,{kind:0},q,64,false,index);
                for(var h=0;h<hits.length;h++) if(hits[h].rid===field.$rid) {
                    var v=sub(p,origin),d=Math.sqrt(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]);
                    var force=field.wind_force_magnitude/Math.pow(Math.max(1,d),field.wind_attenuation_factor);
                    n.apply_force(k,gdMul(direction,force/n.point_count));
                    break;
                }
            }
        }
    }
    function step() {
        for(var i=0;i<bodies.length;i++) {
            var n=bodies[i],id=n.$fabric;
            var spaceId=n.$space===undefined?-3:n.$space;
            if(!spaceId || n.$sleep || (server && !server.$active(spaceId))) continue;
            var index=server?server.$index(spaceId):0;
            if(fields.length) wind(n,index);
            send(43,index);
            for(var k in n.$attachments) {
                var pin=n.$attachments[k];
                if(!pin.node.$inside) continue;
                send(32,1);send(33,1);vec(2,gdAdd(pin.node.global_position,pin.offset));send(id+174,+k);
            }
            vec(0,n.$gravity);
            put(3,n.total_mass);put(4,n.damping_coefficient);put(5,n.drag_coefficient);
            put(6,n.pressure_coefficient);put(7,n.linear_stiffness);put(8,n.shrinking_factor);
            send(41,n.collision_mask);send(42,data.physics2d.ticks);
            var parent=n.parent_collision_ignore?n.get_node_or_null(n.parent_collision_ignore):null;
            if(parent && parent.$base!==undefined) send(parent.$base+125,0);
            for(var j=0;j<n.$ignore.length;j++) if(n.$ignore[j].$base!==undefined) send(n.$ignore[j].$base+125,0);
            send(id+175,n.simulation_precision);
        }
    }
    function render(set) {
        for(var i=0;i<bodies.length;i++) {
            var n=bodies[i],base=n.$fabric;
            if(n.$raw) continue;
            for(var j=0;j<n.point_count;j++) {
                var p=sub(n.get_point_transform(j),n.$pivot);
                var x=Math.round(-2048*p[2]),y=Math.round(-2048*p[0]),z=Math.round(2048*p[1]);
                if(Math.max(Math.abs(x),Math.abs(y),Math.abs(z))>32767) throw Error("SoftBody3D fora do alcance do pivô");
                set((j<<14)|base|74,(x&65535)|(y<<16));
                set((j<<14)|base|75,z);
            }
        }
    }
    function bindServer(api,defaultSpace) {
        server=api;
        var raw={},serial=0,slots=[];
        function zero(){return [0,0,0];}
        function meshSource(id) {
            for(var i=0;i<bodies.length;i++) {
                var src=bodies[i];
                if(!src.$raw && src.mesh.get_rid()===id) return src;
            }
            throw Error("RID de malha deformável inválido");
        }
        api.soft_body_create=function() {
            var id=-2000001-4*serial++,n=Object.create(proto);
            n.$rid=id;n.$raw=true;n.$space=0;n.position=zero();n.rotation=zero();
            n.$pinned={};n.$attachments={};n.$ignore=[];n.pins=[];n.point_count=0;
            n.collision_layer=1;n.collision_mask=1;n.total_mass=1;n.linear_stiffness=0.5;
            n.simulation_precision=5;n.damping_coefficient=0.01;n.drag_coefficient=0;
            n.pressure_coefficient=0;n.shrinking_factor=0;n.$gravity=data.gravity3||[0,-9.8,0];
            n.soft={};n.$canSleep=true;raw[id]=n;
            return id;
        };
        function unload(n) {
            if(!n.point_count) return;
            send(n.$fabric+181,0);
            bodies.splice(bodies.indexOf(n),1);slots.push(n.$fabric>>8);n.point_count=0;
            n.$pinned={};n.$attachments={};
        }
        api.$freeSoft=function(id) {
            if(!raw[id]) return false;
            unload(raw[id]);delete raw[id];return true;
        };
        api.$dropSoftSpace=function(id) {
            for(var k in raw) if(raw[k].$space===id) raw[k].$space=0;
            for(var i=0;i<bodies.length;i++) if(bodies[i].$space===id) bodies[i].$space=0;
        };
        api.soft_body_set_space=function(id,target){
            if(target) api.space_get_direct_state(target);
            cloth(id).$space=target;
        };
        api.soft_body_set_mesh=function(id,mesh){
            var n=cloth(id);
            if(!n.$raw) throw Error("A troca de malha requer um corpo criado pelo servidor");
            var src=mesh?meshSource(mesh):null;
            unload(n);
            if(!src) return;
            var slot=slots.length?slots.pop():nextSlot++;
            if(slot>=1024) throw Error("Limite de corpos deformáveis");
            n.$fabric=slot<<8;
            var pts=src.soft.vertices.map(function(p) {
                var v=inverse(sub(p,src.$pivot),src.$startRotation);
                return gdAdd(n.position,space.rotate(v,n.rotation));
            });
            n.point_count=pts.length;
            populate(n,pts,src.soft.triangles);
            bodies.push(n);
        };
        function inverse(v,r) {
            return [[1,0,0],[0,1,0],[0,0,1]].map(function(a) {
                var b=space.rotate(a,r);
                return b[0]*v[0]+b[1]*v[1]+b[2]*v[2];
            });
        }
        api.soft_body_set_transform=function(id,t) {
            var n=cloth(id),r=t.rotation||zero();
            for(var i=0;i<n.point_count;i++) {
                var v=inverse(sub(n.get_point_transform(i),n.position),n.rotation);
                api.soft_body_move_point(id,i,gdAdd(t.origin,space.rotate(v,r)));
            }
            n.position=t.origin.slice();n.rotation=r.slice();
        };
        api.soft_body_set_state=function(id,k,v) {
            var n=cloth(id);
            if(k===0) api.soft_body_set_transform(id,v);
            else if(k===1 || k===2) {
                vec(0,v);vec(3,n.position);send(n.$fabric+188,k);
                n[k===1?"$linear":"$angular"]=v.slice();
            } else if(k===3) n.$sleep=!!v;
            else if(k===4) n.$canSleep=!!v;
            else throw Error("Estado de corpo deformável inválido");
        };
        api.soft_body_get_state=function(id,k) {
            var n=cloth(id);
            if(k===0) return {origin:n.position.slice(),rotation:n.rotation.slice()};
            if(k===1 && n.point_count) return [0,1,2].map(function(axis){return (call(n.$fabric+189,axis)|0)/65536;});
            if(k===1 || k===2) return ((k===1?n.$linear:n.$angular)||zero()).slice();
            if(k===3) return !!n.$sleep;
            if(k===4) return n.$canSleep!==false;
            throw Error("Estado de corpo deformável inválido");
        };
        api.soft_body_update_rendering_server=function(id,handler) {
            var n=cloth(id);
            if(!handler || !handler.set_vertex) throw Error("Adaptador de renderização ausente");
            for(var i=0;i<n.point_count;i++) handler.set_vertex(i,n.get_point_transform(i));
            if(handler.set_aabb) handler.set_aabb(api.soft_body_get_bounds(id));
        };
        function cloth(rid) {
            if(raw[rid]) return raw[rid];
            for(var i=0;i<bodies.length;i++) if(bodies[i].$rid===rid) return bodies[i];
            throw Error("RID de corpo deformável inválido");
        }
        ("collision_layer collision_mask simulation_precision total_mass linear_stiffness shrinking_factor "+
            "pressure_coefficient damping_coefficient drag_coefficient").split(" ").forEach(function(key) {
            api["soft_body_set_"+key]=function(rid,value){cloth(rid)[key]=value;};
            api["soft_body_get_"+key]=function(rid){return cloth(rid)[key];};
        });
        api.soft_body_get_space=function(rid){var n=cloth(rid);return n.$space===undefined?defaultSpace:n.$space;};
        api.soft_body_set_ray_pickable=function(rid,value){cloth(rid).ray_pickable=value;};
        api.soft_body_get_point_global_position=function(rid,i){return cloth(rid).get_point_transform(i);};
        api.soft_body_is_point_pinned=function(rid,i){return cloth(rid).is_point_pinned(i);};
        api.soft_body_pin_point=function(rid,i,on){cloth(rid).set_point_pinned(i,on);};
        api.soft_body_move_point=function(rid,i,p) {
            var n=cloth(rid),base=point(n,i);
            send(32,n.$pinned[i]);send(33,1);vec(2,p);send(base+174,i);
        };
        api.soft_body_remove_all_pinned_points=function(rid) {
            var n=cloth(rid);
            for(var i=0;i<n.point_count;i++) if(n.$pinned[i]) n.set_point_pinned(i,false);
        };
        ["force","impulse"].forEach(function(key) {
            api["soft_body_apply_point_"+key]=function(rid,i,v){cloth(rid)["apply_"+key](i,v);};
            api["soft_body_apply_central_"+key]=function(rid,v){cloth(rid)["apply_central_"+key](v);};
        });
        ["add","remove"].forEach(function(key) {
            api["soft_body_"+key+"_collision_exception"]=function(rid,other) {
                var d=w.lookup(other);
                if(!d || d.dim!==3) throw Error("RID 3D inválido");
                cloth(rid)[key+"_collision_exception_with"](d.node);
            };
        });
        api.soft_body_get_bounds=function(rid) {
            var n=cloth(rid),lo=n.get_point_transform(0),hi=lo.slice();
            for(var j=1;j<n.point_count;j++) {
                var p=n.get_point_transform(j);
                for(var k=0;k<3;k++) {
                    lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k]);
                }
            }
            return {position:lo,size:sub(hi,lo),end:hi};
        };
    }
    return {add:add,remove:remove,step:step,render:render,bindServer:bindServer};
}

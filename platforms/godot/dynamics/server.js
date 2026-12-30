// RIDs are stable for the lifetime of a registered node. A separate negative
// namespace identifies the two default spaces. Resolve at each call so a
// released RID can never accidentally address a reused native slot.
function physicsServer(dim,w,proto) {
    var api={},space=dim===2?proto.get_world_2d():proto.get_world_3d();
    function lookup(id,area) {
        var d=w.lookup(id);
        if(!d || d.dim!==dim || (d.kind===3)!==area) throw Error("RID físico inválido");
        return d.node;
    }
    function body(id){return lookup(id,false);}
    function field(id){return lookup(id,true);}
    function copy(v){return Array.isArray(v)?v.slice():v;}
    function property(key,keys) {
        if(!(key>=0 && key<keys.length && keys[key])) throw Error("Parâmetro físico inválido");
        return keys[key];
    }
    var states=["global_transform","linear_velocity","angular_velocity","sleeping","can_sleep"];
    var params=["bounce","friction","mass","inertia","center_of_mass","gravity_scale","linear_damp_mode",
        "angular_damp_mode","linear_damp","angular_damp"];
    var areas=["gravity_space_override","gravity","gravity_direction","gravity_point",
        "gravity_point_unit_distance","linear_damp_space_override","linear_damp",
        "angular_damp_space_override","angular_damp","priority"];
    if(dim===3) areas.push("wind_force_magnitude","wind_source","wind_direction","wind_attenuation_factor");
    function areaKey(n,k){return k===2 && n.gravity_point?"gravity_point_center":property(k,areas);}
    var spaces={},serial=0,enabled=true;
    var defaults=dim===2?[1,1.5,0.3,0.8,2,Math.PI/22.5,0.5,0.2,16]:
        [0.01,0.05,0.01,0.8,0.1,Math.PI/22.5,0.5,16];
    var iterations=defaults.length-1;
    defaults[iterations]=(dim===2?data.physics2d.solver_iterations:data.physics2d.solver_iterations3)||16;
    function createSpace(id,index,active) {
        spaces[id]={index:index,active:active,params:defaults.slice(),state:index?space.$direct(index):space.direct_space_state};
        return id;
    }
    createSpace(space.space,0,true);
    function find(id){
        if(!spaces[id]) throw Error("Espaço físico inválido");
        return spaces[id];
    }
    function spaceOf(n){return n.$space===undefined?space.space:n.$space;}
    function bindSpace(n) {
        var id=spaceOf(n),s=id && find(id);
        n.$spaceIndex=s?s.index:-1;
        n.$spaceState=s?s.state:null;
        n.$paused=!enabled || !s || !s.active;
        w.assign(n.$base,s && s.active?s.index:-1);
        if(world.joints) world.joints.moved(n);
    }
    function each(fn) {
        w.each(dim,function(n){if(n && !n.$fixed) fn(n);});
    }
    api.space_create=function(){
        if(serial>=32767) throw Error("Limite de espaços físicos");
        var index=++serial;
        return createSpace(-1000001-index*4-(dim===3?2:0),index,false);
    };
    api.set_active=function(v){
        enabled=!!v;
        data.$native((dim<<8)+184,+enabled);
        each(function(n){var id=spaceOf(n);n.$paused=!enabled || !id || !find(id).active;if(world.joints) world.joints.moved(n);});
    };
    api.space_set_active=function(id,v) {
        var s=find(id);
        if(s.active===!!v) return;
        s.active=!!v;
        each(function(n){if(spaceOf(n)===id) bindSpace(n);});
    };
    api.space_is_active=function(id){return find(id).active;};
    api.space_get_param=function(id,k){
        if(k<0 || k!==Math.floor(k) || k>iterations) throw Error("Parâmetro de espaço inválido");
        return find(id).params[k];
    };
    api.space_set_param=function(id,k,v){
        var s=find(id);
        if(k<0 || k!==Math.floor(k) || k>iterations || !isFinite(v)) throw Error("Parâmetro de espaço inválido");
        if(k===iterations && (v<1 || v>1024 || v!==Math.floor(v))) throw Error("Número de iterações inválido");
        s.params[k]=v;
        if(k===iterations) {
            data.$native((dim<<8)+187,v);
        }
    };
    api.get_process_info=function(k){return enabled?data.$native((dim<<8)+186,k):0;};
    api.space_get_direct_state=function(id){return find(id).state;};
    api.body_set_collision_priority=function(id,v){body(id).collision_priority=v;};
    api.body_get_collision_priority=function(id){var v=body(id).collision_priority;return v===undefined?1:v;};
    api.$bind=bindSpace;
    api.$active=function(id){return enabled && find(id).active;};
    api.$index=function(id){return find(id).index;};
    api.$freeSpace=function(id){
        if(!spaces[id]) return false;
        if(id===space.space) throw Error("Espaço da cena em uso");
        each(function(n){if(spaceOf(n)===id) api[(n.type.indexOf("Area")===0?"area":"body")+"_set_space"](n.$rid,0);});
        if(api.$dropSoftSpace) api.$dropSoftSpace(id);
        delete spaces[id];return true;
    };
    if(dim===3 && world.bindSoft) world.bindSoft(api,space.space);
    api.body_set_axis_velocity=function(id,v){body(id).set_axis_velocity(v);};
    api.body_set_continuous_collision_detection_mode=function(id,mode){body(id).continuous_cd=mode;};
    api.body_get_continuous_collision_detection_mode=function(id){return body(id).continuous_cd||0;};
    api.body_set_enable_continuous_collision_detection=function(id,on){body(id).continuous_cd=on;};
    api.body_is_continuous_collision_detection_enabled=function(id){return !!body(id).continuous_cd;};
    api.body_get_direct_state=function(id){return world.directState(body(id));};
    api.body_set_force_integration_callback=function(id,fn,user){
        var n=body(id);
        n.$integrate=fn;n.$integrationData=fn?user:null;
    };
    api.body_set_state_sync_callback=function(id,fn){body(id).$sync=fn;};
    api.area_set_monitor_callback=function(id,fn){field(id).$bodyMonitor=fn;};
    api.area_set_area_monitor_callback=function(id,fn){field(id).$areaMonitor=fn;};
    api.body_test_motion=function(id,q,out){return body(id).$testMotion(q,out);};
    api.body_get_state=function(id,k){return copy(body(id)[property(k,states)]);};
    api.body_set_state=function(id,k,v){body(id)[property(k,states)]=copy(v);};
    api.body_get_param=function(id,k){
        var n=body(id),d=w.lookup(id),key=property(k,params);
        // Before its first shape, a free 3D RID has zero inverse inertia.
        // Keep infinity at the API boundary, away from the fixed-point ABI.
        if(k===3 && dim===3 && n.$serverShapes && !n.$serverShapes.length && !n.freeze && !n.lock_rotation)
            return n.inertia.map(function(v){return v||Infinity;});
        return copy(k<2?d[key]:n[key]);
    };
    api.body_set_param=function(id,k,v){
        var n=body(id),d=w.lookup(id),key=property(k,params);
        if(k<2) {
            d[key]=v;
            if(n.physics_material_override!==undefined) {
                if(!n.physics_material_override) n.physics_material_override={friction:1,bounce:0};
                n.physics_material_override[key]=v;
            }
            w.material(n.$base,d.friction,d.bounce);
        } else {
            n[key]=copy(v);
            if(k===4) n.center_of_mass_mode=1;
        }
    };
    api.area_get_param=function(id,k){var n=field(id);return copy(n[areaKey(n,k)]);};
    api.area_set_param=function(id,k,v){
        var n=field(id);
        if(k===2 || k===3) {
            // The server stores one vector. Toggling point gravity only
            // changes its interpretation, not its components.
            var direction=k===2?v:n[areaKey(n,2)];
            n.gravity_direction=copy(direction);
            n.gravity_point_center=copy(direction);
        }
        if(k!==2) n[areaKey(n,k)]=copy(v);
    };
    ["body","area"].forEach(function(prefix){
        var node=prefix==="area"?field:body;
        api[prefix+"_get_space"]=function(id){return spaceOf(node(id));};
        api[prefix+"_set_space"]=function(id,target) {
            if(target) find(target);
            var n=node(id);
            n.$space=target;n.$detached=!target;
            bindSpace(n);
        };
        api[prefix+"_set_ray_pickable"]=function(id,v){node(id).ray_pickable=v;};
        api[prefix+"_attach_canvas_instance_id"]=function(id,v){node(id).$canvasId=v;w.filterCanvas=true;};
        api[prefix+"_get_canvas_instance_id"]=function(id){return node(id).$canvasId||0;};
        api[prefix+"_attach_object_instance_id"]=function(id,v){node(id).$objectId=v;};
        api[prefix+"_get_object_instance_id"]=function(id){
            var n=node(id);
            return n.$objectId===undefined?(n.$serverShapes?0:id):n.$objectId;
        };
        ["collision_mask","collision_layer"].forEach(function(key){
            api[prefix+"_get_"+key]=function(id){return node(id)[key];};
            api[prefix+"_set_"+key]=function(id,v){node(id)[key]=v;};
        });
    });
    ["apply_central_impulse","apply_impulse","apply_torque_impulse","apply_central_force",
        "apply_force","apply_torque","add_constant_force","add_constant_central_force","add_constant_torque"].forEach(function(key){
        api["body_"+key]=function(id,v,at){body(id)[key](v,at);};
    });
    ["constant_force","constant_torque","max_contacts_reported"].forEach(function(key){
        api["body_get_"+key]=function(id){return copy(body(id)[key]);};
        api["body_set_"+key]=function(id,v){body(id)[key]=copy(v);};
    });
    api.body_set_axis_lock=function(id,k,v){body(id).set_axis_lock(k,v);};
    api.body_is_axis_locked=function(id,k){return body(id).get_axis_lock(k);};
    api.body_add_collision_exception=function(id,other){body(id).add_collision_exception_with(body(other));};
    api.body_remove_collision_exception=function(id,other){body(id).remove_collision_exception_with(body(other));};
    api.body_set_omit_force_integration=function(id,on){body(id).custom_integrator=on;};
    api.body_is_omitting_force_integration=function(id){return body(id).custom_integrator;};
    api.body_reset_mass_properties=function(id){
        var n=body(id);
        n.center_of_mass_mode=0;
        n.inertia=dim===2?0:[0,0,0];
    };
    return api;
}

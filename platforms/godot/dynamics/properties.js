function physicsMaterial(m) {
    if(!m || m.get_friction) return m;
    ["friction","bounce","rough","absorbent"].forEach(function(k) {
        m[(k==="rough" || k==="absorbent"?"is_":"get_")+k]=function(){return m[k];};
        m["set_"+k]=function(v){m[k]=v;};
    });
    return m;
}
function installProperties(proto,w,space,transform) {
    function copy(v){return Array.isArray(v)?v.slice():v;}
    function access(key,getter,setter) {
        if(!proto[getter]) proto[getter]=function(){return copy(this[key]);};
        if(!proto[setter]) proto[setter]=function(v){this[key]=copy(v);};
    }
    ("gravity_scale mass linear_damp angular_damp linear_damp_mode angular_damp_mode center_of_mass "+
        "center_of_mass_mode inertia freeze_mode max_contacts_reported velocity floor_max_angle floor_snap_length "+
        "platform_wall_layers wall_min_slide_angle platform_floor_layers platform_on_leave up_direction max_slides safe_margin motion_mode "+
        "physics_material_override priority gravity gravity_direction gravity_point_center gravity_point_unit_distance "+
        "gravity_space_override linear_damp_space_override angular_damp_space_override collision_priority disable_mode "+
        "constant_linear_velocity constant_angular_velocity").split(" ").forEach(function(k){access(k,"get_"+k,"set_"+k);});
    access("gravity_point","is_gravity_a_point","set_gravity_is_point");
    ["gravity","linear_damp","angular_damp"].forEach(function(key) {
        var k=key+"_space_override";
        access(k,"get_"+k+"_mode","set_"+k+"_mode");
    });
    access("shape","get_shape","set_shape");
    access("enabled","is_enabled","set_enabled");
    access("exclude_parent","get_exclude_parent_body","set_exclude_parent_body");
    ["margin","max_results","target_position"].forEach(function(key) {
        access(key,"get_"+key,"set_"+key);
    });
    ["collide_with_bodies","collide_with_areas","hit_from_inside","hit_back_faces"].forEach(function(key) {
        access(key,"is_"+key+"_enabled","set_"+key);
    });
    proto.get_collision_result=function(){return (this.collision_result||[]).slice();};
    access("can_sleep","is_able_to_sleep","set_can_sleep");
    access("freeze","is_freeze_enabled","set_freeze_enabled");
    access("sleeping","is_sleeping","set_sleeping");
    access("lock_rotation","is_lock_rotation_enabled","set_lock_rotation_enabled");
    access("continuous_cd","get_continuous_collision_detection_mode","set_continuous_collision_detection_mode");
    access("continuous_cd","is_using_continuous_collision_detection","set_use_continuous_collision_detection");
    access("continuous_cd","is_continuous_collision_detection_enabled","set_use_continuous_collision_detection");
    access("custom_integrator","is_using_custom_integrator","set_use_custom_integrator");
    access("contact_monitor","is_contact_monitor_enabled","set_contact_monitor");
    ["floor_constant_speed","floor_block_on_wall","slide_on_ceiling"].forEach(function(key) {
        access(key,"is_"+key+"_enabled","set_"+key+"_enabled");
    });
    access("floor_stop_on_slope","is_floor_stop_on_slope_enabled","set_floor_stop_on_slope_enabled");
    ["monitoring","monitorable","ray_pickable","pickable"].forEach(function(k){access(k,"is_"+k,"set_"+k);});
    proto.set_axis_velocity=function(axis) {
        var dir=unit(axis),v=this.linear_velocity;
        var along=dir[0]*v[0]+dir[1]*v[1]+(dir[2]||0)*(v[2]||0);
        this.linear_velocity=gdAdd(sub(v,gdMul(dir,along)),axis);
    };
    proto.get_velocity_at_local_position=function(p) {
        var v=this.linear_velocity||this.constant_linear_velocity,a=this.angular_velocity||this.constant_angular_velocity||0;
        if(this.$base!==undefined && this.mass!==undefined) {
            var b=this.$base,c=[w.read(b+135),w.read(b+136)];
            if(this.spatial) p=sub(p,space.rotate([c[0],c[1],w.read(b+137)],this.rotation));
            else {
                var r=transform(this)[1],cs=Math.cos(r),sn=Math.sin(r);
                p=sub(p,[100*(c[0]*cs-c[1]*sn),100*(c[0]*sn+c[1]*cs)]);
            }
        }
        return gdAdd(v,this.spatial?[a[1]*p[2]-a[2]*p[1],a[2]*p[0]-a[0]*p[2],a[0]*p[1]-a[1]*p[0]]:[-a*p[1],a*p[0]]);
    };
    proto.get_velocity_at_position=function(p){return this.get_velocity_at_local_position(sub(p,this.global_position));};
    proto.get_last_motion=function(){var hit=this.get_last_slide_collision();return hit?hit.get_travel():this.get_position_delta();};
    proto.get_platform_angular_velocity=function(){
        var n=this.$platform;
        return n?(n.angular_velocity||n.constant_angular_velocity||[0,0,0]).slice():[0,0,0];
    };
    access("sync_to_physics","is_sync_to_physics_enabled","set_sync_to_physics");
    access("audio_bus_override","is_overriding_audio_bus","set_audio_bus_override");
    access("reverb_bus_enabled","is_using_reverb_bus","set_use_reverb_bus");
    access("reverb_bus_amount","get_reverb_amount","set_reverb_amount");
    access("reverb_bus_uniformity","get_reverb_uniformity","set_reverb_uniformity");
    ["wind_source_path","wind_force_magnitude","wind_attenuation_factor","audio_bus_name","reverb_bus_name"].forEach(function(k){
        access(k,"get_"+k,"set_"+k);
    });
    access("one_way_collision","is_one_way_collision_enabled","set_one_way_collision");
    access("debug_fill","get_enable_debug_fill","set_enable_debug_fill");
    "build_mode depth polygon one_way_collision_direction one_way_collision_margin capture_input_on_drag debug_color debug_shape_custom_color debug_shape_thickness".split(" ").forEach(function(key){
        access(key,"get_"+key,"set_"+key);
    });
    proto.resource_changed=function(){this.$geometryState=null;this.$cache=null;};
}

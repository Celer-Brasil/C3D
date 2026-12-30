// Optional scene components. Only emitted for games which reference them.
function installExtensions(proto,w,space,transform,Contact) {
    var wheels=[],bones=[],sims=[],dt=1/data.physics2d.ticks;
    var call=data.$native;
    function property(name,key) {
        key=key||name;
        if(!proto["get_"+name]) proto["get_"+name]=function(){return this[key];};
        if(!proto["set_"+name]) proto["set_"+name]=function(v){this[key]=v;};
    }
    ("brake engine_force steering suspension_stiffness suspension_travel suspension_max_force damping_compression "+
        "damping_relaxation margin shape auto_configure_joint bone2d_index bone2d_nodepath follow_bone_when_simulating "+
        "simulate_physics joint_type joint_rotation joint_offset body_offset friction bounce gravity_scale mass "+
        "linear_damp angular_damp linear_damp_mode angular_damp_mode").split(" ").forEach(function(k){property(k);});
    property("radius","wheel_radius"); property("roll_influence","wheel_roll_influence");
    property("friction_slip","wheel_friction_slip"); property("suspension_rest_length","wheel_rest_length");
    property("length","spring_length");
    proto.set_use_as_traction=function(v){this.use_as_traction=v;};
    proto.set_use_as_steering=function(v){this.use_as_steering=v;};
    proto.is_used_as_traction=function(){return this.use_as_traction;};
    proto.is_used_as_steering=function(){return this.use_as_steering;};
    function field(n,op) {return (call(n.$parent.$base+op,n.$wheel)|0)/65536;}
    function contact(n,op){return [field(n,op),field(n,op+1),field(n,op+2)];}
    proto.get_contact_body=function(){return w.node(call(this.$parent.$base+152,this.$wheel)-1);};
    proto.is_in_contact=function(){return !!this.get_contact_body();};
    proto.get_contact_point=function(){return contact(this,157);};
    proto.get_contact_normal=function(){return contact(this,160);};
    proto.get_rpm=function(){return field(this,153)*60/(2*Math.PI*dt);};
    proto.get_skidinfo=function(){return field(this,154);};
    function drive(n) {
        var car=n.$parent;
        var settings=n.mount.concat(n.direction,n.axle,[n.wheel_radius,n.wheel_rest_length,n.suspension_stiffness,
            n.suspension_travel,n.suspension_max_force,n.damping_compression,n.damping_relaxation,
            n.wheel_friction_slip,n.wheel_roll_influence]);
        var config=settings.join(",")+":"+car.$massProps;
        if(n.$config!==config) {
            w.wheel(car.$base,150,n.$wheel,settings);
            n.$config=config;
        }
        var engine=n.use_as_traction?car.engine_force:n.engine_force;
        var brake=car.brake||n.brake,steer=n.use_as_steering?car.steering:n.steering;
        if(n.$engine!==engine || n.$brake!==brake || n.$steer!==steer) {
            w.wheel(car.$base,151,n.$wheel,[engine,brake,steer]);
            n.$engine=engine;n.$brake=brake;n.$steer=steer;
        }
    }
    function wheelPose(n) {
        var car=n.$parent,p=gdAdd(n.mount,gdMul(n.direction,field(n,155)));
        n.position=gdAdd(car.position,space.rotate(p,car.rotation));
        n.rotation=gdAdd(gdAdd(car.rotation,n.mount_rotation),[-field(n,156),n.$steer,0]);
    }
    proto.get_hit_length=function(){return this.$length===undefined?this.spring_length:this.$length;};
    proto.add_excluded_object=proto.add_exception_rid;
    proto.clear_excluded_objects=proto.clear_exceptions;
    proto.remove_excluded_object=function(id){
        var found=(this.$exceptions||[]).indexOf(id)>=0;
        this.remove_exception_rid(id);
        return found;
    };
    function arm(n) {
        var parent=n.$parent;
        if(n.$relative) {
            n.position=gdAdd(parent.position,space.rotate(n.mount,parent.rotation));
            n.rotation=gdAdd(parent.rotation,n.mount_rotation);
        }
        var axis=space.rotate([0,0,1],n.rotation),to=gdAdd(n.position,gdMul(axis,n.spring_length));
        var hit=w.query(3,n.position,to,n.rotation,n.shape?shapeData(n.shape,3):{kind:-1},
            {collision_mask:n.collision_mask,exclude:n.$exceptions},1)[0];
        n.$length=hit?Math.max(0,n.spring_length*hit.fraction-n.margin):n.spring_length;
        for(var i=0;i<n.follow.length;i++) {
            var child=n.children[n.follow[i][0]];
            if(!child) continue;
            child.position=gdAdd(n.position,gdMul(axis,n.$length));
            child.rotation=gdAdd(n.rotation,n.follow[i][1]);
        }
    }
    proto.get_bone_id=function(){return this.bone_id;};
    proto.get_joint=function(){
        for(var i=0;i<this.children.length;i++) if(this.children[i].joint) return this.children[i];
        return null;
    };
    proto.is_able_to_sleep=function(){return this.can_sleep;};
    proto.set_can_sleep=function(v){this.can_sleep=v;};
    proto.is_using_custom_integrator=function(){return this.custom_integrator;};
    proto.set_use_custom_integrator=function(v){this.custom_integrator=v;};
    proto.is_simulating_physics=function(){return !!this.simulate_physics;};
    proto.physical_bones_start_simulation=function(names) {
        this.simulate_physics=true;
        var rig=this.$parent.bones;
        for(var i=0;i<this.children.length;i++) {
            var n=this.children[i],id=n.bone_id;
            if(id===undefined) continue;
            var match=!names || !names.length;
            while(!match && id>=0) {
                match=names.indexOf(rig[id].name)>=0;
                id=rig[id].parent;
            }
            n.simulate_physics=match;
        }
    };
    proto.physical_bones_stop_simulation=function(){
        this.simulate_physics=false;
        this.children.forEach(function(n){if(n.bone_id!==undefined) n.simulate_physics=false;});
    };
    function except(sim,rid,add) {
        var d=w.lookup(rid);
        if(!d) return;
        sim.children.forEach(function(n){
            if(n.bone_id!==undefined && n!==d.node)
                n[add?"add_collision_exception_with":"remove_collision_exception_with"](d.node);
        });
    }
    proto.physical_bones_add_collision_exception=function(id){except(this,id,true);};
    proto.physical_bones_remove_collision_exception=function(id){except(this,id,false);};
    function connectBone(n) {
        var sim=n.$parent,rig=sim.$parent.bones,id=rig[n.bone_id].parent;
        var parent=null;
        while(id>=0 && !parent) {
            for(var i=0;i<sim.children.length;i++) if(sim.children[i].bone_id===id) parent=sim.children[i];
            id=rig[id].parent;
        }
        if(!parent) return;
        var d=n.frame;
        d.kind=[0,2,4,1,3,5][n.joint_type];
        d.limit=!!d.angular_limit_enabled;
        d.low=d.kind===4?d.swing_span:d.kind===3?d.linear_limit_lower:d.angular_limit_lower;
        d.high=d.kind===4?d.twist_span:d.kind===3?d.linear_limit_upper:d.angular_limit_upper;
        if(d.kind===5) {
            d.axes=[];
            for(i=0;i<6;i++) d.axes.push(i<3?1:0,0,0,0,0,0,0);
        }
        world.joints.bone(n,parent,d);
        n.$linked=true;
    }
    function targetBone(n) {
        var rig=n.$parent;
        while(rig && rig.type==="PhysicalBone2D") rig=rig.$parent;
        if(!rig || rig.type!=="Skeleton2D") return null;
        if(!rig.$bones2) {
            rig.$bones2=[];
            function collect(parent) {
                parent.children.forEach(function(c) {
                    if(c.type!=="Bone2D") return;
                    rig.$bones2.push(c);
                    collect(c);
                });
            }
            collect(rig);
        }
        if(n.bone2d_nodepath && n.$path2!==n.bone2d_nodepath) {
            var target=n.get_node_or_null(n.bone2d_nodepath);
            n.bone2d_index=rig.$bones2.indexOf(target);
            n.$path2=n.bone2d_nodepath;
        }
        var bone=rig.$bones2[n.bone2d_index];
        if(bone && (n.$target2!==bone || !n.bone2d_nodepath)) {
            var path=[],p;
            for(p=bone;p!==rig;p=p.$parent) path.unshift(p.name);
            for(p=n;p!==rig;p=p.$parent) path.unshift("..");
            n.bone2d_nodepath=n.$path2=path.join("/");
            n.$target2=bone;
        }
        return bone;
    }
    function boneStep(n) {
        if(n.spatial && n.joint_type && !n.$linked) connectBone(n);
        n.freeze=!n.simulate_physics || (n.spatial && !n.$parent.active);
        if(!n.spatial) {
            var target=targetBone(n);
            if(target && (n.freeze || n.follow_bone_when_simulating)) {
                n.global_position=target.global_position;
                n.rotation=transform(target)[1]-transform(n.$parent)[1];
            }
        }
    }
    function syncBone(n) {
        if(n.freeze) return;
        if(n.spatial) {
            var pose=n.$parent.$parent.bones[n.bone_id];
            pose.rotation=sub(n.rotation,n.body_offset.rotation);
            pose.origin=sub(n.position,space.rotate(n.body_offset.origin,pose.rotation));
        } else if(!n.follow_bone_when_simulating) {
            var target=targetBone(n);
            if(target) {
                target.global_position=n.global_position;
                target.rotation=transform(n)[1]-transform(target.$parent)[1];
            }
        }
    }
    proto.get_bone_global_pose=function(i){return this.bones[i];};
    proto.find_bone=function(name){
        for(var i=0;i<this.bones.length;i++) if(this.bones[i].name===name) return i;
        return -1;
    };
    // A separation ray belongs to the character, not to the solid hull.
    // Resolve penetration along the ray unless the shape requests sliding.
    var slide=proto.move_and_slide;
    proto.move_and_slide=function() {
        var moved=slide.call(this);
        if(!this.$probes) return moved;
        for(var i=0;i<this.$probes.length;i++) {
            var c=this.$probes[i],s=c.shape,dim=this.spatial?3:2;
            if(c.disabled || !(s.length>0)) continue;
            var p,axis;
            if(this.spatial) {
                p=gdAdd(this.position,space.rotate(c.position,this.rotation));
                axis=space.rotate(space.rotate([0,0,1],c.rotation),this.rotation);
            } else {
                var t=transform(c);
                p=t[0];axis=[-Math.sin(t[1]),Math.cos(t[1])];
            }
            var margin=this.safe_margin||0;
            var h=w.query(dim,p,gdAdd(p,gdMul(axis,s.length+margin)),0,{kind:-1},
                {collision_mask:this.collision_mask,$body:this},1)[0];
            if(!h) continue;
            var normal=s.slide_on_slope?h.normal:gdMul(axis,-1);
            var depth=Math.max(0,s.length-h.fraction*(s.length+margin));
            var scale=0,vertical=0,speed=0;
            for(var j=0;j<dim;j++) {
                scale-=axis[j]*normal[j];
                vertical+=this.up_direction[j]*normal[j];
                speed+=this.velocity[j]*normal[j];
            }
            if(scale<=0) continue;
            var delta=gdMul(normal,depth*scale);
            this.global_position=gdAdd(this.global_position,delta);
            if(speed<0) this.velocity=sub(this.velocity,gdMul(normal,speed));
            if(!this.motion_mode && vertical>=Math.cos(this.floor_max_angle)) this.$floor=normal;
            else if(!this.motion_mode && vertical<=-Math.cos(this.floor_max_angle)) this.$ceiling=normal;
            else this.$wall=normal;
            var info=new Contact();
            info.owner=this;info.local=this.$probes[i].$shapeIndex;info.remote=h.shape;
            info.body=h.collider;info.normal=normal;info.point=h.point;info.depth=depth;
            info.travel=delta;info.remainder=gdMul(axis,0);
            this.$slides.push(info);
            this.$motion=gdAdd(this.$motion||gdMul(delta,0),delta);
            moved=true;
        }
        return moved;
    };
    function add(n) {
        if(n.type==="VehicleWheel3D") {
            n.$wheel=n.$parent.$wheelCount||0;
            n.$parent.$wheelCount=n.$wheel+1;
            wheels.push(n);
        }
        if(n.type==="SpringArm3D") {
            n.$relative=n.$parent && n.$parent.spatial && !n.independent;
            // Internal physics runs in scene order, after the parent's
            // callback and before this node's own script and descendants.
            n.$armScript=n._physics_process;
            n._physics_process=function(dt) {
                arm(this);
                if(this.$armScript) this.$armScript(dt);
            };
        }
        if(n.type==="PhysicalBone2D" || n.type==="PhysicalBone3D") bones.push(n);
        if(n.type==="PhysicalBoneSimulator3D") sims.push(n);
        if(n.separation) {
            var parent=n.$parent,index=0;
            for(var i=0;i<parent.children.length && parent.children[i]!==n;i++)
                if(/^Collision(Shape|Polygon)/.test(parent.children[i].type)) index++;
            n.$shapeIndex=index;
            (parent.$probes||(parent.$probes=[])).push(n);
        }
    }
    function remove(n) {
        if(n.separation && n.$parent && n.$parent.$probes) {
            var probes=n.$parent.$probes;
            if(probes.indexOf(n)>=0) probes.splice(probes.indexOf(n),1);
        }
        if(n.type==="SpringArm3D") n._physics_process=n.$armScript;
        for(var i=0,lists=[wheels,bones,sims];i<lists.length;i++) {
            var k=lists[i].indexOf(n);
            if(k>=0) lists[i].splice(k,1);
        }
        n.$wheelCount=0;
        n.$linked=false;
        n.$config=n.$engine=null;
    }
    function before(){wheels.forEach(drive);bones.forEach(boneStep);}
    function after(){wheels.forEach(wheelPose);bones.forEach(syncBone);}
    return {add:add,remove:remove,before:before,after:after};
}

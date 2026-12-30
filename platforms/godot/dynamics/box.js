// Preserve the C3D character controller and mirror its poses into Box2D.
// Godot coordinates use pixels. The solver uses 100 pixels per metre.
function boxWorld(proto,register,unregister,transform,emit,Contact) {
    var w=dynamicsBridge(data.$native,data.physics2d), all=[], joints=[], rays=[];
    var space=/* SPACE */null,monitored=[];
    installQueries(proto,w,space,transform);
    var rigidState=installRigid(proto,w,space,transform);
    if(data.$packet) w.initViews(data);
    // Collect fields independently of signal monitoring. Sort once when an
    // area enters the tree, then combine gravity and both damping channels
    // independently in descending priority order.
    var fields=[],affected=[];
    function fieldVector(a) {
        var f=a.field;
        if(!f.point) return gdMul(f.direction,f.gravity);
        if(a.spatial) return gdAdd(a.position,space.rotate(f.center,a.rotation));
        var t=transform(a),c=Math.cos(t[1]),s=Math.sin(t[1]),p=f.center;
        return gdAdd(t[0],[p[0]*c-p[1]*s,p[0]*s+p[1]*c]);
    }
    function combine(n) {
        var d=n.spatial?n.body3:n.$def, list=n.$fields || [],base=n.spatial?d.gravity:data.physics2d.gravity;
        var g=gdMul(base,0),l=0,r=0,stop=[false,false,false];
        for(var i=0;i<list.length;i++) {
            var a=list[i],f=a.field;
            for(var k=0;k<3;k++) {
                var mode=f.modes[k];
                if(!mode || stop[k]) continue;
                stop[k]=mode===2 || mode===3;
                if(k===0) {
                    var v=a.$vector;
                    if(f.point) {
                        var diff=sub(v,n.spatial?n.position:transform(n)[0]);
                        var dist2=diff[0]*diff[0]+diff[1]*diff[1]+(diff[2]||0)*(diff[2]||0);
                        v=dist2?gdMul(diff,f.gravity/Math.sqrt(dist2)*(f.unit>0?f.unit*f.unit/dist2:1)):gdMul(v,0);
                    }
                    g=mode>=3?v:gdAdd(g,v);
                } else if(k===1) l=mode>=3?f.linear:l+f.linear;
                else r=mode>=3?f.angular:r+f.angular;
            }
        }
        if(!stop[0]) g=gdAdd(g,base);
        n.$gravity=list.length?g:null;
        if(d.kind!==1) return;
        var b=n.default_damping;
        w.field(n,g,n.linear_damp+(n.linear_damp_mode?0:l+(stop[1]?0:b[0])),
            n.angular_damp+(n.angular_damp_mode?0:r+(stop[2]?0:b[1])));
    }
    function updateFields() {
        var i,j,a,n,contacts,prev=affected;
        if(data.live_fields) fields.sort(function(a,b){return b.priority-a.priority;});
        affected=[];
        for(i=0;i<prev.length;i++) prev[i].$fields=null;
        for(i=0;i<fields.length;i++) {
            a=fields[i];
            if(data.live_fields || !a.field) {
                a.field={modes:[a.gravity_space_override,a.linear_damp_space_override,a.angular_damp_space_override],
                    gravity:a.gravity,point:a.gravity_point,center:a.gravity_point_center,
                    unit:a.gravity_point_unit_distance,direction:a.gravity_direction,linear:a.linear_damp,angular:a.angular_damp};
                if(!a.field.modes[0] && !a.field.modes[1] && !a.field.modes[2]) continue;
            }
            a.$vector=fieldVector(a); contacts=w.contacts(a.$base);
            for(j=0;j<contacts.length;j++) {
                n=contacts[j].node;
                if(!(a.collision_mask & n.collision_layer) || (contacts[j].kind!==1 && contacts[j].kind!==2)) continue;
                if(!n.$fields) { n.$fields=[]; affected.push(n); }
                n.$fields.push(a);
            }
        }
        for(i=0;i<prev.length;i++) if(!prev[i].$fields && prev[i].$base!==undefined) combine(prev[i]);
        for(i=0;i<affected.length;i++) combine(affected[i]);
    }
    function metres(v) { return [v[0]/100,v[1]/100]; }
    function pixels(v) { return [v[0]*100,v[1]*100]; }
    function snap(n,t) {
        n.$x=t[0][0]; n.$y=t[0][1]; n.$r=t[1];
    }
    function shapeList(n) {
        var shapes=[],owner=0,i,c,p,r,j,dx,dy,points;
        for(i=0;i<n.children.length;i++) {
            c=n.children[i];
            if(c.type!=="CollisionShape2D" && c.type!=="CollisionPolygon2D") continue;
            if(c.disabled || c.separation) {owner++;continue;}
            var first=shapes.length;
            p=metres(c.position); r=c.rotation||0;
            if(world.pieces && c.shape && (c.shape.a || c.shape.segments || c.shape.points)) {
                world.pieces(c.shape,2,{origin:c.position,rotation:r},owner,c.one_way_collision,shapes);
            } else if(c.boundary) {
                // The slab spans the signed coordinate range of the Q16 bridge.
                var normal=c.shape.normal,angle=r+Math.atan2(normal[0],-normal[1]);
                var depth=16380,offset=c.shape.distance/100-depth;
                shapes.push({kind:1,p:[p[0]+Math.sin(angle)*offset,p[1]-Math.cos(angle)*offset],
                    r:angle,half:[32767,depth]});
            } else if(c.capsule) {
                var radius=c.capsule[0]/100, h=c.capsule[1]/200-radius;
                if (h>0) shapes.push({kind:1,p:p,r:r,half:[radius,h]});
                for(j=-1;j<=1;j+=2) {
                    shapes.push({kind:2,p:[p[0]-Math.sin(r)*j*h,p[1]+Math.cos(r)*j*h],half:[radius,0]});
                    if(h<=0) break;
                }
            } else if(c.polygon || c.segments || c.parts) {
                var parts=c.parts || [c.polygon || c.segments],cos=Math.cos(r),sin=Math.sin(r);
                for(var k=0;k<parts.length;k++) {
                    points=[];
                    for(j=0;j<parts[k].length;j++) {
                        dx=parts[k][j][0]/100;dy=parts[k][j][1]/100;
                        points.push([p[0]+dx*cos-dy*sin,p[1]+dx*sin+dy*cos]);
                    }
                    if(c.segments) for(j=0;j<points.length;j+=2)
                        shapes.push({kind:6,p:p,r:r,half:[1,1],points:[points[j],points[j+1]]});
                    else shapes.push({kind:5,p:p,r:r,half:[1,1],points:points});
                }
            } else shapes.push({kind:c.box?1:2,p:p,r:r,half:c.box?metres(c.box):[c.radius/100,0]});
            for(j=first;j<shapes.length;j++) {
                shapes[j].direction=c.one_way_collision_direction;shapes[j].one_way=c.one_way_collision; shapes[j].index=owner;
            }
            owner++;
        }
        if(n.tile_boxes) for(i=0;i<n.tile_boxes.length;i++) {
            c=n.tile_boxes[i];
            shapes.push({kind:1,p:metres([c[0]+c[2]/2,c[1]+c[3]/2]),half:[c[2]/200,c[3]/200],one_way:c[6]});
        }
        return shapes;
    }
    var mutable=[];
    function track(n) {
        if(!data.live_shapes || n.tile_boxes) return;
        var list=[];
        for(var i=0;i<n.children.length;i++) {
            var c=n.children[i];
            if(/^Collision(Shape|Polygon)/.test(c.type)) list.push(c);
        }
        if(list.length) {
            n.$colliders=list;
            mutable.push(n);
            geometryChanged(n);
        }
    }
    function geometryChanged(n) {
        var changed=false;
        for(var i=0;i<n.$colliders.length;i++) {
            var c=n.$colliders[i],s=c.shape||{},v=s.size||[],p=c.position,r=c.rotation||0;
            var a=c.$geometryState,normal=s.normal;
            if(a && a[0]===c.disabled && a[1]===p[0] && a[2]===p[1] && a[3]===p[2] &&
                a[4]===(n.spatial?r[0]:r) && a[5]===r[1] && a[6]===r[2] && a[7]===s.type &&
                a[8]===s.radius && a[9]===s.height && a[10]===v[0] && a[11]===v[1] && a[12]===v[2] &&
                a[13]===c.one_way_collision && a[14]===s.distance &&
                a[15]===(normal && normal[0]) && a[16]===(normal && normal[1]) && a[17]===s.$revision && a[18]===s.margin &&
                a[19]===c.polygon && a[20]===c.build_mode && a[21]===c.depth && a[22]===c.one_way_collision_direction &&
                a[23]===(c.shape||null)) continue;
            c.$geometryState=[c.disabled,p[0],p[1],p[2],n.spatial?r[0]:r,r[1],r[2],s.type,s.radius,s.height,
                v[0],v[1],v[2],c.one_way_collision,s.distance,normal && normal[0],normal && normal[1],s.$revision,s.margin,c.polygon,c.build_mode,c.depth,c.one_way_collision_direction,c.shape||null];
            changed=true;
            if(!n.spatial && c.shape && !c.boundary && !c.separation) {
                c.box=s.size?gdMul(v,0.5):null;
                c.radius=s.radius;
                c.capsule=s.height?[s.radius,s.height]:null;
            }
        }
        return changed;
    }
    function spatialShapes(n) {
        var shapes=[];
        for(var i=0;i<n.$geometry.length;i++) {
            var d=n.$geometry[i],c=n.children[d.child];
            if(!c) {shapes.push(d);continue;}
            if(c.disabled || d.separation) continue;
            if(c.shape && (c.shape.map_data || c.shape.plane || c.shape.points || c.shape.faces) && world.pieces) {
                world.pieces(c.shape,3,{origin:c.position,rotation:c.rotation},d.index,false,shapes);
                continue;
            }
            var shape=c.shape?shapeData(c.shape,3):d;
            if(c.shape && shape.kind===1) shape.half=mul(shape.half,c.shape_scale);
            shape.index=d.index; shape.p=c.position; shape.r=c.rotation;
            shapes.push(shape);
        }
        return shapes;
    }
    // AnimatableBody changes made outside the fixed step become visible
    // to the solver together. With sync disabled, queries see writes now.
    function animated(n) {
        if(n.$flushPose) return;
        var pending={};
        ["position","rotation"].forEach(function(k){
            var v=n[k];
            Object.defineProperty(n,k,{configurable:true,enumerable:true,
                get:function(){return v;},
                set:function(value){
                    if(n.sync_to_physics && n.$base!==undefined) {pending[k]=value;return;}
                    v=value;
                    if(n.$base===undefined) return;
                    var t=n.spatial?[n.position,n.rotation]:transform(n);
                    w.action(n.$base,6,n.spatial?t[0]:metres(t[0]),t[1]);
                }});
        });
        n.$flushPose=function(){
            var sync=n.sync_to_physics;
            n.sync_to_physics=false;
            for(var k in pending) {n[k]=pending[k];delete pending[k];}
            n.sync_to_physics=sync;
        };
    }
    function add(n) {
        if(n.type==="AnimatableBody2D" || n.type==="AnimatableBody3D") animated(n);
        /* EXT ADD */
        if(n.area_defaults) {
            var f=n.area_defaults;
            n.gravity=f.gravity; n.priority=f.priority; n.gravity_point=f.point;
            n.gravity_point_unit_distance=f.unit; n.gravity_point_center=f.center.slice();
            n.gravity_direction=f.direction.slice();
            n.linear_damp=f.linear; n.angular_damp=f.angular;
            n.gravity_space_override=f.modes[0]; n.linear_damp_space_override=f.modes[1]; n.angular_damp_space_override=f.modes[2];
        }
        if(n.wind_force_magnitude || n.field || (data.live_fields && n.area_defaults)) {
            fields.push(n);
            fields.sort(function(a,b){return b.priority-a.priority;});
        }
        if(n.spatial) { space.add(n); if(n.body3) track(n); if(n.type==="RigidBody3D" || n.type==="VehicleBody3D" || n.type==="PhysicalBone3D") rigidState.add(n); return; }
        if(n.joint) { joints.push(n); return; }
        if(n.type==="RayCast2D" || n.type==="ShapeCast2D") { rays.push(n); return; }
        if(n.collision_layer===undefined && !n.tile_boxes) return;
        register(n);
        var t=transform(n), rigid=n.type==="RigidBody2D" || n.type==="PhysicalBone2D";
        var d={node:n,dim:2,p:metres(t[0]),r:t[1],mass:n.mass,gravity:metres(data.physics2d.gravity),
            gravity_scale:n.gravity_scale,linear_damp:n.linear_damp,angular_damp:n.angular_damp,
            friction:n.friction,bounce:n.bounce,lock_rotation:n.lock_rotation,can_sleep:n.can_sleep,
            velocity:rigid?metres(n.linear_velocity):null,spin:n.angular_velocity,ccd:n.ccd,
            kind:rigid&&!n.freeze?1:n.type==="Area2D"?3:n.type==="CharacterBody2D"||n.type==="AnimatableBody2D"?2:0,
            shapes:shapeList(n),layer:n.tile_boxes?1:n.collision_layer,mask:n.tile_boxes?1:n.collision_mask};
        n.$base=w.add(d); n.$def=d; n.$overlap=[]; all.push(n);
        snap(n,t); track(n);
        if(rigid) { saveVelocity(n); rigidState.add(n); }
        if(data.$packet) {
            if(n.type==="Area2D" || n.contact_monitor) monitored.push(n);
            n.$origin=transform(n.$parent);
            w.bindView(n,d,data);
        }
    }
    function saveVelocity(n) {
        n.$vx=n.linear_velocity[0]; n.$vy=n.linear_velocity[1]; n.$spin=n.angular_velocity;
    }
    function remove(n) {
        /* EXT REMOVE */
        rigidState.remove(n);
        if(mutable.indexOf(n)>=0) mutable.splice(mutable.indexOf(n),1);
        if(fields.indexOf(n)>=0) fields.splice(fields.indexOf(n),1);
        if(n.spatial) { space.remove(n); return; }
        var list=n.joint?joints:(n.type==="RayCast2D" || n.type==="ShapeCast2D")?rays:all,i=list.indexOf(n);
        if(i<0) return;
        list.splice(i,1);
        if(list!==all) return;
        unregister(n); w.remove(n.$base); n.$base=undefined;
    }
    function connect(n) {
        var a=n.get_node(n.a),b=n.get_node(n.b),t=transform(n);
        if(n.$connected || a.$base===undefined || b.$base===undefined) return;
        var axis=[-Math.sin(t[1]),Math.cos(t[1])],p=metres(t[0]);
        var second=n.joint===2?[p[0]+axis[0]*n.length/100,p[1]+axis[1]*n.length/100,0]:[axis[0],axis[1],0];
        w.joint(a.$base,b.$base,{kind:n.joint,p:p,r:second,limit:n.limit,low:n.low,high:n.high,
            motor:n.motor,speed:n.speed,impulse:n.impulse,collide:n.collide});
        n.$connected=true;
    }
    function lever(n,at) {
        var base=n.$base, c=[w.read(base+135),w.read(base+136)];
        if(n.spatial) return sub(at,space.rotate([c[0],c[1],w.read(base+137)],n.rotation));
        var angle=transform(n)[1],cos=Math.cos(angle),sin=Math.sin(angle);
        return [at[0]-100*(cos*c[0]-sin*c[1]),at[1]-100*(sin*c[0]+cos*c[1])];
    }
    function apply(n,op,v,at) {
        if(n.$base===undefined) throw Error("Corpo fora da árvore");
        if(at) at=lever(n,at);
        // A game can unfreeze a body and launch it during the same callback.
        if(n.spatial) {
            if(n.mass!==undefined && !!n.freeze!==(n.body3.kind===0)) w.configure(n);
            return space.act(n,op,v,at);
        }
        if(v) w.action(n.$base,op,metres(v));
        if(at) w.action(n.$base,op===7?13:12,null,(at[0]*v[1]-at[1]*v[0])/10000);
    }
    proto.apply_central_impulse=function(v){apply(this,7,v);};
    proto.apply_impulse=function(v,at){apply(this,7,v,at||[0,0,0]);};
    proto.apply_central_force=function(v){apply(this,8,v);};
    proto.apply_force=function(v,at){apply(this,8,v,at||[0,0,0]);};
    proto.apply_torque=function(v) { w.action(this.$base,12,null,this.spatial?v:v/10000); };
    proto.apply_torque_impulse=function(v) { w.action(this.$base,13,null,this.spatial?v:v/10000); };
    proto.add_constant_central_force=function(v){this.constant_force=gdAdd(this.constant_force,v);};
    proto.add_constant_force=function(v,at) {
        at=at||[0,0,0];
        this.constant_force=gdAdd(this.constant_force,v);
        if(at) at=lever(this,at);
        if(at) this.add_constant_torque(this.spatial?[at[1]*v[2]-at[2]*v[1],at[2]*v[0]-at[0]*v[2],
            at[0]*v[1]-at[1]*v[0]]:at[0]*v[1]-at[1]*v[0]);
    };
    proto.add_constant_torque=function(v) {
        this.constant_torque=this.spatial?gdAdd(this.constant_torque,v):this.constant_torque+v;
    };
    proto.get_colliding_bodies=function () { return this.$overlap.slice(); };
    function hasPair(list,p) {
        for(var i=0;i<list.length;i++) if(list[i].node===p.node && list[i].local===p.local &&
            list[i].remote===p.remote) return true;
        return false;
    }
    function isArea(n){return n.type==="Area2D" || n.type==="Area3D";}
    function shapeEvent(n,p,action) {
        var callback=isArea(p.node)?n.$areaMonitor:n.$bodyMonitor;
        if(callback) callback(action==="entered"?0:1,p.rid,p.node.$objectId!==undefined?p.node.$objectId:p.node.$serverShapes?0:p.rid,p.remote,p.local);
        emit(n,(isArea(p.node)?"area_shape_":"body_shape_")+action,[p.rid,p.node,p.remote,p.local]);
    }
    proto.get_contact_count=function(){return this.$contactCount||0;};
    function monitor(n) {
        var prev=n.$overlap,next=[],i,b,area=isArea(n),before=n.$shapePairs||[],pairs=[];
        var track=!area || before.length || n.$bodyMonitor || n.$areaMonitor || n.$signals || n.$localSignal;
        var details=track?[]:null;
        var reuse=!area && n.$contactLimit===n.max_contacts_reported && n.$shapePairs;
        var hits=(area?n.monitoring:n.contact_monitor && n.max_contacts_reported>0)?
            w.contacts(n.$base,details,reuse):[];
        if(hits===null) return;
        n.$contactLimit=n.max_contacts_reported;
        for(i=0;i<hits.length;i++) {
            b=hits[i].node;
            if(area && !(n.collision_mask & b.collision_layer)) continue;
            if(isArea(b) && (!area || !b.monitorable)) continue;
            next.push(b);
        }
        var count=0;
        if(details) for(i=0;i<details.length;i++) {
            var p=details[i];
            if(next.indexOf(p.node)<0) continue;
            count+=p.points;
            if(!hasPair(pairs,p)) pairs.push(p);
        }
        n.$contactCount=Math.min(count,n.max_contacts_reported||0);
        n.$overlap=next; n.$shapePairs=pairs;
        for(i=0;i<prev.length;i++) if(next.indexOf(prev[i])<0)
            emit(n,isArea(prev[i])?"area_exited":"body_exited",[prev[i]]);
        for(i=0;i<before.length;i++) if(!hasPair(pairs,before[i])) shapeEvent(n,before[i],"exited");
        for(i=0;i<next.length;i++) if(prev.indexOf(next[i])<0)
            emit(n,isArea(next[i])?"area_entered":"body_entered",[next[i]]);
        for(i=0;i<pairs.length;i++) if(!hasPair(before,pairs[i])) shapeEvent(n,pairs[i],"entered");
    }
    function step(last) {
        var i,n,base,t,v;
        /* EXT BEFORE */
        for(i=0;i<mutable.length;i++) {
            n=mutable[i];
            if(geometryChanged(n)) {
                if(n.$refreshOwners && (n.$owners || n.$colliders.some(function(c){return !!c.polygon;}))) n.$refreshOwners();
                else w.reshape(n,n.spatial?spatialShapes(n):shapeList(n));
                if(!n.spatial) { n.$single=null; n.$shapes=[]; }
            }
        }
        for(i=0;i<joints.length;i++) if(!joints[i].$connected) connect(joints[i]);
        if(!data.solver_owns_poses) for(i=0;i<all.length;i++) {
            n=all[i];if(n.$flushPose) n.$flushPose(); base=n.$base; w.configure(n); t=transform(n);
            if(t[0][0]!==n.$x || t[0][1]!==n.$y || t[1]!==n.$r) {
                w.action(base,6,metres(t[0]),t[1]); snap(n,t);
            }
            if(n.$def.kind!==1) continue;
            v=n.linear_velocity;
            if(v[0]!==n.$vx || v[1]!==n.$vy || n.angular_velocity!==n.$spin)
                w.action(base,5,metres(v),n.angular_velocity);
            if(n.constant_force[0] || n.constant_force[1]) apply(n,8,n.constant_force);
            if(n.constant_torque) n.apply_torque(n.constant_torque);
        }
        if(space) space.before();
        if(fields.length || affected.length) updateFields();
        /* FLUSH JOINTS */
        rigidState.step();
        w.step(data.physics2d.ticks);
        if(space) space.after(last);
        if(!data.$packet) for(i=0;i<all.length;i++) {
            n=all[i]; base=n.$base;
            if(n.$def.kind!==1) continue;
            var dirty=data.$native(base+102,0);
            var asleep=!(dirty&16);
            if(asleep!==n.sleeping) {
                n.$asleep=n.sleeping=asleep;
                emit(n,"sleeping_state_changed",[]);
            } else n.$asleep=asleep;
            if(dirty&1) n.global_position=[100*w.read(base+112),100*w.read(base+113)];
            if(dirty&2) n.rotation=w.read(base+117)-transform(n.$parent)[1];
            if(dirty&4) n.linear_velocity=[100*w.read(base+118),100*w.read(base+119)];
            if(dirty&8) n.angular_velocity=w.read(base+123);
            if(dirty&12) saveVelocity(n);
            if(dirty&3) snap(n,transform(n));
        }
        /* SYNC STATES */
        /* EXT AFTER */
        for(i=0;i<rays.length;i++) if(rays[i].enabled) rays[i].force_raycast_update(); else rays[i].collision_result=[];
        var snapshot=data.$packet?monitored:all.slice();
        for(i=0;i<snapshot.length;i++) {
            n=snapshot[i];
            if(n.$inside && (n.type==="Area2D" || n.contact_monitor || n.$overlap.length)) monitor(n);
        }
        return true;
    }
    var world={register:add,unregister:remove,step:step,render:space && space.render};
    /* EXT INIT */
    /* MOTION */
    /* SERVERS */
    return world;
}

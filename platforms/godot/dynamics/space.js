// Share one clock and one CLRN handle. Contacts never cross dimensions.
function space3D(w,proto,emit,Contact,monitor) {
    var bodies=[],joints=[],rays=[],monitored=[];
    var slide2=proto.move_and_slide, collide2=proto.move_and_collide;
    function dot(a,b) { return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]; }
    function slide(a,normal) { return sub(a,gdMul(normal,Math.min(0,dot(a,normal)))); }
    function collide(n,motion,test,margin,ignore) {
        var start=n.position;
        if(!equal(start,n.$p) || !equal(n.rotation,n.$r)) w.action(n.$base,6,start,n.rotation);
        w.configure(n);
        var c=w.sweep(n.$base,motion,ignore),length=Math.sqrt(dot(motion,motion));
        if(c) {
            var ratio=Math.max(0,c.fraction-(margin===undefined?0.001:margin)/length);
            var info=new Contact();
            info.owner=n;info.local=c.local;info.remote=c.remote;
            info.body=c.body; info.normal=c.normal; info.point=c.point;
            info.travel=gdMul(motion,ratio);
            info.remainder=sub(motion,info.travel);
            c=info;
        }
        if(!test) {
            n.position=gdAdd(start,c?c.travel:motion);
            w.action(n.$base,6,n.position,n.rotation);
            remember(n);
        }
        return c;
    }
    proto.move_and_collide=function(motion,test,margin) {
        return this.spatial?collide(this,motion,test,margin):collide2.call(this,motion,test,margin);
    };
    function land(n,c) {
        n.$floor=c.normal;
        n.$platform=(c.body.collision_layer & n.platform_floor_layers)?c.body:null;
        if(n.$platform) {
            n.$anchor=c.body.position.slice();
            n.$platformAngles=c.body.rotation.slice();
        }
    }
    var snap2=proto.apply_floor_snap;
    proto.apply_floor_snap=function() {
        if(!this.spatial) return snap2.call(this);
        if(this.$floor || this.motion_mode) return;
        var motion=gdMul(this.up_direction,-Math.max(this.safe_margin,this.floor_snap_length));
        var c=collide(this,motion,true,this.safe_margin);
        if(c && dot(c.normal,this.up_direction)>=Math.cos(this.floor_max_angle)) {
            this.position=gdAdd(this.position,c.travel);
            w.action(this.$base,6,this.position,this.rotation);
            remember(this);
            land(this,c);
        }
    };
    proto.move_and_slide=function() {
        if(!this.spatial) return slide2.call(this);
        var from=this.position,up=this.up_direction, threshold=Math.cos(this.floor_max_angle),
            motion=gdMul(this.velocity,1/data.physics2d.ticks);
        var grounded=this.$floor,platform=this.$platform,carry=[0,0,0];
        this.$slides=[];this.$floor=this.$wall=this.$ceiling=this.$platform=null;
        if(platform && platform.$inside) {
            carry=sub(platform.position,this.$anchor);
            if(!equal(platform.rotation,this.$platformAngles)) {
                var rel=sub(from,this.$anchor);
                carry=gdAdd(carry,sub(rotate(rel,sub(platform.rotation,this.$platformAngles)),rel));
            }
            if(platform.constant_linear_velocity) {
                var a=platform.constant_angular_velocity,r=sub(from,this.$anchor);
                var spin=[a[1]*r[2]-a[2]*r[1],a[2]*r[0]-a[0]*r[2],a[0]*r[1]-a[1]*r[0]];
                carry=gdAdd(carry,gdMul(gdAdd(platform.constant_linear_velocity,spin),1/data.physics2d.ticks));
            }
            if(dot(carry,carry)>1e-12) collide(this,carry,false,this.safe_margin,platform);
        }
        for(var i=0;i<this.max_slides && dot(motion,motion)>1e-12;i++) {
            var c=collide(this,motion,false,this.safe_margin);
            if(!c) break;
            this.$slides.push(c);
            var vertical=dot(c.normal,up);
            if(!this.motion_mode && vertical>=threshold) {
                land(this,c);
                if(this.floor_stop_on_slope && dot(this.velocity,up)<0) {
                    var tangent=sub(this.velocity,gdMul(up,dot(this.velocity,up)));
                    if(dot(tangent,tangent)<1e-10) { this.velocity=[0,0,0]; break; }
                }
            }
            else if(!this.motion_mode && vertical<=-threshold) {
                this.$ceiling=c.normal;
                if(this.slide_on_ceiling===false) {
                    motion=sub(c.remainder,gdMul(up,Math.max(0,dot(c.remainder,up))));
                    this.velocity=sub(this.velocity,gdMul(up,Math.max(0,dot(this.velocity,up))));
                    continue;
                }
            } else {
                this.$wall=c.normal;
                if(!this.$floor && (c.body.collision_layer & this.platform_wall_layers)) {
                    this.$platform=c.body;this.$anchor=c.body.position.slice();this.$platformAngles=c.body.rotation.slice();
                }
                if((this.motion_mode || this.floor_block_on_wall) && -dot(c.remainder,c.normal)>
                    Math.cos(this.wall_min_slide_angle)*Math.sqrt(dot(c.remainder,c.remainder))) break;
            }
            motion=slide(c.remainder,c.normal);
            if(!this.motion_mode && vertical>=threshold && this.floor_constant_speed && dot(motion,motion)>1e-12) {
                var horizontal=sub(c.remainder,gdMul(up,dot(c.remainder,up)));
                motion=gdMul(motion,Math.sqrt(dot(horizontal,horizontal)/dot(motion,motion)));
                this.velocity=sub(this.velocity,gdMul(up,Math.min(0,dot(this.velocity,up))));
            } else {
                if(!this.motion_mode && vertical<threshold && vertical>0 && this.floor_block_on_wall &&
                    (grounded || this.$floor) && dot(motion,up)>0 && dot(this.velocity,up)<=0)
                    motion=slide(c.remainder,unit(sub(c.normal,gdMul(up,vertical))));
                this.velocity=slide(this.velocity,c.normal);
            }
        }
        if(grounded && !this.$floor && dot(this.velocity,up)<=0 && this.floor_snap_length>0)
            this.apply_floor_snap();
        var inherited=gdMul(carry,data.physics2d.ticks);
        this.$platformVelocity=this.$platform===platform?inherited:[0,0,0];
        if(platform && !this.$platform && !this.$floor && this.platform_on_leave!==2) {
            if(this.platform_on_leave===1) inherited=slide(inherited,up);
            this.velocity=gdAdd(this.velocity,inherited);
        }
        this.$motion=sub(this.position,from);
        return this.$slides.length>0;
    };
    // Write through transform.origin, including indexed component assignments.
    // A whole-vector assignment takes a copy, as in GDScript.
    var camera3=null, meshes=[], wheels=[], lastMask=null;
    Object.defineProperty(proto,"transform",{
        get:function() {
            var n=this;
            if(!this.$transform) this.$transform=Object.defineProperties({},{
                origin:{get:function(){return n.position;},set:function(v){n.position=v.slice();}},
                basis:{get:function(){return [rotate([1,0,0],n.rotation),rotate([0,1,0],n.rotation),rotate([0,0,1],n.rotation)];}}
            });
            return this.$transform;
        },
        set:function(v){this.set_transform(v);}
    });
    proto.look_at=function(at) {
        var v=sub(at,this.position);
        this.rotation=[Math.atan2(v[1],Math.sqrt(v[0]*v[0]+v[2]*v[2])),Math.atan2(-v[0],-v[2]),0];
    };
    function add(n) {
        if(n.live_camera) camera3=n;
        if(n.wheel_meshes) wheels.push(n);
        if(n.mesh_slot!==undefined) meshes.push(n);
        if(n.link3) joints.push(n);
        if(n.ray3) rays.push(n);
        if(!n.body3) return;
        var d={},key;
        for(key in n.body3) d[key]=n.body3[key];
        d.node=n; d.p=n.position; d.r=n.rotation; n.body3=d;
        if(!n.$geometry) n.$geometry=d.shapes;
        d.shapes=n.$geometry.filter(function(s){return !s.disabled && !s.separation;});
        n.$base=w.add(d); n.$overlap=[]; bodies.push(n);
        remember(n);
        if(data.$packet) {
            if(d.kind===3 || n.contact_monitor) monitored.push(n);
            w.bindView(n,d,data);
        }
    }
    function remove(n) {
        if(camera3===n) camera3=null;
        if(wheels.indexOf(n)>=0) wheels.splice(wheels.indexOf(n),1);
        if(n.mesh_slot!==undefined) meshes.splice(meshes.indexOf(n),1);
        var list=n.body3?bodies:n.link3?joints:rays,i=list.indexOf(n);
        if(i>=0) list.splice(i,1);
        if(n.body3 && n.$base!==undefined) {
            w.remove(n.$base); n.$base=undefined;
        }
    }
    function equal(a,b) { return a[0]===b[0] && a[1]===b[1] && a[2]===b[2]; }
    function remember(n) {
        n.$p=n.position.slice(); n.$r=n.rotation.slice();
        if(n.linear_velocity) {
            n.$v=n.linear_velocity.slice(); n.$spin=n.angular_velocity.slice();
        }
    }
    function read3(base) { return [w.read(base),w.read(base+1),w.read(base+2)]; }
    function act(n,op,v,at) {
        if(v) w.action(n.$base,op,v);
        if(at) w.action(n.$base,op===7?13:12,null,[at[1]*v[2]-at[2]*v[1],
            at[2]*v[0]-at[0]*v[2],at[0]*v[1]-at[1]*v[0]]);
    }
    function before() {
        var i,n;
        for(i=0;i<joints.length;i++) {
            n=joints[i];
            if(n.$connected) continue;
            w.joint(n.get_node(n.link3.a).$base,n.get_node(n.link3.b).$base,n.link3);
            n.$connected=true;
        }
        if(!data.solver_owns_poses) for(i=0;i<bodies.length;i++) {
            n=bodies[i];if(n.$flushPose) n.$flushPose(); w.configure(n);
            if(!equal(n.position,n.$p) || !equal(n.rotation,n.$r)) {
                w.action(n.$base,6,n.position,n.rotation); n.$p=n.position.slice(); n.$r=n.rotation.slice();
            }
            if(n.body3.kind!==1) continue;
            if(!equal(n.linear_velocity,n.$v) || !equal(n.angular_velocity,n.$spin))
                w.action(n.$base,5,n.linear_velocity,n.angular_velocity);
            if(!equal(n.constant_force,[0,0,0])) act(n,8,n.constant_force);
            if(!equal(n.constant_torque,[0,0,0])) w.action(n.$base,12,null,n.constant_torque);
        }
    }
    // Godot defaults to YXZ. Transform the local origin and direction again
    // on each query so a ray follows a translating or rotating parent.
    function rotate(v,r) {
        var c=Math.cos(r[2]),s=Math.sin(r[2]),x=v[0]*c-v[1]*s,y=v[0]*s+v[1]*c;
        c=Math.cos(r[0]);s=Math.sin(r[0]);
        var z=y*s+v[2]*c;
        y=y*c-v[2]*s;
        c=Math.cos(r[1]);s=Math.sin(r[1]);
        return [x*c+z*s,y,z*c-x*s];
    }
    function after(last) {
        var i,j,n,k,d;
        if(!data.$packet) for(i=0;i<bodies.length;i++) {
            n=bodies[i]; d=n.body3;k=n.$base;
            if(d.kind!==1) continue;
            var dirty=data.$native(k+102,0);
            var asleep=!(dirty&16);
            if(asleep!==n.sleeping) {
                n.$asleep=n.sleeping=asleep;
                emit(n,"sleeping_state_changed",[]);
            } else n.$asleep=asleep;
            if(dirty&1) { n.position=read3(k+112); n.$p=n.position.slice(); }
            if(dirty&2) {
                var x=w.read(k+115),y=w.read(k+116),z=w.read(k+117),t=w.read(k+124);
                var rx=Math.asin(Math.min(1,Math.max(-1,2*(t*x-y*z))));
                var ry=Math.atan2(2*(x*z+t*y),1-2*(x*x+y*y));
                var rz=Math.atan2(2*(x*y+t*z),1-2*(x*x+z*z));
                n.rotation=[rx,ry,rz]; n.$r=n.rotation.slice();
            }
            if(dirty&4) { n.linear_velocity=read3(k+118); n.$v=n.linear_velocity.slice(); }
            if(dirty&8) { n.angular_velocity=read3(k+121); n.$spin=n.angular_velocity.slice(); }
        }
        if(!data.process_rays || last!==false) {
            for(i=0;i<rays.length;i++) {
                if(rays[i].enabled) rays[i].force_raycast_update();
                else rays[i].collision_result=[];
            }
        }
        var copy=data.$packet?monitored:bodies.slice();
        for(i=0;i<copy.length;i++) {
            n=copy[i];
            if(n.$inside && (n.body3.kind===3 || n.contact_monitor || n.$overlap.length)) monitor(n);
        }
    }
    function render(set) {
        if(data.$packet) return data.$packet();
        if(camera3) {
            var eye=camera3.position, at=gdAdd(eye,rotate([0,0,-1],camera3.rotation));
            set(8,Math.round(-eye[2]*1000));set(9,Math.round(-eye[0]*1000));set(10,Math.round(eye[1]*1000));
            set(11,Math.round(-at[2]*1000));set(12,Math.round(-at[0]*1000));set(13,Math.round(at[1]*1000));
        }
        if(data.mesh_visibility) {
            var mask=0;
            for(var k=0;k<meshes.length;k++) {
                var obj=meshes[k];
                while(obj && obj.visible!==false) obj=obj.$parent;
                if(!obj) mask|=1<<meshes[k].mesh_slot;
            }
            if(lastMask!==mask) { set(69,mask);lastMask=mask; }
        }
        for(var i=0;i<bodies.length+wheels.length;i++) {
            var n=i<bodies.length?bodies[i]:wheels[i-bodies.length],p=n.position,r=n.rotation;
            var slots=n.wheel_meshes||n.body3.meshes;
            if(!slots.length || (n.$drawP && equal(n.$drawP,p) && equal(n.$drawR,r))) continue;
            n.$drawP=p.slice(); n.$drawR=r.slice();
            for(var j=0;j<slots.length;j++) {
                var slot=slots[j]<<8;
                if(Math.abs(p[2])>=128 || Math.abs(p[0])>=128) throw Error("Posição fora da tela C3D: "+n.path);
                set(slot+33,(Math.round(-p[2]*256)&65535)|(Math.round(-p[0]*256)<<16));
                set(slot+34,Math.round(p[1]*1000));
                set(slot+35,Math.round(r[1]*10430.37835));
                set(slot+36,Math.round(-r[0]*10430.37835));
                set(slot+37,Math.round(-r[2]*10430.37835));
            }
        }
    }
    return {rotate:rotate,add:add,remove:remove,act:act,before:before,after:after,render:render};
}

// Runtime-only Godot rigid body state. Unscripted bodies do not need a
// per-tick state object or a round trip through the interpreter.
function installRigid(proto,w,space,transform) {
    ["linear_velocity","angular_velocity","constant_force","constant_torque","collision_layer","collision_mask"].forEach(function(k) {
        proto["set_"+k]=function(v){this[k]=Array.isArray(v)?v.slice():v;};
        proto["get_"+k]=function(){return Array.isArray(this[k])?this[k].slice():this[k];};
    });
    proto.is_sleeping=function(){return this.sleeping;};
    proto.get_center_of_mass=function(){return this.center_of_mass.slice();};
    proto.get_transform=function(){return {origin:this.position.slice(),rotation:this.spatial?this.rotation.slice():this.rotation};};
    proto.set_transform=function(t){this.position=t.origin.slice();this.rotation=this.spatial?t.rotation.slice():t.rotation;};
    var active=[],exceptions=[],axes=["linear_x","linear_y","linear_z","angular_x","angular_y","angular_z"];
    function axis(bit) {
        for(var i=0;i<6;i++) if(bit===(1<<i)) return "axis_lock_"+axes[i];
        throw Error("Eixo físico inválido");
    }
    proto.set_axis_lock=function(bit,lock){this[axis(bit)]=lock;};
    proto.get_axis_lock=function(bit){return !!this[axis(bit)];};
    function except(n,other,on) {
        if(!other || other===n || n.$base===undefined || other.$base===undefined ||
            !!n.spatial!==!!other.spatial) throw Error("Corpos incompatíveis para exceção");
        var list=n.$ignore||(n.$ignore=[]),i=list.indexOf(other);
        if(on===(i>=0)) return;
        if(!data.$native(n.$base+134,(on?1:-1)*(1+(other.$base>>8)))) throw Error("Falha na exceção de colisão");
        if(on) {
            list.push(other);
            if(list.length===1) exceptions.push(n);
        } else {
            list.splice(i,1);
            if(!list.length) exceptions.splice(exceptions.indexOf(n),1);
        }
    }
    proto.add_collision_exception_with=function(n){except(this,n,true);};
    proto.remove_collision_exception_with=function(n){except(this,n,false);};
    proto.get_collision_exceptions=function(){return (this.$ignore||[]).filter(function(n){return n.$inside;});};
    function add(n) {
        n.linear_damp=n.damping[0]; n.angular_damp=n.damping[1];
        w.mass(n,false);
        if(n.sleeping) { data.$native(n.$base+98,1); n.$asleep=true; }
        if(n._integrate_forces || n.custom_integrator || data.live_damping) active.push(n);
    }
    function remove(n) {
        for(var j=exceptions.length-1;j>=0;j--) {
            var owner=exceptions[j],list=owner.$ignore,k=list.indexOf(n);
            if(owner===n) list.length=0;
            else if(k>=0) list.splice(k,1);
            if(!list.length) exceptions.splice(j,1);
        }
        var i=active.indexOf(n);
        if(i>=0) active.splice(i,1);
    }
    function contactMethods(s,n) {
        var cache=[];
        ("collider collider_id collider_object local_shape collider_shape local_position collider_position "+
            "local_normal impulse local_velocity_at_position collider_velocity_at_position").split(" ").forEach(function(key){
            s["get_contact_"+key]=function(i) {
                if(!(i>=0 && i<s.get_contact_count())) throw Error("Índice de contato inválido");
                var v=(cache[i]||(cache[i]=w.contact(n.$base,i)))[key];
                return Array.isArray(v)?v.slice():v;
            };
        });
    }
    function inverseTensor(inertia,rotation) {
        var axes=[[1,0,0],[0,1,0],[0,0,1]].map(function(v){return space.rotate(v,rotation);});
        return axes.map(function(_,j){
            var col=[0,0,0];
            for(var k=0;k<3;k++) col=gdAdd(col,gdMul(axes[k],axes[k][j]*inertia[k]));
            return col;
        });
    }
    proto.get_inverse_inertia_tensor=function(){
        var n=this;
        var diag=[138,139,140].map(function(i){
            var inertia=w.read(n.$base+i);
            return inertia>0?1/inertia:0;
        });
        return inverseTensor(diag,n.rotation);
    };
    function state(n,mode) {
        var base=n.$base,rid=n.$rid,unit=n.spatial?1:100,dt=1/data.physics2d.ticks;
        function check() {
            if(!n.$inside || n.$base!==base || n.$rid!==rid) throw Error("Estado físico expirado");
        }
        function vector(i) {check();return n.spatial?[w.read(base+i),w.read(base+i+1),w.read(base+i+2)]:
            [unit*w.read(base+i),unit*w.read(base+i+1)];}
        function inv(i) {var v=w.read(base+i);return v>0?1/(unit*unit*v):0;}
        var g=n.$effective || [n.spatial?n.body3.gravity:data.physics2d.gravity,
            n.linear_damp||0,n.angular_damp||0];
        var s={step:dt,total_gravity:gdMul(g[0],n.gravity_scale),total_linear_damp:g[1],
            total_angular_damp:g[2],inverse_mass:1/n.mass,
            inverse_inertia:n.spatial?[inv(138),inv(139),inv(140)]:inv(138),
            center_of_mass_local:vector(135),linear_velocity:vector(22),
            angular_velocity:n.spatial?vector(25):w.read(base+27),sleeping:n.sleeping,
            transform:{origin:n.global_position,rotation:n.spatial?n.rotation.slice():transform(n)[1]},
            get_contact_count:function(){
                check();
                return n.max_contacts_reported?Math.min(n.max_contacts_reported,data.$native(base+142,-1)):0;
            },
            get_space_state:function(){return n.$spaceState || (n.spatial?n.get_world_3d():n.get_world_2d()).direct_space_state;},
            integrate_forces:function(){
                s.linear_velocity=gdMul(gdAdd(s.linear_velocity,gdMul(s.total_gravity,dt)),
                    Math.max(0,1-s.total_linear_damp*dt));
                var k=Math.max(0,1-s.total_angular_damp*dt);
                s.angular_velocity=n.spatial?gdMul(s.angular_velocity,k):s.angular_velocity*k;
            },
            get_velocity_at_local_position:function(p) {
                var a=s.angular_velocity;
                p=sub(p,s.center_of_mass);
                return gdAdd(s.linear_velocity,n.spatial?[a[1]*p[2]-a[2]*p[1],a[2]*p[0]-a[0]*p[2],
                    a[0]*p[1]-a[1]*p[0]]:[-a*p[1],a*p[0]]);
            }};
        var c=s.center_of_mass_local,angle=s.transform.rotation;
        s.center_of_mass=n.spatial?space.rotate(c,angle):[c[0]*Math.cos(angle)-c[1]*Math.sin(angle),
            c[0]*Math.sin(angle)+c[1]*Math.cos(angle)];
        if(n.spatial) {
            // Bullet's principal inertia is diagonal in body coordinates.
            // Return the world tensor as the three column vectors of a Basis.
            s.principal_inertia_axes=[[1,0,0],[0,1,0],[0,0,1]];
            s.inverse_inertia_tensor=inverseTensor(s.inverse_inertia,angle);
            s.get_principal_inertia_axes=function(){return s.principal_inertia_axes;};
            s.get_inverse_inertia_tensor=function(){return s.inverse_inertia_tensor;};
        }
        function velocity() {
            check();
            w.action(base,5,n.spatial?s.linear_velocity:gdMul(s.linear_velocity,0.01),s.angular_velocity);
        }
        ["apply_central_impulse","apply_impulse","apply_torque_impulse","apply_central_force",
            "apply_force","apply_torque","add_constant_force","add_constant_central_force","add_constant_torque"].forEach(function(key){
            s[key]=function(){
                velocity();
                n[key].apply(n,arguments);
                s.linear_velocity=vector(22); s.angular_velocity=n.spatial?vector(25):w.read(base+27);
            };
        });
        contactMethods(s,n);
        ["collision_layer","collision_mask","constant_force","constant_torque"].forEach(function(key) {
            s["get_"+key]=function(){return n[key];};
            s["set_"+key]=function(v){n[key]=v;};
        });
        ("step total_gravity total_linear_damp total_angular_damp inverse_mass inverse_inertia "+
            "center_of_mass center_of_mass_local transform linear_velocity angular_velocity").split(" ").forEach(function(key) {
            s["get_"+key]=function(){return s[key];};
        });
        ["linear_velocity","angular_velocity","transform"].forEach(function(key){
            s["set_"+key]=function(v){s[key]=v;};
        });
        s.is_sleeping=function(){return s.sleeping;};
        s.set_sleep_state=function(on){s.sleeping=on;};
        if(mode==="read" || mode==="sync") {
            // Direct states are writable. Check the RID on every access since
            // a native slot may already have been recycled for a different body.
            ["linear_velocity","angular_velocity","transform","sleeping"].forEach(function(key) {
                Object.defineProperty(s,key,{
                    get:function() {
                        check();
                        if(key==="transform") return n.global_transform;
                        if(key==="linear_velocity") return vector(22);
                        if(key==="angular_velocity") return n.spatial?vector(25):w.read(base+27);
                        return !data.$native(base+28,0);
                    },
                    set:function(v) {
                        check();
                        if(key==="transform") {
                            n.global_transform=v;
                            w.action(base,6,n.spatial?v.origin:gdMul(v.origin,0.01),v.rotation);
                        } else if(key==="sleeping") {
                            n.sleeping=n.$asleep=v;
                            data.$native(base+98,v?1:0);
                        } else {
                            n[key]=Array.isArray(v)?v.slice():v;
                            var linear=key==="linear_velocity"?v:s.linear_velocity;
                            var spin=key==="angular_velocity"?v:s.angular_velocity;
                            w.action(base,5,n.spatial?linear:gdMul(linear,0.01),spin);
                        }
                    }
                });
            });
            if(mode==="read") return s;
        }
        if(mode==="sync") {
            n.$sync(s);
            return;
        }
        if(n.$integrate) {
            if(n.$integrationData===undefined || n.$integrationData===null) n.$integrate(s);
            else n.$integrate(s,n.$integrationData);
        } else n._integrate_forces(s);
        if(!n.$inside || n.$base!==base || n.$rid!==rid) return;
        velocity();
        n.linear_velocity=s.linear_velocity;
        n.angular_velocity=s.angular_velocity;
        var pose=s.transform;
        if(!gdEq(pose.origin,n.global_position) || !gdEq(pose.rotation,n.spatial?n.rotation:transform(n)[1])) {
            n.global_transform=pose;
            w.action(base,6,n.spatial?pose.origin:gdMul(pose.origin,0.01),pose.rotation);
        }
        if(s.sleeping!==n.sleeping) {
            n.sleeping=n.$asleep=s.sleeping;
            data.$native(base+98,s.sleeping?1:0);
        }
    }
    function step() {
        for(var i=0;i<active.length;i++) {
            var n=active[i];
            if(n.freeze || !n.$inside || n.$paused) continue;
            if(!n.$fields) w.field(n,n.spatial?n.body3.gravity:data.physics2d.gravity,
                n.linear_damp+(n.linear_damp_mode?0:n.default_damping[0]),
                n.angular_damp+(n.angular_damp_mode?0:n.default_damping[1]));
        }
    }
    function direct(n) {
        if(n.$detached || !n.$inside || n.mass===undefined) return null;
        return state(n,"read");
    }
    function sync() {
        for(var i=0;i<active.length;i++) {
            var n=active[i];
            if(n.$paused || !n.$inside || n.$detached || n.sleeping) continue;
            // Godot flushes the solved state before _physics_process. Changes
            // made by the callback affect the following solver step.
            if(!n.freeze && (n._integrate_forces || n.$integrate)) state(n);
            if(n.$sync && n.$inside && !n.$detached) state(n,"sync");
        }
    }
    return {add:add,remove:remove,step:step,sync:sync,direct:direct};
}

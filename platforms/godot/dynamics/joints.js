// Shared records for node and PhysicsServer joints. A RID outlives the native
// constraint when the type changes. Rebuild only dirty records before a tick.
function installJoints(world,proto,w,space,transform) {
    var records={},serial=1,queue=[],fixed={};
    var flatTypes=["pin","groove","damped_spring"];
    var solidTypes=["pin","hinge","slider","cone_twist","generic_6dof"];
    var defaults=[
        [0.3,1,0],[0.3,Math.PI/2,-Math.PI/2,0.3,0.9,1,1,1],
        [1,-1,1,0.7,1,1,0.7,0,1,0.7,1,0,0,1,0.7,0,1,0.7,1,1,0.7,1],
        [Math.PI/4,Math.PI,0.3,0.8,1],
        [0,0,0.7,0.5,1,0,0,0.01,0.01,0,0,0,0.5,1,0,0,0.5,0,300,0,0,0,3.402823466e38,3.402823466e38]
    ];
    function vec(){return [0,0,0];}
    function schedule(j) {
        if(!j.queued) {queue.push(j);j.queued=true;}
    }
    function create(dim,node) {
        // Odd negative RIDs are disjoint from body/shape handles.
        var id=-201-4*serial++;
        var j={dim:dim,id:id,key:-id,node:node,priority:1,disable:true,common:[0,3.40282e38,3.40282e38]};
        records[id]=j;
        reset(j,dim===2?3:5);
        return j;
    }
    function clear(j) {
        if(j.bound) w.clearJoint(j.dim,j.key);
        j.bound=false;
    }
    function reset(j,type) {
        clear(j);
        j.type=type;j.a=j.b=null;j.target=null;j.resolve=false;
        j.p=[];j.flags=[];
        if(j.dim===2) {
            j.p=[[0,0,0,0],[],[0,20,1.5],[]][type].slice();
            j.flags=[false,false];
        } else if(type===4) {
            for(var i=0;i<3;i++) {
                j.p.push(defaults[4].slice());
                j.flags.push([true,true,false,false,false,false]);
            }
        } else if(type<4) {j.p=defaults[type].slice();j.flags=[false,false];}
    }
    function release(j){clear(j);delete records[j.id];}
    function member(obj,k,v,record) {
        if(k<0 || k!==Math.floor(k) || k>=obj.length) throw Error("Índice de junta inválido");
        if(v===undefined) return obj[k];
        if(obj[k]!==v) {obj[k]=v;schedule(record);}
    }
    function get(id,dim,type) {
        var j=records[id];
        if(!j || (dim && dim!==j.dim) || (type!==undefined && j.type!==type))
            throw Error("RID ou tipo de junta inválido");
        return j;
    }
    function anchor(dim) {
        if(!fixed[dim]) {
            var n={position:vec(),rotation:dim===2?0:vec(),$fixed:true};
            n.$base=w.add({dim:dim,kind:0,p:vec(),r:n.rotation,layer:0,mask:0,shapes:[],gravity:dim===2?gdMul(data.physics2d.gravity,0.01):data.gravity3});
            fixed[dim]=n;
        }
        return fixed[dim];
    }
    function pose2(n){return n.$fixed?[[0,0],0]:transform(n);}
    function rot(p,a){var c=Math.cos(a),s=Math.sin(a);return [p[0]*c-p[1]*s,p[0]*s+p[1]*c];}
    function flatFrames(j,a,b,from,to,end) {
        var x=pose2(a),y=pose2(b),delta=sub(end||to,from);
        var length=Math.sqrt(delta[0]*delta[0]+delta[1]*delta[1]);
        if(j.type===1 && length<1e-6) throw Error("Trilho sem comprimento");
        j.a=a;j.b=b;j.ref=Math.atan2(y[0][1]-x[0][1],y[0][0]-x[0][0]);
        j.pa=gdMul(rot(sub(from,x[0]),-x[1]),0.01);
        j.pb=gdMul(rot(sub(to,y[0]),-y[1]),0.01);
        j.axis=length?rot(gdMul(delta,1/length),-x[1]):[0,1];
        j.span=length;schedule(j);
    }
    function dot(a,b){return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];}
    function angles(x,y,z) {
        var pitch=Math.asin(Math.min(1,Math.max(-1,-z[1])));
        if(Math.abs(z[1])>0.9999999) return [pitch,Math.atan2(-x[2],x[0]),0];
        return [pitch,Math.atan2(z[0],z[2]),Math.atan2(x[1],y[1])];
    }
    function local(body,p,r) {
        var base=[[1,0,0],[0,1,0],[0,0,1]],axes=base.map(function(t){return space.rotate(t,body.rotation);});
        function inv(v){return [dot(v,axes[0]),dot(v,axes[1]),dot(v,axes[2])];}
        var cols=base.map(function(t){return inv(space.rotate(t,r));});
        return {origin:inv(sub(p,body.position)),rotation:angles(cols[0],cols[1],cols[2])};
    }
    function targetEuler(q) {
        var x=q[0],y=q[1],z=q[2],w=q[3];
        return [Math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)),Math.asin(Math.min(1,Math.max(-1,2*(w*y-x*z)))),
            Math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))];
    }
    function resolve(j) {
        var n=j.node,a=j.pathA?n.get_node_or_null(j.pathA):null,b=j.pathB?n.get_node_or_null(j.pathB):null;
        clear(j);
        j.a=j.b=null;
        if((!a && !b) || (j.pathA && !a) || (j.pathB && !b)) return false;
        if(!a) {a=b;b=null;}
        if(!b) b=anchor(j.dim);
        if(a.$base===undefined || b.$base===undefined || a===b) return false;
        if(j.dim===2) {
            var t=transform(n),axis=rot([0,1],t[1]);
            var p=gdAdd(t[0],gdMul(axis,j.length||0));
            flatFrames(j,a,b,t[0],j.type===0?t[0]:j.type===1?gdAdd(t[0],gdMul(axis,j.offset)):p,p);
        } else {
            j.a=a;j.b=b;
            j.fa=local(a,n.position,n.rotation);
            j.fb=local(b,n.position,n.rotation);
        }
        j.resolve=false;
        return true;
    }
    function submit(j) {
        var p=j.p,f=j.flags,d={key:j.key,priority:j.priority,collide:!j.disable};
        if(j.dim===2) {
            d.kind=[1,3,2][j.type];d.p=j.pa;d.r=j.pb;d.extra=[j.ref];
            if(j.type===0) {
                // Godot measures the angle between the body origins. Encode
                // these angles with 10 more fractional bits in the joint bank.
                d.extra=[j.ref*1024,j.common[0]||data.physics2d.constraint_bias2,p[0],
                         1+Math.pow(0.85,60/data.physics2d.ticks),Math.min(32767,j.common[1])];
                d.limit=f[0];d.motor=f[1];d.low=p[2]*1024;d.high=p[1]*1024;d.speed=p[3];
                d.impulse=Math.min(32767,j.common[2]/10000);
            } else if(j.type===1) {d.extra=j.axis.concat([j.common[0]||0.25]);d.high=j.span/100;}
            else {d.low=p[1];d.high=p[2];d.speed=(p[0]||j.span)/100;}
        } else {
            d.jolt=data.physics2d.jolt;
            d.kind=[2,1,3,4,5][j.type];d.p=j.fa.origin;d.r=j.fa.rotation;
            d.extra=j.fb.origin.concat(j.fb.rotation);
            if(j.type===3) {
                // A small error in a cone angle can amplify at the next
                // bounce. Use the spare integer bits in this register bank.
                var scale=1024;
                for(var k=0;k<p.length;k++) if(Math.abs(p[k])>=32) scale=1;
                for(k=0;k<p.length;k++) d.extra.push(p[k]*scale);
                d.extra.push(scale);
            } else if(j.type!==4) d.extra=d.extra.concat(p);
            if(j.type===0 && d.jolt) d.extra.push(d.jolt.steps,d.jolt.bias);
            if(j.type===1) {
                d.limit=f[0];d.low=p[2];d.high=p[1];d.limit_bias=p[3];d.softness=p[4];d.relaxation=p[5];
                d.motor=f[1];d.speed=p[6];d.impulse=p[7];
            } else if(j.type===2) {
                d.low=p[1];d.high=p[0];d.angular_low=p[12];d.angular_high=p[11];
            } else if(j.type===3) {d.low=p[0];d.high=p[1];}
            else if(j.type===4) {
                var target=j.target && targetEuler(j.target);
                d.axes=[];
                for(var i=0;i<6;i++) {
                    var a=p[i%3],enabled=f[i%3];
                    if(i<3) {
                        d.axes.push(+enabled[0],a[0],a[1],+enabled[3],a[7],a[8],a[9]);
                        d.extra.push(+enabled[5],a[5],Math.min(32767,a[6]||a[22],a[22]),a[3],a[2]);
                    } else {
                        d.axes.push(+enabled[1],a[10],a[11],+enabled[2],a[19],a[20],target?target[i-3]:a[21]);
                        d.extra.push(+enabled[4],a[17],Math.min(32767,a[18],a[23]),a[14],a[16]);
                    }
                }
                d.extra.push(p[0][4],p[1][4],p[2][4]);
                for(i=0;i<3;i++) d.extra.push(p[i][12],p[i][13]);
            }
        }
        clear(j);
        w.joint(j.a.$base,j.b.$base,d);j.bound=true;
    }
    function flush() {
        if(!queue.length) return;
        var pending=queue;queue=[];
        for(var i=0;i<pending.length;i++) {
            var j=pending[i];
            if(!records[j.id]) continue;
            if(j.resolve) resolve(j);
            j.queued=false;
            if(j.a && j.b && j.a.$base!==undefined && j.b.$base!==undefined &&
                !j.a.$paused && !j.b.$paused && (j.b.$fixed || (j.a.$spaceIndex||0)===(j.b.$spaceIndex||0))) submit(j);
        }
    }
    function readFrame(t) {
        if(Array.isArray(t)) return {origin:t.slice(),rotation:vec()};
        return {origin:t.origin.slice(),rotation:t.rotation.slice()};
    }
    function server(api,dim,body) {
        var flat=dim===2,types=flat?flatTypes:solidTypes,free=api.free_rid;
        function record(id,type){return get(id,dim,type);}
        api.joint_create=function(){return create(dim,null).id;};
        api.joint_clear=function(id){reset(record(id),types.length);};
        api.free_rid=function(id) {
            if(records[id]) {release(record(id));return;}
            if(!free) throw Error("RID inválido");
            free(id);
        };
        api.joint_get_type=function(id){return record(id).type;};
        api.joint_disable_collisions_between_bodies=function(id,v){var j=record(id);j.disable=v;schedule(j);};
        api.joint_is_disabled_collisions_between_bodies=function(id){return record(id).disable;};
        api.joint_get_solver_priority=function(id){return record(id).priority;};
        api.joint_set_solver_priority=function(id,v){var j=record(id);j.priority=v;schedule(j);};
        api.joint_get_param=function(id,k){return member(record(id).common,k);};
        api.joint_set_param=function(id,k,v){var j=record(id);member(j.common,k,v,j);};
        function make(id,type,pa,pb,a,b,end) {
            var j=record(id),left=body(a),right=b?body(b):anchor(dim);
            if(!left || !right) throw Error("Corpo de junta inválido");
            if(left===right) throw Error("A junta requer corpos distintos");
            reset(j,type);
            if(flat) {
                flatFrames(j,left,right,pa,pb,end);
                if(type===2) j.p[0]=j.span;
            } else {j.a=left;j.b=right;j.fa=readFrame(pa);j.fb=readFrame(pb);schedule(j);}
        }
        if(flat) {
            api.joint_make_pin=function(id,p,a,b){make(id,0,p,p,a,b);};
            api.joint_make_groove=function(id,p,end,q,a,b){make(id,1,p,q,a,b,end);};
            api.joint_make_damped_spring=function(id,p,q,a,b){make(id,2,p,q,a,b);};
        } else {
            ["a","b"].forEach(function(side){
                api["pin_joint_get_local_"+side]=function(id){var j=record(id,0);if(j.resolve) resolve(j);return j["f"+side].origin.slice();};
                api["pin_joint_set_local_"+side]=function(id,p){
                    var j=record(id,0);if(j.resolve) resolve(j);j["f"+side]=readFrame(p);schedule(j);
                };
            });
            api.generic_6dof_joint_get_angular_target_rotation=function(id){return (record(id,4).target||[0,0,0,1]).slice();};
            api.generic_6dof_joint_set_angular_target_rotation=function(id,q){var j=record(id,4);j.target=q.slice();schedule(j);};
        }
        types.forEach(function(name,type) {
            if(!flat) api["joint_make_"+name]=function(id,a,pa,b,pb){make(id,type,pa,pb,a,b);};
            ["param","flag"].forEach(function(field){
                var key=field==="param"?"p":"flags";
                api[name+"_joint_get_"+field]=function(id,i,k){
                    var j=record(id,type),v=j[key];return type===4?member(member(v,i),k):member(v,i);
                };
                api[name+"_joint_set_"+field]=function(id,i,k,value){
                    var j=record(id,type),v=j[key];
                    if(type===4) member(member(v,i),k,value,j);
                    else member(v,i,k,j);
                };
            });
        });
    }
    function bind(n,j) {
        function property(name,obj,key,reconnect) {
            var read=function(){return obj[key];};
            var write=function(v){
                if(obj[key]===v) return;
                obj[key]=v;
                if(reconnect) j.resolve=true;
                schedule(j);
            };
            Object.defineProperty(n,name,{get:read,set:write,configurable:true,enumerable:true});
            n["get_"+name]=read;n["set_"+name]=write;
            if(name==="motor_enabled") n.is_motor_enabled=read;
            if(name==="angular_limit_enabled") n.is_angular_limit_enabled=read;
        }
        property("node_a",j,"pathA",true);property("node_b",j,"pathB",true);
        property(j.dim===2?"disable_collision":"exclude_nodes_from_collision",j,"disable");
        n.get_exclude_nodes_from_collision=function(){return j.disable;};
        n.set_exclude_nodes_from_collision=function(v){j.disable=v;schedule(j);};
        if(j.dim===2) {
            property("bias",j.common,0);
            if(j.type===0) {
                ["softness","angular_limit_upper","angular_limit_lower","motor_target_velocity"].forEach(function(k,i){property(k,j.p,i);});
                property("angular_limit_enabled",j.flags,0);property("motor_enabled",j.flags,1);
            } else {
                property("length",j,"length",true);
                if(j.type===1) property("initial_offset",j,"offset",true);
                else ["rest_length","stiffness","damping"].forEach(function(k,i){property(k,j.p,i);});
            }
        } else {
            property("solver_priority",j,"priority");
            function methods(axis) {
                var suffix=axis<0?"":"_"+["x","y","z"][axis];
                ["param","flag"].forEach(function(k) {
                    var key=k==="flag"?"flags":"p";
                    function list(){return axis<0?j[key]:j[key][axis];}
                    n["get_"+k+suffix]=function(i){return member(list(),i);};
                    n["set_"+k+suffix]=function(i,v){member(list(),i,v,j);};
                });
            }
            if(j.type===4) {
                for(var k=0;k<3;k++) methods(k);
                n.has_target_rotation=function(){return !!j.target;};
                n.get_angular_target_rotation=function(){return (j.target||[0,0,0,1]).slice();};
                n.set_angular_target_rotation=function(q){j.target=q.slice();schedule(j);};
                n.clear_angular_target_rotation=function(){j.target=null;schedule(j);};
            } else methods(-1);
        }
    }
    function add(n) {
        if(n.type==="PhysicalBone3D") {
            n.$joint=create(3,n);
            n.get_joint_rid=function(){return n.$joint.id;};
            return false;
        }
        if(!n.joint && !n.link3) return false;
        var d=n.link3||n,dim=n.link3?3:2;
        var j=n.$joint=create(dim,n);
        n.$rid=j.id;
        reset(j,dim===2?[0,0,2,1][n.joint]:[0,1,0,2,3,4][d.kind]);
        j.pathA=d.a;j.pathB=d.b;j.disable=!d.collide;
        if(dim===2) {
            j.common[0]=n.joint_bias;
            j.length=n.length;j.offset=n.initial_offset;
            if(n.joint===1) {j.p=[n.softness,n.high,n.low,n.speed];j.flags=[n.limit,n.motor];}
            if(n.joint===2) j.p=[n.rest_length,n.low,n.high];
        } else {
            j.priority=d.priority;
            if(d.params) j.p=d.params.map(function(v){return Array.isArray(v)?v.slice():v;});
            if(d.flags) j.flags=d.flags.map(function(v){return Array.isArray(v)?v.slice():v;});
            if(d.target) j.target=d.target.slice();
        }
        bind(n,j);j.resolve=true;schedule(j);
        return true;
    }
    function bone(n,parent,d) {
        var j=n.$joint;
        reset(j,[0,1,0,2,3,4][d.kind]);
        j.a=parent;j.b=n;
        j.fa=local(parent,d.p,d.r);j.fb=local(n,d.p,d.r);
        if(d.kind===1) {j.flags[0]=d.limit;j.p[1]=d.high||0;j.p[2]=d.low||0;}
        if(d.kind===3) {j.p[0]=d.high||0;j.p[1]=d.low||0;}
        if(d.kind===4) {j.p[0]=d.low||0;j.p[1]=d.high||0;}
        schedule(j);
    }
    function remove(n) {
        if(n.$joint) {release(n.$joint);n.$joint=null;}
        if(n.$base===undefined) return;
        for(var id in records) {
            var j=records[id];
            if(j.a===n || j.b===n) {
                clear(j);j.a=j.b=null;
                if(j.node && j.node.type!=="PhysicalBone3D") {j.resolve=true;schedule(j);}
            }
        }
    }
    function moved(n) {
        for(var id in records) {
            var j=records[id];
            if(j.a===n || j.b===n) {clear(j);schedule(j);}
        }
    }
    return {add:add,remove:remove,moved:moved,flush:flush,server:server,bone:bone};
}
